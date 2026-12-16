# AI Models Selection & Responsibilities — Mock Interview Coach

All selected models are **free, open-weight/open-source**, run **100% locally**, and require **no paid API keys**.

---

## Model 1 — LLM Question Generator & CV Analyzer

| Attribute | Primary Candidate (Entry / 8 GB RAM) | Mid-Tier Candidate (16 GB RAM) | High-Tier Candidate (16+ GB RAM / 8 GB VRAM) |
| :--- | :--- | :--- | :--- |
| **Model** | `qwen2.5:1.5b-instruct` / `qwen2.5:3b-instruct` | `qwen2.5:7b-instruct` / `qwen3:8b` | `qwen2.5:14b-instruct` / `qwen3:14b` |
| **Runtime** | Ollama (`Q4_K_M` GGUF) | Ollama (`Q4_K_M` GGUF) | Ollama (`Q4_K_M` GGUF) |
| **License** | Apache-2.0 | Apache-2.0 | Apache-2.0 |
| **Download Size** | ~1.0 GB (`1.5b`) / ~1.9 GB (`3b`) | ~4.7 GB (`7b`) / ~5.2 GB (`8b`) | ~9.0 GB (`14b`) |
| **RAM Required** | ~2.5–4.0 GB | ~7.0–8.5 GB | ~12–14 GB |
| **Offline Capable** | Yes | Yes | Yes |

### Responsibilities
1. Analyze structured CV JSON (without inventing missing facts).
2. Identify claimed skills, projects, tools, and estimated seniority.
3. Generate non-repetitive, CV-grounded questions across 10 categories (Introduction, Background, Education, Skills, Projects, Technical, Practical, Problem-Solving, Behavioral, Situational).
4. Emit strict JSON validated by Pydantic schemas (`QuestionPlanSchema`), with automatic JSON repair / schema retry if malformed.

---

## Model 2 — LLM Bilingual Answer Evaluator & Follow-Up Generator

- **Recommended Local Models:** `qwen2.5:3b-instruct` (minimum viable for 8 GB systems), **`qwen2.5:7b-instruct` or `qwen3:8b`** (recommended balanced evaluator for Urdu + English + Roman Urdu reasoning).
- **Responsibilities:**
  - Understand **English**, **Urdu script**, **Roman Urdu**, and **code-switched Urdu-English** answers.
  - Evaluate meaning and technical correctness **independently of language choice** (a technically accurate Urdu answer receives full technical marks).
  - Apply category-specific rubrics (Technical: correctness/terminology/missing concepts; HR: clarity/structure/relevance; Behavioral: STAR components).
  - Return validated JSON (`strengths`, `weaknesses`, `suggestions`, `improved_answer`, `subscores`) — **never** computing final overall weighted scores directly inside the LLM (scores are aggregated deterministically in Python).

---

## Model 3 — Multilingual Speech Recognition (ASR)

- **Engine:** `faster-whisper` (`CTranslate2` backend, MIT License). Alternative edge/mobile runtime: `whisper.cpp` (MIT).
- **Model Sizes Evaluated:**

| Whisper Variant | Parameters | Disk Size (INT8 / FP16) | Min RAM | Relative CPU Speed | English | Urdu & Code-Switching |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `tiny` | 39M | ~45 MB (INT8) / ~75 MB | ~400 MB | Fastest (~8–15x RT) | Good | Weak; prone to script drift/hallucination |
| `base` | 74M | ~85 MB (INT8) / ~145 MB | ~600 MB | Very Fast (~5–10x RT) | Very Good | Fair on isolated Urdu; struggles on fast code-switching |
| `small` | 244M | ~260 MB (INT8) / ~480 MB | ~1.2 GB | Moderate (~1.5–3x RT) | Strong | **Minimum recommended** for mixed Urdu-English on 8 GB CPU |
| `medium` | 769M | ~800 MB (INT8) / ~1.5 GB | ~2.5 GB | Slow on CPU (~0.4–0.9x RT) | Excellent | Good Urdu + English retention |
| `large-v3` / `large-v3-turbo` | 1.55B / 809M | ~1.6 GB / ~850 MB (INT8) | ~3.5–5 GB | GPU recommended (`turbo` usable on strong CPU) | State-of-art | Best available zero-shot Urdu-English code-switching |

