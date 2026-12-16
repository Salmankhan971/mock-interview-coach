# Confidence & Presentation Delivery Module — Codebase Analysis Report

**Project Root:** `mock-interview-coach/`  
**Analysis Date:** 2026-12-02  
**Scope:** Pre-modification architectural audit of Backend (FastAPI + SQLite/SQLAlchemy + MediaPipe + faster-whisper + RapidOCR) and Mobile Frontend (Flutter Material 3 + Riverpod + GoRouter)

---

## 1. Executive Summary & Ethical Design Boundary

The existing codebase **already implements a substantial portion of an observable delivery and composure pipeline**, though it intentionally avoids claiming "psychological confidence" or "emotion recognition" (per `backend/app/services/computer_vision/analyzer.py`, `backend/app/schemas/evaluation.py`, and `docs/TESTING_AND_PRIVACY.md`). Instead, the system measures **observable audio and visual delivery indicators**:
- **Visual (Backend MediaPipe):** Face visibility %, face centering %, head yaw/pitch/roll & excessive movement events, approximate iris/head camera-directed gaze %, upper-body shoulder visibility & tilt alignment, distance status (`too_close`/`good`/`too_far`), and frame quality (`low_lighting`, `camera_obstructed`, `poor_framing`, `face_outside_frame`, `multiple_faces`).
- **Vocal/Speech (Backend VAD + Metrics):** Speaking pace (WPM), active speech ratio %, 2s+ long pause count, bilingual English/Urdu/Roman-Urdu filler tracking, and repeated phrases.

### Key Audit Findings
1. **Backend MediaPipe is implemented and unit-tested, but disconnected from runtime APIs:** `VisualPresentationAnalyzer` (`backend/app/services/computer_vision/analyzer.py`) is **never imported or invoked** in `backend/app/api/routes.py`.
2. **Flutter camera framing uses a brightness-only stub:** `CameraFramingService` (`mobile/lib/features/camera_analysis/data/camera_framing_service.dart`) only averages Y-plane luma and derives `face_visible`, `face_centered`, `approx_camera_gaze`, and `shoulders_visible` from `avgLuma >= 20.0` / `35.0` thresholds—it never runs landmark detection or sends frames to the backend.
3. **Database persistence bug for posture scoring:** `VisualObservation` (`backend/app/models/entities.py`) omits `upper_body_distance_status` and `face_partially_outside`, causing `complete_interview()` (`routes.py`) to reconstruct `FrameObservation` with `upper_body_distance_status="unavailable"`—forcing `posture_alignment_ok_percentage` to `0.0%` whenever shoulders are visible.
4. **Per-question visual summaries are unpopulated in reports:** `QuestionReportEntry.visual_summary` (`backend/app/schemas/report.py`) exists in the schema but is left `None` in `generate_report()` (`routes.py`).
5. **Android Gradle runner files are missing:** `mobile/android/` currently contains only `app/src/main/AndroidManifest.xml`, and Flutter SDK is not installed on this host.

---

## 2. Existing Architecture

### 2.1 High-Level Stack & Module Layout
- **Backend (`backend/app/`):**
  - Entrypoint: `backend/app/main.py` (`create_app()` with CORS, `init_db()` lifespan, `router`).
  - API & WebSocket Router: `backend/app/api/routes.py` (1054 lines) + JWT auth guard `backend/app/api/deps.py`.
  - Database: `backend/app/database/session.py` (async SQLAlchemy + `aiosqlite` WAL mode + `PRAGMA foreign_keys=ON`), `backend/app/models/entities.py` (16 ORM tables), `backend/app/database/migrations/001_initial_schema.sql`.
  - Services:
    - `services/computer_vision/analyzer.py`: MediaPipe FaceMesh (with `refine_landmarks=True` iris tracking) + MediaPipe Pose + OpenCV quality checks + `summarize_visual_observations()`.
    - `services/speech/`: `vad.py` (Silero ONNX hook + RMS energy fallback + interviewer TTS echo masking), `asr.py` (`faster-whisper`), `bilingual.py`, `metrics.py` (WPM, pauses, bilingual fillers, repeated phrases).
    - `services/evaluation/evaluator.py`: Bilingual LLM + deterministic fallback (`technical`, `hr`, `behavioral_star` rubrics).
    - `services/scoring/scoring_engine.py`: `compute_presentation_delivery_score()` and `compute_final_scores()` (category-weighted, automatic re-normalization when `visual_score is None`).
    - `services/synchronization/sync_engine.py`: `SynchronizationEngine` (monotonic clock offset normalization and binding `FrameObservation`s to `[answer_start_ms, answer_end_ms]`).
    - `services/interview/orchestrator.py`: In-memory state machine (`InterviewOrchestrator`) enforcing consent and duplicate submission guards (note: `routes.py` persists directly via SQLAlchemy and only imports `build_opening_greeting` from `orchestrator.py`).
    - `services/reporting/`: `plan_generator.py` (7-day evidence-linked plan) + `report_generator.py` (JSON, DOCX, RTL-aware ReportLab PDF).

