# Model Comparison & Benchmark Plan — Mock Interview Coach

> **Honesty & Verification Policy:** In accordance with Project Rules #4, #5, and #17, this document distinguishes strictly between **(A) Published / Verified Specifications** and **(B) Empirical Local Benchmarks** (which will be populated with actual measured outputs as Phases B, D, E, and G are executed). No runtime latency or Urdu WER figures are invented prior to measurement.

---

## 1. Open-Weight LLM Comparison Matrix (via Ollama)

| Model | License | Quantized Size (Q4_K_M) | Est. RAM Needed | Hardware Tier | English Quality (Published) | Urdu & Code-Switching (Expected / To Verify) | Structured JSON Reliability |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `qwen2.5:1.5b-instruct` | Apache-2.0 | ~1.0 GB | ~2.5 GB | 8 GB CPU-only | Basic–Good | Weak on nuanced Urdu; usable for simple Q&A & English CV | Moderate (needs schema retry) |
| `qwen2.5:3b-instruct` | Apache-2.0 | ~1.9 GB | ~3.8 GB | 8 GB CPU-only (**Dev Target**) | Good | Fair Urdu reading & Roman Urdu; good JSON adherence | Good with Ollama `format="json"` |
| `qwen3:4b` | Apache-2.0 | ~2.6 GB | ~4.5 GB | 8–16 GB CPU / 4 GB VRAM | Very Good | Improved multilingual tokenizer over Qwen2.5 small | Very Good |
| `qwen2.5:7b-instruct` | Apache-2.0 | ~4.7 GB | ~7.5 GB | 16 GB RAM or 6+ GB VRAM | Strong | Strong Urdu + English + Roman Urdu evaluation | Strong |
| `qwen3:8b` | Apache-2.0 | ~5.2 GB | ~8.0 GB | 16 GB RAM or 8 GB VRAM (**Recommended Prod**) | Strong | Strong multilingual & reasoning | Strong |
| `qwen2.5:14b-instruct` | Apache-2.0 | ~9.0 GB | ~13 GB | 24+ GB RAM or 12+ GB VRAM | Excellent | Excellent | Excellent |
| `llama3.2:3b` | Llama 3.2 Community | ~2.0 GB | ~4.0 GB | 8 GB CPU | Good | Noticeably weaker on Urdu script than Qwen2.5/Qwen3 | Good |
| `gemma2:9b` / `gemma3:4b` | Gemma Terms | ~2.5–5.5 GB | ~4.5–8.5 GB | 8–16 GB | Good | Custom Gemma license (not Apache-2.0) | Good |

### Selection Decision
- **Minimum CPU Profile (8 GB RAM, including current dev host):** `qwen2.5:3b-instruct` (or `qwen2.5:1.5b-instruct` fallback when available RAM < 2.5 GB).
- **Recommended Profile (16 GB RAM / GPU):** `qwen3:8b` or `qwen2.5:7b-instruct`.
- **Empirical Benchmark Status:** *Pending Ollama installation & model pull on host.*

---

## 2. Speech Recognition (`faster-whisper` / `whisper.cpp`) Comparison Matrix

| Model | License | Disk Size (INT8) | Peak RAM (CPU) | English | Urdu Script | Roman Urdu Output | Code-Switching Risk |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `tiny` | MIT | ~45 MB | ~400 MB | Good | Poor | Not native | High hallucination/drift on mixed Urdu-English |
| `base` | MIT | ~85 MB | ~600 MB | Very Good | Fair | Not native | Frequent script flip on short English words |
| `small` | MIT | ~260 MB | ~1.2 GB | Strong | Moderate–Good | Via post-normalizer / LLM | **Best CPU speed/accuracy balance on 8 GB** |
| `medium` | MIT | ~800 MB | ~2.5 GB | Excellent | Good | Via post-normalizer / LLM | Better boundary retention; slower on CPU (~<1x RT) |
| `large-v3-turbo` | MIT | ~850 MB | ~3.0 GB | State-of-art | Strong | Via post-normalizer / LLM | Lowest drift, requires 16 GB RAM or GPU for live use |

