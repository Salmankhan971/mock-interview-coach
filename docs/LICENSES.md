# Software & Model Licenses Audit — Mock Interview Coach

Every dependency has been audited for **free usage**, **commercial-use permissibility**, **copyleft risk**, and **offline distribution**.

---

## 1. License Summary Matrix

### Backend (Python)

| Component | Version (Checked) | License | Commercial Use | Copyleft / Caveats | Decision |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Python | 3.11.9 | PSF License | Yes | Permissive | Approved |
| FastAPI | 0.115.12 | MIT | Yes | None | Approved |
| Uvicorn | 0.34.2 | BSD-3-Clause | Yes | None | Approved |
| Pydantic / pydantic-settings | 2.14.3 / 2.8.1 | MIT | Yes | None | Approved |
| SQLAlchemy | 2.0.40 | MIT | Yes | None | Approved |
| `pypdf` | 5.4.0 | BSD-3-Clause | Yes | None | Approved (Primary PDF text) |
| `pypdfium2` | To install | Apache-2.0 / BSD-3 | Yes | None | Approved (PDF rendering) |
| `rapidocr-onnxruntime` | To install | Apache-2.0 | Yes | None (PaddleOCR ONNX models also Apache-2.0) | Approved (Primary OCR) |
| `PyMuPDF` (`fitz`) | — | **GNU AGPL-3.0** | Conditional | **Network copyleft (Sec 13)** requires open-sourcing SaaS | **Avoided** in default stack |
| `pytesseract` + Tesseract | Optional | Apache-2.0 | Yes | None | Optional fallback |
| `faster-whisper` / `ctranslate2` | 1.2.1 / 4.9.0 | MIT | Yes | Whisper weights are also MIT | Approved |
| `silero-vad` / `onnxruntime` | — / 1.32.0 | MIT | Yes | None | Approved |
| `mediapipe` | 0.10.14 | Apache-2.0 | Yes | `.task` model bundles also Apache-2.0 | Approved |
| `opencv-python` | 5.0.0.93 | Apache-2.0 | Yes | None | Approved |
| `python-docx` | 1.1.2 | MIT | Yes | None | Approved |
| `reportlab` | To install | BSD | Yes | None | Approved |
| `arabic-reshaper` | To install | MIT | Yes | None | Approved |
| `python-bidi` | To install | **LGPL-3.0-only** | Yes | Weak copyleft: keep dynamically linked / standard pip package | Approved for backend; note LGPL |
| `Noto Nastaliq Urdu` / `Noto Sans Arabic` | Font asset | SIL OFL 1.1 | Yes | Cannot sell font standalone; bundle freely with reports | Approved |
| `pytest` | To install (3.11) | MIT | Yes | None | Approved |

### AI Runtimes & Models

| Component | License | Commercial Use | Notes |
| :--- | :--- | :--- | :--- |
| **Ollama** | MIT | Yes | Free local LLM server |
| **Qwen2.5 (0.5B–32B)** | Apache-2.0 | Yes | Avoid 72B+ (uses Qwen License with MAU threshold) |
| **Qwen3 (0.6B–32B)** | Apache-2.0 | Yes | Permissive commercial & offline use |
| **Whisper models** (`tiny`–`large-v3`) | MIT | Yes | Same weights used by `faster-whisper` and `whisper.cpp` |
| **Piper TTS + `ur_PK-fasih-medium`** | MIT | Yes | Optional local server TTS for Urdu |

### Mobile Frontend (Flutter / Dart)

| Package | License | Commercial Use | Notes |
| :--- | :--- | :--- | :--- |
| Flutter & Dart SDK | BSD-3-Clause | Yes | Google open-source UI toolkit |
| `flutter_riverpod` | MIT | Yes | State management |
| `go_router` | BSD-3-Clause | Yes | Routing |
| `dio` | MIT | Yes | HTTP client |
| `camera` | BSD-3-Clause | Yes | Camera preview & frame stream |
| `record` | MIT / Apache-2.0 | Yes | Microphone PCM/WAV capture |
| `permission_handler` | MIT | Yes | Runtime permission UX |
| `flutter_secure_storage` | BSD-3-Clause | Yes | Keychain / EncryptedSharedPreferences |
| `flutter_tts` | MIT | Yes | Platform native TTS |
| `pdfx` | MIT | Yes | On-device PDF preview |
| `printing` | Apache-2.0 | Yes | Share/save/print PDF reports |

---

## 2. Attribution & Open-Source Compliance Requirements
1. Include a `THIRD_PARTY_NOTICES.md` and in-app Flutter `showLicensePage()` notice listing all MIT, BSD, Apache-2.0, SIL OFL, and LGPL-3.0 components.
2. Keep `python-bidi` as a standard unbundled dynamic Python package dependency so LGPL-3.0 relinking rights are preserved.
3. Never integrate closed/paid APIs (OpenAI API, Anthropic, Google Cloud Vision/Speech, Azure, ElevenLabs) into any code path or fallback.