- **Mobile Frontend (`mobile/lib/`):**
  - App & Routing: `main.dart`, `app/app.dart` (Material 3 light/dark), `app/router.dart` (GoRouter across 24 routes).
  - Networking & Config: `core/config/app_config.dart` (`FlutterSecureStorage`, default `http://10.0.2.2:8000`), `core/network/api_client.dart` (Dio + Bearer JWT interceptor), `core/network/ws_client.dart` (`InterviewWsClient`).
  - Audio & TTS: `core/tts/interviewer_tts_service.dart` (`flutter_tts`), `features/audio_analysis/data/audio_capture_service.dart` (`record`, 16 kHz mono WAV).
  - Camera & Live Room: `features/camera_analysis/data/camera_framing_service.dart`, `features/interview_room/presentation/permission_screens.dart`, `camera_preview_screen.dart`, `live_interview_screen.dart`.
  - Reports & Visualization: `features/interview_reports/presentation/final_report_screen.dart`, `presentation_analysis_screen.dart`, `speech_analysis_screen.dart`, `question_analysis_screen.dart`, `pdf_viewer_screen.dart`, `interview_history_screen.dart`, `shared/widgets/score_badge.dart`.

### 2.2 Existing Camera & MediaPipe Processing

#### Flutter Side (`CameraFramingService` + `LiveInterviewScreen`)
1. `InterviewSetupScreen` toggles `_cameraEnabled` (default `true`, forced `false` if `_textOnly` is `true`).
2. `MicrophonePermissionScreen` -> `CameraPermissionScreen` -> `CameraPreviewScreen` records explicit consent via `POST /api/interviews/start`.
3. `LiveInterviewScreen._setupRoom()` (`live_interview_screen.dart:53-68`) selects the front camera at `ResolutionPreset.low` (`enableAudio: false`) and calls `_camController!.startImageStream(...)`.
4. Each frame is passed to `CameraFramingService.processCameraImage(img, _elapsedSeconds * 1000)` (`camera_framing_service.dart:12-50`):
   - Throttled at `minIntervalMs = 500` (~2 FPS).
   - Reads only `image.planes.first.bytes` (Y-plane luma), sampling every 64th byte.
   - **Stubbed heuristics:** Marks `face_visible: avgLuma >= 20.0`, `face_centered: avgLuma >= 35.0`, `approx_camera_gaze: avgLuma >= 35.0 ? 'toward_camera' : 'unavailable'`, `shoulders_visible: avgLuma >= 35.0`, `upper_body_distance_status: avgLuma >= 35.0 ? 'good' : 'unavailable'`. Omits `head_yaw_deg`, `head_pitch_deg`, `head_roll_deg`, and `shoulder_tilt_deg`.
   - On answer submission (`live_interview_screen.dart:155-163`), `drainObservations()` sends the buffered list to `POST /api/interviews/visual-observations` tagged with `session_id`, `question_id`, and `answer_id`.
   - **Dead/unused link:** `InterviewWsClient.sendVisualHeartbeat()` (`ws_client.dart:24-30`) is never called.

