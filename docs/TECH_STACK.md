# Technology Stack — Mock Interview Coach

**Policy:** 100% Free-First & Open-Source. Zero paid APIs, zero commercial SDKs, zero silent fallbacks to paid cloud providers.

---

## 1. Summary Stack Table

| Layer | Selected Technology | Alternative Considered | Why Selected | License |
| :--- | :--- | :--- | :--- | :--- |
| **Mobile App** | Flutter + Dart (Material 3) | React Native | Single codebase for Android/iOS, smooth 60fps camera/audio UI, strong local storage & PDF plugins | BSD-3-Clause |
| **State Management** | `flutter_riverpod` | Bloc / Provider | Compile-safe DI, async state handling for live interview streams, clean testability | MIT |
| **Navigation** | `go_router` | Navigator 2.0 manual | Declarative route guards for onboarding, consent, and active interview lock | BSD-3-Clause |
| **HTTP / WS Client** | `dio` + `web_socket_channel` | `http` | Multipart CV upload progress, interceptors for JWT auth, configurable local server URL | MIT |
| **Backend Framework** | Python 3.11 + FastAPI + Uvicorn | Flask / Django | Native async, Pydantic v2 schema validation, first-class WebSocket + OpenAPI docs | MIT / BSD |
| **Database (Dev / Prod)** | SQLite → PostgreSQL (SQLAlchemy 2.0) | MongoDB | Relational integrity across 16 normalized tables, UUIDs, zero-cost local dev, seamless Postgres migration | MIT |
| **Local LLM Serving** | Ollama + Qwen2.5 / Qwen3 GGUF | llama.cpp raw / vLLM | Zero-config local HTTP API, GGUF quantization, CPU fallback, easy model switching by RAM tier | MIT / Apache-2.0 |
| **PDF Extraction** | `pypdf` + `pypdfium2` | PyMuPDF (`fitz`) | **Permissive BSD/Apache-2.0 licenses**; avoids PyMuPDF's GNU AGPL-3.0 network copyleft trigger | BSD-3 / Apache-2.0 |
| **OCR Fallback** | `rapidocr_onnxruntime` (PaddleOCR ONNX) + optional `Tesseract` | EasyOCR (heavy PyTorch) | ~25 MB ONNX footprint, fast CPU inference, strong multi-column CV accuracy, Apache-2.0 | Apache-2.0 |
| **Speech Recognition** | `faster-whisper` (CTranslate2) | `whisper.cpp` / OpenAI PyTorch | Already installed (`1.2.1`), 4x faster INT8 CPU/GPU inference, word timestamps, MIT | MIT |
| **Voice Activity Detection** | `Silero VAD` (ONNX via `onnxruntime`) | WebRTC VAD | ~2 MB ONNX model, high speech/silence precision without needing full PyTorch runtime | MIT |
| **Computer Vision** | MediaPipe Face Landmarker + Pose Landmarker + OpenCV | Dlib / custom CNNs | Apache-2.0, lightweight on-device `.task` models (~3–9 MB), 478 face + 33 pose landmarks | Apache-2.0 |
| **Text-to-Speech** | Flutter System TTS (`flutter_tts`) + optional local `Piper` (`ur_PK` / `en_US`) | Cloud TTS (paid) | Free offline playback; Piper MIT `Fasih` (`ur_PK`) voice bridges missing Android/iOS Urdu OEM TTS | MIT |
| **Reports (PDF / DOCX)** | `ReportLab` (+ `arabic-reshaper`, `python-bidi`, Noto Urdu TTF) + `python-docx` | WeasyPrint (heavy GTK deps on Windows) | Pure-Python generation on Windows/Linux, full programmatic layout + RTL Urdu support | BSD / MIT / LGPL-3.0 |
| **Testing** | `pytest` + `httpx` TestClient + `flutter test` | unittest only | Fixtures, async API testing, parameterized bilingual & CV regression suites | MIT / BSD-3 |

---

## 2. Key Architectural Decisions & Free-Policy Notes

### 2.1 Why `pypdf` + `pypdfium2` + `RapidOCR` instead of `PyMuPDF`
- `PyMuPDF` (`fitz`) is dual-licensed under **GNU AGPL v3.0** and commercial Artifex licenses. Under AGPL Section 13, deploying a network-accessible backend API exposes the entire backend source code to AGPL requirements.
- Using **`pypdf`** (BSD-3-Clause) for digital text extraction + **`pypdfium2`** (Apache-2.0 / BSD-3) for PDF-to-image rendering + **`rapidocr_onnxruntime`** (Apache-2.0, PaddleOCR PP-OCRv4 ONNX weights) gives high-accuracy digital and scanned CV extraction with **zero copyleft restrictions** and **~25 MB** OCR model footprint.
- `Tesseract` (`pytesseract`, Apache-2.0) is supported as an optional secondary OCR fallback when installed on the host OS.

### 2.2 SQLite vs PostgreSQL Comparison
| Criterion | SQLite (Local Prototype) | PostgreSQL (Multi-User / Server) |
| :--- | :--- | :--- |
| **Setup Cost / Ops** | Zero-config single file (`mock_interview.db`) | Requires local/hosted Postgres server |
| **Concurrency** | Single-writer lock (fine for 1–5 local users with WAL mode) | MVCC row-level locking (scales to concurrent interviews) |
| **JSON & Indexing** | JSON1 functions supported | Native `JSONB` + GIN indexing |
| **UUIDs** | Stored as `CHAR(36)` / SQLAlchemy `Uuid` type | Native `UUID` type |
| **Migration Path** | Identical SQLAlchemy 2.0 ORM models + Alembic | Switch `DATABASE_URL` env var (`sqlite:///` → `postgresql+psycopg://`) |

### 2.3 Text-to-Speech (TTS) Reality Check
- **English:** Android and iOS system TTS engines (`flutter_tts`) reliably support `en-US` / `en-GB` offline voices out of the box.
- **Urdu (`ur-PK`):** Many stock Android/iOS devices lack a pre-installed offline Urdu TTS voice pack.
  - **Mitigation 1 (UI):** Probe `flutter_tts.isLanguageAvailable("ur-PK")` before the interview. If unavailable, display the Urdu prompt cleanly as RTL text and play English fallback or text-only prompt without crashing.
  - **Mitigation 2 (Optional Local Server TTS):** `Piper TTS` (MIT) offers an open-source `ur_PK` medium voice (`Fasih`, 22.05 kHz, MIT license) that can synthesize `.wav` files on the local FastAPI backend if the user installs `piper-tts` and downloads the ~60 MB voice model.

### 2.4 Local Environment Verification Snapshot (2026-11-25)
- **Verified installed in Python 3.11.9:** `fastapi 0.115.12`, `uvicorn 0.34.2`, `SQLAlchemy 2.0.40`, `pydantic 2.14.3`, `faster-whisper 1.2.1`, `ctranslate2 4.9.0`, `mediapipe 0.10.14`, `opencv-python 5.0.0.93`, `onnxruntime 1.32.0`, `pypdf 5.4.0`, `python-docx 1.1.2`, `sounddevice 0.5.6`, `httpx 0.28.1`, `websockets 17.4`.
- **To install before backend tests:** `pytest`, `reportlab`, `pypdfium2`, `rapidocr-onnxruntime`, `arabic-reshaper`, `python-bidi`, `aiosqlite`, `passlib[bcrypt]` / `argon2-cffi`, `python-jose`.
- **External runtimes not yet installed on host:** `Ollama`, `Flutter SDK`, `Tesseract OCR`, `FFmpeg`, `Android SDK`.
