# Hardware Requirements & Tiered Deployment Profiles

## 1. Observed Development Host Baseline (2026-11-25)

Measured directly on the current Windows development environment:
- **CPU:** 12 logical cores (x86_64)
- **Total Physical RAM:** **7.41 GB** (~0.67 GB available under current OS load)
- **Free Disk Space:** **9.33 GB**
- **GPU:** None (CPU-only inference)

> **Engineering Implication:** The backend MUST be engineered to operate cleanly on an **8 GB RAM / CPU-only machine** by using quantized lightweight models (`qwen2.5:1.5b` or `3b`, `faster-whisper` `tiny`/`base`/`small` INT8) and **sequential model loading** (never holding Whisper + large LLM + OCR in RAM simultaneously).

---

## 2. Backend Hardware Tiers

| Tier | CPU | RAM | GPU / VRAM | Disk Free | Recommended AI Profile | Expected Experience |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1: Entry / CPU-Only (Minimum)** | 4+ cores (AVX2) | **8 GB** | None | **6–10 GB** | Ollama `qwen2.5:1.5b` or `3b` (`Q4_K_M`) + `faster-whisper` `tiny`/`base`/`small` INT8 + `RapidOCR` | Functional local prototype; 10–35s LLM eval latency; sequential model loading required |
| **Tier 2: Recommended CPU / Unified** | 8+ cores | **16 GB** | None (or Apple Silicon M-series) | **15 GB** | Ollama `qwen2.5:7b` or `qwen3:8b` (`Q4_K_M`) + `faster-whisper` `small`/`medium` INT8 | Strong bilingual Urdu-English evaluation; smooth simultaneous speech + CV |
| **Tier 3: GPU Accelerated (Optimal)** | 8+ cores | **16+ GB** | NVIDIA 8+ GB VRAM (CUDA) | **20+ GB** | Ollama `qwen3:8b` / `qwen2.5:14b` + `faster-whisper` `large-v3-turbo` FP16 | Near real-time transcription & <3s LLM evaluation |

---

## 3. Mobile Client (Flutter) Requirements

| Platform | Minimum OS | Minimum RAM | Storage | Camera / Audio Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Android** | Android 8.0 (API 26; `minSdkVersion 24` recommended for MediaPipe & CameraX) | 3 GB (4+ GB recommended) | ~150 MB app + assets | Front camera + mic; runs MediaPipe Face/Pose Lite at 2–5 FPS on-device |
| **iOS** | iOS 13.0+ | 3 GB | ~150 MB app + assets | `NSCameraUsageDescription` + `NSMicrophoneUsageDescription` required |

---

## 4. Model Storage Breakdown (Tier 1 Entry Profile)

| Component | Storage Size | Notes |
| :--- | :--- | :--- |
| `qwen2.5:1.5b` or `qwen2.5:3b` (Ollama Q4_K_M) | ~1.0 – 1.9 GB | Core CV analyzer, question generator, bilingual evaluator |
| `faster-whisper` `base` / `small` (INT8 CTranslate2) | ~85 – 260 MB | Multilingual Urdu + English ASR |
| `RapidOCR` ONNX (`det` + `cls` + `rec`) | ~25 MB | Scanned CV OCR |
| `Silero VAD` ONNX | ~2 MB | Voice activity & pause segmentation |
| `MediaPipe` Face + Pose Lite `.task` | ~10 MB | Face & upper-body landmarks |
| `Piper` optional `en_US` + `ur_PK` voices | ~125 MB | Optional offline server TTS |
| **Total AI footprint (Tier 1)** | **~1.2 – 2.3 GB** | Fits comfortably inside 9.33 GB free disk |

---

## 5. Free Deployment & Hosting Realities (Post-Prototype)

When moving beyond local LAN testing (`Flutter -> Local PC FastAPI + Ollama`):
- **Free Cloud Tiers Cannot Run 7B+ LLMs + Whisper Continuously:**
  - *Render / Railway / Fly.io free/hobby tiers:* typically 512 MB RAM, ephemeral disk, sleep after 15 min inactivity, and **zero GPU** — insufficient for Ollama or Whisper `small+`.
  - *Hugging Face Spaces (Free CPU Basic):* 2 vCPU, 16 GB RAM, 50 GB disk, sleeps after 48h inactivity; can run `faster-whisper` `small` and `qwen2.5:1.5b`/`3b` slowly on CPU, but **not suitable for low-latency production**.
  - *Oracle Cloud Always Free (ARM Ampere A1):* up to 4 OCPUs + 24 GB RAM (subject to regional capacity limits) — best free self-hosted CPU option for FastAPI + PostgreSQL + small quantized models.
  - *Supabase Free Tier:* 500 MB PostgreSQL database, 1 GB file storage, pauses after 7 days of inactivity.
- **Honest Conclusion:** For **true zero-cost operation with full privacy**, the primary deployment model is **Local / Self-Hosted Desktop or University Lab Server** on the user's LAN, paired with optional mobile on-device MediaPipe CV.