#### Backend Side (`VisualPresentationAnalyzer` + `scoring_engine.py`)
1. `VisualPresentationAnalyzer` (`backend/app/services/computer_vision/analyzer.py:13-172`) initializes:
   - `mp.solutions.face_mesh.FaceMesh(static_image_mode=False, max_num_faces=2, refine_landmarks=True, min_detection_confidence=0.5, min_tracking_confidence=0.5)`
   - `mp.solutions.pose.Pose(static_image_mode=False, model_complexity=1, min_detection_confidence=0.5, min_tracking_confidence=0.5)`
2. `analyze_frame(bgr_frame, timestamp_ms)` computes:
   - OpenCV brightness (`luma`) and contrast (`luma_std`) -> `low_lighting` (`< 45.0`), `camera_obstructed` (`< 6.5`).
   - Face bounding box & center -> `face_partially_outside`, `face_centered`, `poor_framing`, `face_outside_frame`, `multiple_faces`.
   - Head pose from landmarks `1` (nose), `33` (left eye outer), `263` (right eye outer), `10` (forehead), `152` (chin) -> `head_yaw_deg`, `head_pitch_deg`, `head_roll_deg`.
   - Iris-assisted gaze from landmarks `468`, `473`, `133`, `33` + head-forward thresholds (`|yaw| <= 18.0`, `|pitch| <= 16.0`) -> `toward_camera` / `away_from_camera` / `unavailable`.
   - Shoulder posture from Pose landmarks `11` & `12` (`visibility >= 0.45`) -> `shoulder_tilt_deg` and `upper_body_distance_status` (`> 0.68` `too_close`, `< 0.20` `too_far`, else `good`).
3. `summarize_visual_observations()` (`analyzer.py:175-265`) aggregates frames into `VisualPresentationSummary` (including `excessive_head_movement_events` for `|Δyaw| > 15°` or `|Δpitch| > 12°`).
4. `compute_presentation_delivery_score()` (`scoring_engine.py:44-193`) blends:
   - `communication_score` = average of `Speaking Pace` (105–165 WPM ideal), `Filler Word Frequency`, and `Speech Activity & Continuity`.
   - `visual_score` = average of `Face Visibility`, `Camera Framing`, `Approximate Camera-Directed Gaze`, and `Upper-Body Framing & Alignment`.
   - `overall_score` = `0.625 * comm_score + 0.375 * visual_score` (or `comm_score` if camera disabled).
5. `compute_final_scores()` (`scoring_engine.py:196-270`) applies `CATEGORY_WEIGHTS[interview_type]` (`visual_presentation` weight is `0.15` for mixed/hr/behavioral, `0.10` for technical) and re-normalizes remaining weights to `1.0` if `visual_score is None`.

---

## 3. Current API Endpoints & Database Models

### 3.1 REST & WebSocket Endpoints (`backend/app/api/routes.py`)
| Method | Endpoint | Purpose & Confidence-Related Notes |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Ollama availability & model list |
| `POST` | `/api/auth/register`, `/login`, `GET /me` | Argon2 + HS256 JWT authentication |
| `POST` | `/api/resumes/upload`, `/extract`, `/confirm`, `/analyze`, `DELETE /{id}` | CV PDF validation, RapidOCR, parsing, analysis |
| `POST` | `/api/interviews/generate` | Creates `InterviewSession` + `InterviewQuestion` rows |
| `POST` | `/api/interviews/start` | Enforces mic/camera consent or `text_only_mode` |
| `POST` | `/api/interviews/transcribe` | Multipart 16 kHz WAV -> `VoiceActivityDetector` + `MultilingualTranscriber` + `compute_speech_metrics`; deletes temp WAV |
| `POST` | `/api/interviews/answer` | Persists `InterviewAnswer`, `Transcript`, `LanguageSegmentRow`, optional `SpeechMetric`; `409` on duplicate |
| `POST` | `/api/interviews/visual-observations` | Persists client-submitted `FrameObservation` JSON into `visual_observations` and returns `VisualPresentationSummary` (**does NOT run MediaPipe**) |
| `POST` | `/api/interviews/speech-metrics` | Recomputes/persists `SpeechMetric` from client-reported durations/pauses |
| `POST` | `/api/interviews/evaluate` | Runs `AnswerEvaluator` per answer -> `AnswerEvaluation` |
| `POST` | `/api/interviews/complete` | Queries `VisualObservation` rows -> `summarize_visual_observations` -> `compute_presentation_delivery_score` -> `compute_final_scores` -> `PresentationScore` |
| `POST` | `/api/interviews/report` | Generates `SevenDayImprovementPlan` + JSON/DOCX/PDF via `ReportGenerator` |
| `GET` | `/api/interviews/history`, `/{id}/report`, `DELETE /{id}` | History, JSON/PDF/DOCX retrieval, cascading deletion |
| `GET` | `/api/dashboard/progress` | Aggregate scores & active goals |
| `WS` | `/ws/interviews/{session_id}` | Handles `ping`, `visual_frame_metrics` (ack only), `transcript_partial` |