### Important Note on Roman Urdu
Whisper models transcribe Urdu audio primarily in **Arabic/Perso-Arabic (Urdu) script** (or transliterated/mixed output depending on prompt), **not consistently in Roman Urdu**. Our bilingual pipeline therefore:
1. Preserves Whisper's **raw original transcript** verbatim.
2. Detects phrase/segment script (`latin` vs `arabic_urdu` vs `mixed`) deterministically.
3. Optionally provides a Romanized or English normalized view while keeping the original transcript untouched and flagging low-confidence segments.
- **Empirical Benchmark Status:** *`faster-whisper 1.2.1` verified importable on host; audio WER & latency benchmark suite will run in Phase D.*

---

## 3. OCR & PDF Extraction Comparison Matrix

| Library | License | Binary / Model Size | Digital PDF Speed | Scanned Multi-Column CV Accuracy | Offline | Selected Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `pypdf` | BSD-3-Clause | <1 MB | Very Fast | N/A (text layer only) | Yes | **Primary** digital PDF text extractor |
| `pypdfium2` | Apache-2.0 / BSD-3 | ~15 MB | Very Fast | N/A (renders pages to images) | Yes | **Primary** PDF-to-image renderer |
| `rapidocr_onnxruntime` | Apache-2.0 | ~25 MB ONNX | N/A | High (PP-OCRv4 mobile det+cls+rec) | Yes | **Primary** OCR fallback for scanned CVs |
| `Tesseract` (`pytesseract`) | Apache-2.0 | ~30–100 MB | N/A | Moderate on multi-column layouts | Yes | **Optional** secondary OCR fallback |
| `PyMuPDF` (`fitz`) | **GNU AGPL-3.0** | ~25 MB | Very Fast | N/A | Yes | **Excluded** from default backend due to AGPL network clause |

---

## 4. Computer Vision Comparison Matrix

| Component | License | Model Size | Target FPS | Outputs Used | Ethical Compliance |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `MediaPipe Face Landmarker` | Apache-2.0 | ~3.8 MB | 2–5 FPS sampled | 478 landmarks + iris centers (face presence, centering, yaw/pitch/roll, approximate gaze) | No emotion/identity profiling |
| `MediaPipe Pose Landmarker (Lite)` | Apache-2.0 | ~6.0 MB | 2–5 FPS sampled | 33 landmarks (shoulder visibility, alignment, upper-body distance) | Observable framing only |
| `OpenCV` (`5.0.0`) | Apache-2.0 | Native wheel | 2–5 FPS sampled | Brightness (luma), contrast, Laplacian blur/obstruction checks | No raw video persistence |

---

## 5. Benchmark Recording Template (Populated During Phases B–G)

| Test ID | Module | Hardware Used | Model / Config | Measured Latency | Accuracy / Outcome | Date |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `BM-ENV-01` | Host Audit | 12-core CPU, 7.41 GB RAM, No GPU | Python 3.11.9 | — | Imports verified (`fastapi`, `faster_whisper`, `mediapipe`, `cv2`, `pypdf`, `docx`, `onnxruntime`) | 2026-11-25 |
| `BM-OCR-01` | CV OCR Engine | *Pending Phase B* | `pypdf` + `pypdfium2` + `RapidOCR` | TBD | TBD | TBD |
| `BM-ASR-01` | Speech Engine | *Pending Phase D* | `faster-whisper` (`tiny`/`base`/`small`) | TBD | English / Urdu / Code-Switch WER | TBD |
| `BM-LLM-01` | Answer Evaluator | 12-core CPU, 7.41 GB RAM, No GPU | Ollama `qwen2.5:3b-instruct` | ~13.1s warm single-call; ~16m17s for 33 calls | Discrimination +55.5 pts (Good avg 62.17 vs Bad avg 6.67); **Mean bilingual gap 38.2 pts** (8/10 items > 10 pts; `en` scored higher than `roman_ur`/`ur_script`). See `docs/EVALUATOR_BENCHMARK_RESULT.json`. Remedy: use `qwen3:8b` (16+ GB RAM) or pass `english_translation` + original together. | 2026-12-14 |
| `BM-CV-01` | Presentation CV | *Pending Phase E* | MediaPipe Face + Pose | TBD | Per-frame ms & lighting resilience | TBD |