### Code-Switching Strategy & Honest Limitations
1. Standard Whisper models can drift between Arabic/Urdu script and Romanized/transliterated output at language boundaries, or occasionally translate an Urdu segment into English if `task="transcribe"` and `language` prompting aren't handled carefully.
2. **Mitigation:**
   - Use `task="transcribe"` (never `translate`).
   - Supply an `initial_prompt` containing technical vocabulary from the candidate's CV (e.g., `Python, Flutter, FastAPI, Machine Learning, SQL, API`) plus bilingual context cues to anchor technical English terms.
   - Store **original transcript**, **segment-level language tags + confidence**, **normalized transcript**, and **optional English translation** separately.
   - Flag low-confidence (`avg_logprob < -1.0` or `no_speech_prob > 0.6`) segments for user review instead of silently rewriting.
   - Test with a manually verified Urdu + English + Roman Urdu + code-switched audio suite in **Phase D** before claiming production accuracy.

---

## Model 4 — Computer Vision (On-Device / Lightweight Presentation Analysis)

- **Models:**
  - **MediaPipe Face Landmarker** (`face_landmarker.task`, ~3.8 MB, Apache-2.0): 478 3D facial landmarks + iris landmarks. Used strictly for face presence, frame centering, head yaw/pitch/roll estimation, and approximate camera-relative gaze.
  - **MediaPipe Pose Landmarker** (`pose_landmarker_lite.task` ~6 MB / `pose_landmarker_full.task` ~9.4 MB, Apache-2.0): 33 body landmarks. Used strictly for shoulder visibility, shoulder alignment, upper-body framing, and camera distance.
  - **OpenCV** (`opencv-python 5.0.0`, Apache-2.0): Brightness/exposure check, blur/obstruction check, sampled frame preprocessing.
- **Ethical & Privacy Guardrails:**
  - **Zero emotion recognition**, zero psychological confidence claims, zero biometric identity embeddings.
  - Frame sampling (e.g., 2–5 FPS) rather than processing every 30 FPS frame.
  - Raw video is **never** saved by default and **never** sent to an LLM.

---

## Model 5 — Voice Activity Detection (VAD)

- **Model:** **Silero VAD** (~2 MB ONNX model, MIT License) executed via `onnxruntime` (already installed: `1.32.0`).
- **Responsibilities:**
  - Detect speech start/end timestamps (`16 kHz` mono PCM chunks).
  - Measure silence intervals and long pauses (>2.0s configurable threshold).
  - Gate candidate recording **only after** AI TTS playback completes (echo/self-transcription guard) so interviewer speech is never transcribed as candidate speech.

---

## Model 6 — Text-to-Speech (TTS)

- **Primary (On-Device Free):** Flutter `flutter_tts` wrapping Android `TextToSpeech` and iOS `AVSpeechSynthesizer`.
- **Secondary (Local Bilingual Server TTS, Optional):** `Piper TTS` (MIT) with `en_US-lessac-medium` (~63 MB) and `ur_PK-fasih-medium` (~63 MB, MIT) served by FastAPI as `.wav` if device lacks Urdu TTS.
- **Fallback Policy:** If neither device Urdu TTS nor local Piper `ur_PK` is installed, display the Urdu prompt in RTL text cleanly and never fail the interview session.

---

## Model Memory Budget Policy (Crucial for 8 GB Systems)

Because the target prototype machine has **7.41 GB RAM**, models MUST NOT all stay resident simultaneously:
1. **Before Interview (Phase B/C):** Load `RapidOCR` (~25 MB) if needed → unload/GC → call Ollama (`qwen2.5:1.5b`/`3b`, ~1.5–2.5 GB) with `keep_alive: "2m"`.
2. **During Live Interview (Phase F):** Keep `Silero VAD` (~2 MB) + `MediaPipe` (~15 MB) + `faster-whisper small INT8` (~300–500 MB) loaded; unload or swap Ollama `keep_alive: "0"` during capture if RAM < 10 GB.
3. **Post-Answer / Post-Interview Evaluation (Phase G):** Release Whisper model from RAM if low-memory mode is enabled, then load Ollama evaluator (`qwen2.5:3b`/`7b`) to evaluate answers and generate the 7-day plan.