### 3.2 Database Models (`backend/app/models/entities.py` — 16 Tables)
`users`, `user_profiles`, `resumes`, `extracted_cv_data`, `interview_sessions`, `interview_questions`, `interview_answers`, `transcripts`, `language_segments`, `speech_metrics`, `visual_observations`, `answer_evaluations`, `presentation_scores`, `interview_reports`, `improvement_plans`, `model_usage_logs`.

#### Observed Schema & Persistence Gaps
1. **`visual_observations` table (`entities.py:204-225`):**
   - Stores `timestamp_ms`, `face_visible`, `face_count`, `face_centered`, `approx_camera_gaze`, `head_yaw_deg`, `head_pitch_deg`, `head_roll_deg`, `shoulders_visible`, `shoulder_tilt_deg`, `brightness_luma`, `quality_flags`.
   - **Missing columns:** `face_partially_outside` and `upper_body_distance_status`. Because `routes.py:764-778` omits `upper_body_distance_status` when instantiating `FrameObservation`, it defaults to `"unavailable"`, breaking `posture_alignment_ok_percentage` in `complete_interview()`.
2. **Confidence/Delivery Aggregate Persistence:**
   - Currently `PresentationScore` stores only session-level `overall_score`, `visual_score`, `communication_score`, `components_json`, and `final_breakdown_json`. There is no dedicated per-question confidence/composure breakdown or vocal stability metric (e.g., pitch/energy stability, response latency, gaze-stability variance) unless stored in a new model or extended JSON/columns.
3. **WebSocket Auth Gap:**
   - `WS /ws/interviews/{session_id}` (`routes.py:1025-1054`) does not validate a JWT token or session ownership, unlike all REST endpoints.

---

## 4. Android & iOS Camera Permission Configuration

### 4.1 Android (`mobile/android/app/src/main/AndroidManifest.xml`)
- **Declared Permissions (lines 2–4):**
  - `android.permission.INTERNET` — Present.
  - `android.permission.CAMERA` — Present.
  - `android.permission.RECORD_AUDIO` — Present.
  - `android:usesCleartextTraffic="true"` — Present (required for LAN HTTP connections to local FastAPI).
- **Runtime Permission Flow (`mobile/lib/features/interview_room/presentation/permission_screens.dart`):**
  - Uses `permission_handler` (`Permission.microphone.request()`, `Permission.camera.request()`).
  - Properly gates navigation to `/camera-preview` and `/live-interview` behind explicit consent and supports graceful fallback to audio-only mode if camera is denied.
- **Permission & Platform Gaps Found:**
  1. **No `isPermanentlyDenied` handling:** If a user selects "Don't ask again" on Android, `permission_screens.dart` only displays static text and never offers `openAppSettings()`.
  2. **Missing `<uses-feature>` optional declarations:** Adding `<uses-feature android:name="android.hardware.camera" android:required="false" />` and `android.hardware.camera.front` (`required="false"`) prevents Play Store filtering on devices lacking a front camera.
  3. **Missing Android Gradle files:** `mobile/android/` lacks `build.gradle(.kts)`, `settings.gradle(.kts)`, `gradle.properties`, `app/build.gradle(.kts)`, and `MainActivity.kt`. Once Flutter SDK is available, `flutter create .` must generate these and ensure `minSdk >= 21` (23+ recommended for `camera` + `record` + `permission_handler`).

