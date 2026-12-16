# Testing Documentation & Privacy Compliance Audit

## 1. Automated Test Suites (`backend/tests/`)

| Suite File | Scope Covered |
| :--- | :--- |
| `test_cv_engine.py` | Invalid extensions, empty/corrupt/oversized/over-page PDFs, digital multi-page extraction, scanned PDF `RapidOCR` fallback, noisy/low-contrast scan uncertainty preservation, alternative resume layout ordering, CV analyzer online mock + offline fallback |
| `test_questions_and_bilingual.py` | CV-grounded question planning, deduplication, bilingual follow-ups, all 4 mandatory Urdu/English/Roman-Urdu/mixed examples, segment-level language detection, original transcript preservation, low-confidence review flagging, bilingual interviewer switching |
| `test_speech_and_vision.py` | WAV reading, VAD speech & 2s+ pause detection, interviewer TTS echo masking, WPM + bilingual fillers + repeated phrases, curated `datasets/bilingual_speech_eval.json` coverage, MediaPipe FaceMesh + Pose frame sampling, low-lighting/obstruction/framing checks, ethics disclaimer enforcement |
| `test_sync_eval_and_reports.py` | Consent validation, duplicate answer rejection, monotonic audio/camera timestamp alignment, non-penalized Urdu evaluation, missing-camera weight re-normalization, 7-day evidence-backed plan, JSON + DOCX + RTL Urdu ReportLab PDF export |
| `test_end_to_end_api.py` | Full FastAPI + SQLite 16-table verification, Argon2/JWT auth, cross-user ownership isolation (404), upload -> extract -> confirm -> analyze -> generate -> start -> answer -> speech/visual -> evaluate -> complete -> PDF/DOCX download -> history/progress -> cascading user deletion |

---

## 2. Privacy & Ethics Compliance Checklist

- [x] **Explicit Consent Before Capture:** `/api/interviews/start` and Flutter permission screens block camera/mic capture until consent is acknowledged.
- [x] **Camera-Off & Text-Only Modes:** Both modes are first-class flows; missing camera sets Visual Presentation to `Not Assessed` and re-normalizes remaining weights.
- [x] **No Raw Video or Biometric Embeddings:** Only numerical/categorical `visual_observations` are stored; raw frames are discarded immediately.
- [x] **No Emotion or Psychological Confidence Claims:** No facial expression emotion classifiers; UI and PDF/DOCX reports include explicit Presentation Delivery and Coaching disclaimers.
- [x] **Original Transcript Preservation:** `original_transcript` is stored separately from `normalized_transcript` and `english_translation`.
- [x] **User-Controlled Deletion:** `DELETE /api/resumes/{id}` and `DELETE /api/interviews/{id}` remove DB rows and stored files on demand.
- [x] **Temporary Audio Cleanup:** `RETAIN_AUDIO_TEMP=false` deletes temporary WAV uploads immediately in a `finally` block.
