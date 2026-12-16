# Mock Interview Coach — Free & Open-Source Bilingual (Urdu + English) AI System

A modular, privacy-preserving, **100% free-first** AI Mock Interview Coach built with **Python (FastAPI)**, **SQLite/PostgreSQL**, **Ollama (Qwen2.5 / Qwen3)**, **faster-whisper**, **RapidOCR**, **MediaPipe** (backend) + **Google ML Kit** (mobile), **ReportLab / python-docx**, and **Flutter (Material 3)**.

---

## Core Capabilities

1. **CV Upload, OCR & Analysis (`backend/app/services/ocr/`, `resume/`)**
   - Validates PDF type, size, page count, encryption, and integrity.
   - Extracts digital text via `pypdf` first, falling back per page to `pypdfium2` + `RapidOCR` (Apache-2.0).
   - Never invents missing CV fields; flags uncertain fields for user review.
2. **Personalized Question Planner (`backend/app/services/questions/`)**
   - CV-grounded questions across 10 categories with difficulty progression, rubrics, and follow-up prompts.
3. **Bilingual Urdu + English Engine (`backend/app/services/speech/bilingual.py`)**
   - Supports English, Urdu script, Roman Urdu, and mixed Urdu-English code-switching.
   - Preserves original transcript, segment-level language tags, normalized technical terms, and optional English translation separately.
4. **Speech & VAD Analysis (`backend/app/services/speech/`)**
   - Voice activity detection with interviewer-playback echo masking, WPM, long pauses, repeated phrases, and English/Urdu filler tracking.
5. **Ethical Visual Presentation Analysis (`backend/app/services/computer_vision/` & mobile ML Kit)**
   - Observable framing only (face visibility, centering, head yaw/pitch/roll, approximate camera gaze, upper-body alignment, lighting/obstruction).
   - Presentation signals are a transparent weighted heuristic of observable cues (posture, framing, gaze direction, pace). Weights are not statistically validated. It is not a measure of a person's real confidence.
   - **Zero emotion recognition**, zero psychological confidence claims, and zero raw video persistence.
6. **Deterministic Scoring, Reports & 7-Day Plan (`backend/app/services/evaluation/`, `scoring/`, `reporting/`)**
   - Evaluates technical/HR/behavioral (STAR) answers fairly regardless of English vs Urdu.
   - Computes deterministic weighted scores (re-normalizing cleanly when camera is disabled).
   - Exports JSON, DOCX, and RTL-aware PDF reports plus an evidence-linked 7-day improvement plan.
7. **Flutter Mobile App (`mobile/`)**
   - 24 Material 3 screens (light/dark mode) with Riverpod, GoRouter, Dio, WebSockets, consent flows, `camera`, `record`, `flutter_tts`, `pdfx`, and `printing`.

---

## Documentation Map

- Development Progress & Status: [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md)
- Technology Stack: [`docs/TECH_STACK.md`](docs/TECH_STACK.md)
- AI Models & Memory Policy: [`docs/AI_MODELS.md`](docs/AI_MODELS.md)
- Model Comparison & Benchmarks: [`docs/MODEL_BENCHMARK.md`](docs/MODEL_BENCHMARK.md)
- Open-Source Licenses Audit: [`docs/LICENSES.md`](docs/LICENSES.md)
- System Architecture: [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md)
- Hardware & Free Deployment Guide: [`docs/HARDWARE_REQUIREMENTS.md`](docs/HARDWARE_REQUIREMENTS.md)
- Installation & APK/AAB/iOS Build Guide: [`docs/INSTALLATION_AND_BUILD.md`](docs/INSTALLATION_AND_BUILD.md)
- API Reference: [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md)
- Testing & Privacy Audit: [`docs/TESTING_AND_PRIVACY.md`](docs/TESTING_AND_PRIVACY.md)

---

## Quick Start (Backend)

```powershell
cd backend
pip install -r requirements.txt
copy .env.example .env
python scripts/seed_sample_data.py
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Run tests:

```powershell
cd backend
python -m pytest -v
```

---

## Known Limitations
- **Small LLM quality in Urdu:** The default `qwen2.5:3b-instruct` model can show scoring variance on Urdu script or Roman Urdu; run `backend/scripts/benchmark_evaluator.py` with live Ollama and consider a 7B/8B model if needed.
- **In-memory rate limiter:** Auth rate limiting in `app/core/rate_limit.py` is single-process in-memory; multi-worker production deployments should enforce limits in Redis or a reverse proxy.
- **Gaze & framing sensitivity:** Glasses, lighting, and camera angle can affect approximate camera-directed gaze estimates.
- **Language-aware WPM defaults:** `WPM_TARGETS` in `scoring_engine.py` are starting defaults and should be calibrated with real recordings (`Step 15`).