### 4.2 iOS (`mobile/ios/Runner/Info.plist`)
- `NSCameraUsageDescription` and `NSMicrophoneUsageDescription` are both declared (lines 9–12).

---

## 5. Duplicate Functionality Audit

Before introducing new files, the following existing components cover overlapping responsibilities and **must be reused rather than duplicated**:

| Capability | Existing Location | Action |
| :--- | :--- | :--- |
| MediaPipe FaceMesh + Pose frame analysis | `backend/app/services/computer_vision/analyzer.py` (`VisualPresentationAnalyzer`, `summarize_visual_observations`) | **Reuse & expose** via API/WS rather than writing a new CV analyzer |
| Visual schemas (`FrameObservation`, `VisualPresentationSummary`) | `backend/app/schemas/vision.py` | **Extend** rather than creating duplicate schemas |
| Presentation & final weighted scoring | `backend/app/services/scoring/scoring_engine.py` | **Extend** `compute_presentation_delivery_score()` and `compute_final_scores()` rather than writing a parallel scoring engine |
| Speech pace, fillers, pauses, continuity | `backend/app/services/speech/vad.py`, `metrics.py` | **Reuse/extend** for any vocal confidence indicators (e.g., RMS energy/pitch variation, hesitation rate) |
| Timeline synchronization | `backend/app/services/synchronization/sync_engine.py` | **Reuse** `SynchronizationEngine` for aligning visual & speech confidence events |
| Flutter camera stream & buffering | `mobile/lib/features/camera_analysis/data/camera_framing_service.dart` | **Upgrade** in place to convert/stream frames or run real landmark extraction |
| Flutter WebSocket client | `mobile/lib/core/network/ws_client.dart` | **Extend** rather than adding a second socket client |
| Flutter presentation report UI | `mobile/lib/features/interview_reports/presentation/presentation_analysis_screen.dart` & `final_report_screen.dart` | **Enhance** existing screens rather than creating redundant report pages |

---

## 6. Existing Tests Verification

- **Backend (`python -m pytest tests -v` executed in `backend/`):**
  - **Result:** `20 passed, 5 warnings in 53.17s` (verified on 2026-12-02).
  - Suites verified: `test_cv_engine.py` (6), `test_questions_and_bilingual.py` (5), `test_speech_and_vision.py` (5), `test_sync_eval_and_reports.py` (3), `test_end_to_end_api.py` (1).
  - Note: 5 `SAWarning`s emitted during `DELETE /api/interviews/{id}` cascade on `answer_evaluations`, `speech_metrics`, `language_segments`, `transcripts`, `interview_answers`.
- **Mobile (`mobile/test/widget_test.dart`):**
  - Contains 3 widget tests (`OnboardingScreen`, `ScoreCardTile`, `BilingualTranscriptWidget`).
  - **Not executed on host:** Flutter SDK is not currently installed on this Windows machine.

---

## 7. Files That Need Modification

### Backend
1. `backend/app/models/entities.py`
   - Add `face_partially_outside` and `upper_body_distance_status` to `VisualObservation`.
   - Optionally add confidence/composure breakdown columns or JSON field on `PresentationScore` (and/or `SpeechMetric` vocal steadiness fields like `rms_energy_cv`, `response_latency_ms`) while preserving backward compatibility.
2. `backend/app/database/migrations/001_initial_schema.sql` (+ new migration SQL / startup column check)
   - Keep DDL synchronized with `entities.py` and handle SQLite `ALTER TABLE` safely if an existing `mock_interview.db` exists (`backend/data/mock_interview.db` is present on disk).
3. `backend/app/schemas/vision.py`, `backend/app/schemas/evaluation.py`, `backend/app/schemas/report.py`, `backend/app/schemas/api.py`
   - Add frame-upload/analysis request/response schemas (e.g., JPEG frame analysis over REST/WS) and structured observable confidence/composure indicators (keeping the non-diagnostic disclaimer intact).
4. `backend/app/services/computer_vision/analyzer.py`
   - Add helper to decode compressed JPEG bytes (`cv2.imdecode`) into BGR `np.ndarray`, run `VisualPresentationAnalyzer.analyze_frame()`, and discard decoded pixels immediately.
   - Add composite **visual composure / engagement indicators** (e.g., gaze consistency, head stability, posture steadiness) derived strictly from existing MediaPipe landmarks.
