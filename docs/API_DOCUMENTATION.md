# FastAPI REST & WebSocket API Reference

Base URL: `http://localhost:8000` (interactive OpenAPI docs at `/docs`).  
All `/api/resumes/*`, `/api/interviews/*`, and `/api/dashboard/*` endpoints require `Authorization: Bearer <token>` and enforce strict user ownership.

---

## 1. Health & Authentication

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns backend status, local Ollama availability, and pulled Ollama models |
| `POST` | `/api/auth/register` | Register local account (`email`, `password`, `full_name`) -> JWT bearer token |
| `POST` | `/api/auth/login` | Authenticate with email + Argon2 password -> JWT bearer token |
| `GET` | `/api/auth/me` | Return authenticated user profile |

---

## 2. CV Upload, Extraction & Analysis

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/resumes/upload` | Multipart PDF upload (`file`); validates type, magic bytes, size, page count, corruption |
| `POST` | `/api/resumes/extract` | Runs `pypdf` + `pypdfium2`/`RapidOCR` fallback and deterministic structured parsing |
| `POST` | `/api/resumes/confirm` | Saves user-reviewed/edited `StructuredCVData` (`user_confirmed=true`) |
| `POST` | `/api/resumes/analyze` | Runs local Ollama CV analyzer (or transparent deterministic fallback) |
| `DELETE` | `/api/resumes/{resume_id}` | Deletes stored PDF file and all extracted CV records |

---

## 3. Interview Session, Speech, Vision & Reports

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/interviews/generate` | Generates CV-grounded question plan (`questions`, rubrics, concepts, `opening_prompt`) |
| `POST` | `/api/interviews/start` | Validates explicit mic/camera consent or `text_only_mode` and starts session |
| `POST` | `/api/interviews/transcribe` | Multipart WAV (`16kHz`) or `fallback_text`; runs VAD + `faster-whisper` + speech metrics |
| `POST` | `/api/interviews/answer` | Persists answer, separated transcripts, language segments, and speech metrics (409 on duplicate) |
| `POST` | `/api/interviews/visual-observations` | Persists sampled lightweight `FrameObservation` JSON (never raw video) |
| `POST` | `/api/interviews/confidence-analysis` | Evaluates posture, facial/gaze, engagement & observable presentation signals |
| `GET` | `/api/interviews/{id}/confidence-analysis` | Returns structured posture/engagement/presentation analysis for a session |
| `POST` | `/api/interviews/speech-metrics` | Computes/stores WPM, pauses, fillers, repeated phrases, and suggestions |
| `POST` | `/api/interviews/evaluate` | Runs bilingual answer evaluator (Technical / HR / Behavioral STAR) |
| `POST` | `/api/interviews/complete` | Calculates `PresentationDeliveryScore` & deterministic weighted `FinalScoreBreakdown` |
| `POST` | `/api/interviews/report` | Generates JSON, DOCX, and RTL-aware PDF reports + 7-day improvement plan |
| `GET` | `/api/interviews/history` | Lists user's sessions and coaching scores |
| `GET` | `/api/interviews/{id}/report` | Fetches JSON report or downloads `?format=pdf` / `?format=docx` |
| `DELETE` | `/api/interviews/{id}` | Cascading user-controlled deletion of session, transcripts, observations, and report files |
| `GET` | `/api/dashboard/progress` | Returns interview counts, average score, recent trend, and active 7-day goals |
| `WS` | `/ws/interviews/{session_id}` | Live WebSocket for partial transcript language tags and visual heartbeat acks |

---

## 4. Three-Second Visual Feature Capture Payload (`POST /api/interviews/visual-observations`)

Flutter processes camera frames locally at a throttled preview rate (~2 FPS) using on-device MediaPipe/ML Kit landmarks and sends **only numerical features + prediction metadata every 3 seconds (`capture_interval_ms: 3000`)**—never raw video frames. Duplicate `(session_id, timestamp_ms)` submissions are ignored safely (`skipped_duplicates`).

```json
{
  "session_id": "uuid",
  "question_id": "uuid",
  "answer_id": null,
  "observations": [
    {
      "timestamp_ms": 3000,
      "capture_interval_ms": 3000,
      "face_visible": true,
      "face_count": 1,
      "face_centered": true,
      "face_partially_outside": false,
      "approx_camera_gaze": "toward_camera",
      "head_center_x": 0.502,
      "head_center_y": 0.415,
      "face_box_area_ratio": 0.084,
      "head_yaw_deg": 2.4,
      "head_pitch_deg": -1.8,
      "head_roll_deg": 0.9,
      "gaze_horizontal_offset": 0.02,
      "gaze_vertical_offset": -0.01,
      "shoulders_visible": true,
      "shoulder_tilt_deg": 1.6,
      "upper_body_distance_status": "good",
      "brightness_luma": 134.5,
      "quality_flags": [],
      "expression_features": {
        "mouth_open_ratio": 0.08,
        "smile_ratio": 0.42,
        "brow_eye_distance_ratio": 0.31,
        "eye_aspect_ratio": 0.29,
        "left_eye_open_prob": 0.96,
        "right_eye_open_prob": 0.95,
        "smiling_prob": 0.35
      },
      "body_features": {
        "left_shoulder_x": 0.31,
        "left_shoulder_y": 0.78,
        "left_shoulder_visibility": 0.95,
        "right_shoulder_x": 0.69,
        "right_shoulder_y": 0.77,
        "right_shoulder_visibility": 0.94,
        "shoulder_width_ratio": 0.38,
        "neck_inclination_deg": 3.1,
        "neck_offset_x": 0.015,
        "upper_body_inclination_deg": 4.0,
        "sitting_posture_status": "upright",
        "head_to_shoulder_offset_x": 0.002,
        "head_to_shoulder_ratio_y": 0.95,
        "head_shoulder_aligned": true
      },
      "prediction_metadata": {
        "detector": "on_device_mlkit_mediapipe",
        "frame_processing_fps": 2.0,
        "capture_interval_ms": 3000,
        "landmark_completeness": 1.0,
        "missing_landmarks": [],
        "low_light_detected": false,
        "framing_ready": true,
        "posture_flag": "upright",
        "gaze_flag": "toward_camera"
      }
    }
  ]
}
```

Optionally, clients may attach `landmarks` (`LandmarkPayload` keypoints) inside each observation item and let the backend `feature_extractor.py` compute the numerical face/body features server-side.
