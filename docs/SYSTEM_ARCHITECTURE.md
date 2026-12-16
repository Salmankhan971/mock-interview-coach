# System Architecture — Mock Interview Coach

## 1. High-Level Modular Architecture

```mermaid
flowchart TB
    subgraph MOBILE["Flutter Mobile App (Material 3, Riverpod, GoRouter)"]
        UI_CV["CV Upload & Review UI"]
        UI_SETUP["Interview Setup & Consent"]
        UI_ROOM["Live Interview Room"]
        UI_REPORT["Reports, History & 7-Day Plan"]
        ON_CV["On-Device CV Analyzer\n(MediaPipe Face & Pose)"]
        ON_AUDIO["Audio Capture + Silero/Amplitude Gate"]
        ON_TTS["Platform TTS (flutter_tts)"]
    end

    subgraph API["FastAPI Backend (REST + WebSockets)"]
        AUTH["Auth & Ownership Guard"]
        MOD_CV["CV Processing Module\n(pypdf -> pypdfium2 -> RapidOCR)"]
        MOD_Q["Question Generator\n(Templates + Ollama Qwen)"]
        MOD_ORCH["Interview Orchestrator\n& Monotonic Timestamp Sync"]
        MOD_ASR["Bilingual Speech Engine\n(Silero VAD + faster-whisper)"]
        MOD_EVAL["Answer Evaluator\n(Bilingual LLM Rubrics)"]
        MOD_SCORE["Deterministic Scoring Engine\n& Presentation Delivery Analysis"]
        MOD_REP["Report & 7-Day Plan Generator\n(JSON / DOCX / RTL PDF)"]
    end

    subgraph STORAGE["Local Persistence & Models"]
        DB["SQLite (Dev) / PostgreSQL (Prod)\n16 Normalized Tables"]
        FS["Local Encrypted/Scoped Storage\n(CV PDFs, Reports, Temp WAV)"]
        OLLAMA["Local Ollama Runtime\n(Qwen2.5 / Qwen3 GGUF)"]
    end

    UI_CV -->|"PDF Upload"| MOD_CV
    MOD_CV -->|"Structured JSON + LLM Profile"| DB
    UI_SETUP -->|"Config + Consent"| MOD_Q
    MOD_Q -->|"Question Plan"| DB
    UI_ROOM -->|"Question Audio / Text"| ON_TTS
    ON_AUDIO -->|"WAV / PCM Chunk + Timestamps"| MOD_ASR
    ON_CV -->|"Lightweight JSON Landmarks/Metrics\n(Never raw video)"| MOD_ORCH
    MOD_ASR -->|"Original + Normalized Transcript\n+ Speech Metrics"| MOD_ORCH
    MOD_ORCH --> DB
    MOD_ORCH --> MOD_EVAL
    MOD_EVAL --> OLLAMA
    MOD_EVAL --> MOD_SCORE
    MOD_SCORE --> MOD_REP
    MOD_REP --> FS
    UI_REPORT -->|"JSON / PDF Download"| MOD_REP
```

---

## 2. Strict Separation of Responsibilities

1. **CV Processing Module (`services/ocr/`, `services/resume/`):**
   - Validates file MIME/magic bytes (`%PDF`), size limit, page count, and corruption.
   - Extracts text via `pypdf` first; falls back page-by-page to `pypdfium2` + `RapidOCR` (or `Tesseract`) only for image-only pages.
   - Parses structured CV JSON deterministically + enriches with LLM profile summary while marking uncertain fields (`needs_confirmation=true`) and never fabricating facts.
2. **Question Engine (`services/questions/`):**
   - Builds a personalized plan mapped to CV skills/projects, role, experience, difficulty, duration, and language mode (`en`, `ur`, `bilingual`, `auto`).
   - Ensures non-duplication and generates follow-up prompts.
3. **Speech & Bilingual Engine (`services/speech/`):**
   - Runs `Silero VAD` on 16 kHz audio to detect response start/end and pause durations.
   - Runs `faster-whisper` (`task="transcribe"`, CV vocabulary `initial_prompt`).
   - Preserves **original transcript**, detects segment-level languages (`en`, `ur`, `roman_ur`, `mixed`), computes speaking speed (WPM), pauses, and English/Urdu filler counts without treating every filler as a hard error.
4. **Computer Vision Engine (`services/computer_vision/`):**
   - Processes sampled frames (2–5 FPS) via MediaPipe Face Landmarker + Pose Landmarker + OpenCV quality checks.
   - Produces observable metrics only (face visibility %, centering, yaw/pitch/roll, approximate camera-relative gaze, shoulder alignment, lighting/obstruction).
   - **Never** infers emotion, honesty, or psychological confidence; **never** stores raw video or face embeddings.
5. **Synchronization Engine (`services/synchronization/`):**
   - Anchors all question, audio, transcript, and visual observation events to a monotonic session clock (`session_offset_ms`) with configurable audio/camera offset alignment.
   - Associates every speech and visual event strictly to `(session_id, question_id, answer_id)` and prevents duplicate answer submissions.
6. **Evaluation & Deterministic Scoring Engine (`services/evaluation/`, `services/scoring/`):**
   - Sends question, expected concepts, original + normalized transcript, and CV context to the local LLM evaluator using category-specific rubrics (Technical / HR / Behavioral STAR).
   - Validates returned JSON strictly with Pydantic.
   - Computes weighted scores **deterministically in Python** (default: Answer Quality 40%, Technical Knowledge 20%, Communication Delivery 25%, Visual Presentation 15%; category-adjustable).
   - If camera analysis was disabled or unavailable, marks Visual Presentation as `Not Assessed` and re-normalizes remaining weights to 100%.
7. **Report & 7-Day Plan Generator (`services/reporting/`):**
   - Generates structured JSON, DOCX (`python-docx`), and RTL-capable PDF (`ReportLab` + `arabic-reshaper` + `python-bidi` + Unicode Urdu TTF).
   - Builds an evidence-linked 7-day practice plan grounded in actual observed scores, filler/pause data, missing concepts, and framing observations.

---

## 3. Data Privacy & Consent Boundary

- Camera and microphone remain **off** until explicit user consent is recorded per session.
- Text-only mode and camera-off audio mode are first-class supported flows.
- Raw video frames are discarded immediately after landmark extraction; only numerical/categorical `visual_observations` are persisted.
- Users can delete CVs, transcripts, sessions, and reports on demand via cascading ownership-verified endpoints.