5. `backend/app/services/speech/metrics.py` & `vad.py`
   - Optionally extract vocal delivery stability indicators (e.g., pause-to-speech ratio, energy stability from RMS frames, response latency) without duplicating VAD.
6. `backend/app/services/scoring/scoring_engine.py`
   - Integrate the confidence/delivery sub-score breakdown (or observable composure index) cleanly into `PresentationDeliveryScore` while keeping `visual_status == "Not Assessed"` fallback intact.
7. `backend/app/api/routes.py`
   - Wire `VisualPresentationAnalyzer` into an authenticated endpoint (e.g., `POST /api/interviews/analyze-frame` or batch frames, and/or authenticated `WS /ws/interviews/{session_id}` frame processing).
   - Fix `complete_interview()` (`routes.py:763-780`) to restore `face_partially_outside` and `upper_body_distance_status` from DB.
   - Populate `QuestionReportEntry.visual_summary` in `generate_report()` (`routes.py:867-879`) grouped by `answer_id`/`question_id`.
   - Enforce JWT token verification on `WS /ws/interviews/{session_id}`.
8. `backend/app/services/reporting/report_generator.py` & `plan_generator.py`
   - Include visual composure / delivery highlights in DOCX, PDF, and Day 5 coaching recommendations when available.

### Mobile (Flutter)
1. `mobile/pubspec.yaml`
   - Add `image` (or platform YUV420-to-JPEG conversion utility) if encoding sampled `CameraImage` frames to compact JPEG for backend MediaPipe analysis (or `google_mlkit_face_detection` / `google_mlkit_pose_detection` if hybrid on-device).
2. `mobile/lib/features/camera_analysis/data/camera_framing_service.dart`
   - Replace luma-only stub with real sampled JPEG frame capture/encoding (e.g., 1–2 FPS, resized/compressed) streamed to backend MediaPipe endpoint/WebSocket, or real on-device landmark telemetry, plus live UI feedback stream (e.g., `poor_framing`, `low_lighting`, `away_from_camera` coaching nudges).
3. `mobile/lib/core/network/api_client.dart` & `ws_client.dart`
   - Add `analyzeVisualFrame(...)` (or WebSocket binary/base64 frame message with JWT auth) and real-time feedback listener.
4. `mobile/lib/features/interview_room/presentation/live_interview_screen.dart`
   - Display subtle non-distracting live framing/lighting status indicator (e.g., "Good framing" / "Low lighting" / "Center face") using real MediaPipe feedback; ensure `question_id` and `elapsedSessionMs` are accurately synced.
5. `mobile/lib/features/interview_room/presentation/permission_screens.dart`
   - Handle `isPermanentlyDenied` with `openAppSettings()`.
6. `mobile/lib/features/interview_reports/presentation/presentation_analysis_screen.dart`, `question_analysis_screen.dart`, `final_report_screen.dart`
   - Render the enriched delivery & composure breakdown (gaze %, head stability, posture alignment, vocal pacing/steadiness, and per-question visual summary).
7. `mobile/android/app/src/main/AndroidManifest.xml`
   - Add `<uses-feature android:name="android.hardware.camera" android:required="false" />`.

---

## 8. New Files Required

Keep new files minimal to avoid fragmentation:
1. **`backend/app/services/scoring/confidence_aggregator.py`** (or a dedicated function inside `scoring_engine.py`)
   - Only if needed to keep `scoring_engine.py` concise: combines observable vocal metrics (pace, filler ratio, pause ratio, vocal energy steadiness) + observable visual metrics (gaze %, head pose stability, framing %, posture alignment %) into an **Observable Delivery & Composure Breakdown** with transparent per-factor evidence and explicit non-psychological disclaimer.
2. **`backend/app/database/migrations/002_visual_observation_fields.sql`** (plus lightweight SQLite schema check in `session.py`)
   - Documents incremental DDL for `visual_observations` (`face_partially_outside`, `upper_body_distance_status`) and any new `presentation_scores` columns.
3. **`backend/tests/test_confidence_module.py`**
   - Dedicated unit & API integration tests for JPEG frame MediaPipe analysis endpoint, WebSocket auth, `upper_body_distance_status` round-trip persistence, per-question `visual_summary` in reports, and confidence/composure scoring with camera-on and camera-off modes.
4. **`mobile/lib/features/camera_analysis/data/yuv_converter.dart`** (if server-side MediaPipe via compressed JPEG is chosen)
   - Isolated YUV420 / BGRA8888 `CameraImage` -> downscaled JPEG converter (`Isolate`-safe so the Flutter UI thread never stutters).
5. **Android/iOS Platform Runner Scaffolding (via `flutter create .`):**
   - Generated Gradle files (`mobile/android/build.gradle`, `app/build.gradle`, `settings.gradle`, `gradlew.bat`, `MainActivity.kt`) required to compile and run on Android.

---

## 9. Database Changes Required

> **Restriction Reminder:** No DB changes are applied during this analysis phase.

1. **`visual_observations` table (Fix existing lossy persistence):**
   - Add `face_partially_outside BOOLEAN DEFAULT FALSE`
   - Add `upper_body_distance_status VARCHAR(24) DEFAULT 'unavailable'`
   - Add optional `confidence_indicator_json JSON` (or keep frame-level metrics strictly geometric and store computed composure sub-scores at answer/session level).
2. **`presentation_scores` table (Optional extension for Confidence/Composure breakdown):**
   - Add `composure_score FLOAT` (nullable) or embed structured `delivery_confidence_breakdown` inside `final_breakdown_json` / `components_json` so existing SQLite DBs work seamlessly without breaking migrations.
3. **Existing `backend/data/mock_interview.db` Migration Strategy:**
   - `Base.metadata.create_all` does not add columns to already-existing SQLite tables. An idempotent `PRAGMA table_info(visual_observations)` + `ALTER TABLE ... ADD COLUMN` helper in `init_db()` (or Alembic) will be needed so existing local databases do not fail with `OperationalError: no such column`.

---

## 10. API Changes Required

1. **New / Wired Visual Frame Analysis Endpoint (or WS Channel):**
   - `POST /api/interviews/analyze-frame` (or `POST /api/interviews/analyze-frames`): Accepts `session_id`, `question_id`, `answer_id` (optional), `timestamp_ms`, and compressed JPEG frame(s) (multipart upload or base64), runs `VisualPresentationAnalyzer.analyze_frame()`, discards image bytes in memory, persists `VisualObservation`, and returns `FrameObservation` + live framing hints.
   - Alternatively/additionally, upgrade `WS /ws/interviews/{session_id}` to accept JWT query/header auth and process sampled JPEG frames in real time (`type: "visual_frame"` -> returns `FrameObservation` quality flags & framing status for live UI feedback).
2. **Existing Endpoints Updates:**
   - `POST /api/interviews/visual-observations`: Keep intact for backward compatibility (and `test_end_to_end_api.py`), ensuring new `upper_body_distance_status` and `face_partially_outside` fields are persisted.
   - `POST /api/interviews/complete`: Reconstruct complete `FrameObservation` including `upper_body_distance_status`; include observable confidence/composure indicator breakdown in `presentation_delivery` / `final_scores`.
   - `POST /api/interviews/report` & `GET /api/interviews/{id}/report`: Populate `question_reports[i].visual_summary` per `answer_id`/`question_id`.

---

## 11. Potential Compatibility Issues

1. **Missing Flutter SDK & Android Gradle Project Files:**
   - `flutter` and `dart` are not installed on this host, and `mobile/android/` is missing Gradle wrapper/build scripts. `flutter create .` and `flutter pub get` must be run once Flutter SDK is installed before `flutter test` or `flutter build apk` can run.
2. **Backend vs On-Device MediaPipe Architecture Tradeoff:**
   - Python `mediapipe` (`VisualPresentationAnalyzer`) runs natively on the FastAPI host, meaning Flutter must send sampled downscaled JPEGs (e.g. `320x240` at 1–2 FPS, ~15–25 KB/frame) over LAN Wi-Fi/WebSocket. On slow Wi-Fi or CPU-constrained hosts, >2 FPS can create queue lag; frame rate must be capped (e.g., 1–2 FPS) and YUV-to-JPEG conversion on Flutter must run in a background `Isolate` (`compute()`) to avoid UI frame drops.
3. **MediaPipe Version & Windows/Linux Compatibility:**
   - `VisualPresentationAnalyzer` uses the legacy `mp.solutions.face_mesh` and `mp.solutions.pose` APIs (`mediapipe>=0.10.14`). Newer `mediapipe` releases (0.10.21+ / 0.10.30+) are migrating toward `mediapipe.tasks.vision` (`FaceLandmarker` / `PoseLandmarker`), so pinning/verifying the installed `mediapipe` API compatibility is important.
4. **Camera Image Format Differences (Android YUV_420_888 vs iOS BGRA8888):**
   - `camera` plugin delivers `ImageFormatGroup.yuv420` on Android and `ImageFormatGroup.bgra8888` on iOS; `CameraFramingService` and any JPEG encoder must handle both formats cleanly and account for front-camera sensor orientation (`CameraDescription.sensorOrientation`) so head yaw/pitch/roll and shoulders are oriented upright before MediaPipe inference.
5. **SQLite Existing File Schema Drift:**
   - `backend/data/mock_interview.db` already exists on disk; adding columns to `entities.py` without an `ALTER TABLE` check in `init_db()` will cause runtime SQLite errors on existing DBs.
6. **Ethical & Test Contract Compatibility:**
   - `test_speech_and_vision.py` and `test_sync_eval_and_reports.py` explicitly assert ethical disclaimers (`"not a measurement of psychological confidence, honesty, or emotion"`) and missing-camera re-normalization (`Visual Presentation = Not Assessed`). Any "Confidence / Composure" feature must frame outputs as **observable vocal & visual delivery indicators** and keep `camera_enabled=False` / `text_only_mode=True` flows passing unchanged.

---

## 12. Recommended Implementation Sequence

1. **Step 1 — Schema & Persistence Fixes (Backend):**
   - Add `face_partially_outside` and `upper_body_distance_status` to `VisualObservation` (`entities.py`), update `001_initial_schema.sql` / `002_visual_observation_fields.sql`, add safe SQLite `ALTER TABLE` migration in `session.py`, and fix `complete_interview()` + `generate_report()` (`visual_summary` per question) in `routes.py`.
2. **Step 2 — Expose `VisualPresentationAnalyzer` in FastAPI (Backend):**
   - Add JPEG frame decoding (`analyze_jpeg_bytes`) in `analyzer.py` (with explicit EXIF/rotation support), wire `POST /api/interviews/analyze-frame` (and optional authenticated `WS /ws/interviews/{session_id}` frame processing), and ensure raw image bytes are discarded immediately after inference.
3. **Step 3 — Observable Composure & Vocal-Visual Delivery Scoring (Backend):**
   - Extend `metrics.py` / `scoring_engine.py` to compute transparent, evidence-linked vocal + visual composure indicators (gaze consistency, head steadiness, posture alignment, pace stability, filler/pause control) with proper camera-off fallback and disclaimers.
4. **Step 4 — Backend Unit & E2E Tests:**
   - Add `backend/tests/test_confidence_module.py` covering JPEG -> MediaPipe analysis, `upper_body_distance_status` persistence, per-question `visual_summary`, and camera-on/off scoring; verify all existing 20 tests remain green.
5. **Step 5 — Flutter Camera Frame Streaming & Live Feedback (Mobile):**
   - Restore Android/iOS platform files (`flutter create .`), add `<uses-feature>` + `openAppSettings()` handling, implement `Isolate`-based YUV420/BGRA8888 -> resized JPEG encoding with sensor rotation in `CameraFramingService`, wire to backend `/analyze-frame` or WebSocket, and show subtle live framing nudges in `LiveInterviewScreen`.
6. **Step 6 — Flutter Reports UI & End-to-End Verification (Mobile + Backend):**
   - Update `FinalReportScreen`, `PresentationAnalysisScreen`, and `QuestionAnalysisScreen` to display the enriched delivery/composure indicators and per-question visual summaries; run `flutter test` and end-to-end Android emulator/device testing against local FastAPI.
