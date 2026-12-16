# Installation, Model Setup & Mobile Build Guide

## 1. Python Backend Setup

1. Ensure Python **3.11+** is installed.
2. Install dependencies:
   ```powershell
   cd backend
   pip install -r requirements.txt
   ```
3. Configure environment:
   ```powershell
   copy .env.example .env
   ```
4. Initialize SQLite & seed demo user (`demo@interviewcoach.local` / `DemoPass123!`):
   ```powershell
   python scripts/seed_sample_data.py
   ```
5. Start FastAPI server (bind `0.0.0.0` so a physical phone on your Wi-Fi LAN can connect):
   ```powershell
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   Open interactive Swagger docs at `http://localhost:8000/docs`.

---

## 2. Local AI Model Installation (100% Free)

### A. Ollama + Qwen Open-Weight LLM
1. Install Ollama from `https://ollama.com` (MIT).
2. Pull a model matching your hardware tier (see `docs/HARDWARE_REQUIREMENTS.md`):
   - **8 GB RAM CPU-only:** `ollama pull qwen2.5:3b-instruct` (or `qwen2.5:1.5b-instruct`)
   - **16 GB RAM / GPU:** `ollama pull qwen3:8b` or `ollama pull qwen2.5:7b-instruct`
3. Update `OLLAMA_QUESTION_MODEL` and `OLLAMA_EVALUATOR_MODEL` in `backend/.env`.

### B. Whisper Speech Recognition (`faster-whisper`)
- On first transcription run, `faster-whisper` automatically downloads the configured CTranslate2 INT8 model (`WHISPER_MODEL_SIZE=small`, ~260 MB) from Hugging Face Hub and caches it locally for offline use.

### C. Optional Local Urdu TTS (`Piper`)
- Mobile devices without an OEM `ur-PK` system TTS voice gracefully display Urdu questions as RTL text.
- If you want server-side `.wav` Urdu speech generation, install `piper-tts` and download the MIT-licensed `ur_PK-fasih-medium` voice from Hugging Face `rhasspy/piper-voices`.

---

## 3. Flutter Mobile App Setup & Builds

> **Note:** On the current Windows build host, Flutter SDK and Android SDK are not installed yet. Run the steps below on a workstation with Flutter 3.24+ and Android Studio / Xcode.

### Local Setup & Tests
```powershell
cd mobile
flutter pub get
flutter test
```

### Connect to Local Backend
- **Android Emulator:** Default URL `http://10.0.2.2:8000` works out of the box.
- **Physical Android Phone on Same Wi-Fi:** Open **Settings -> Local FastAPI Server URL** in the app and set `http://<YOUR-PC-LAN-IP>:8000`, then tap **Save & Test Backend Connection**.

### Build Android APK (Release / Testing)
```powershell
cd mobile
flutter build apk --release --dart-define=API_BASE_URL=http://192.168.1.100:8000
# Output: mobile/build/app/outputs/flutter-apk/app-release.apk
```

### Build Android App Bundle (Google Play AAB)
```powershell
cd mobile
flutter build appbundle --release
# Output: mobile/build/app/outputs/bundle/release/app-release.aab
```

### Build iOS (macOS + Xcode required)
```bash
cd mobile
flutter pub get
cd ios && pod install && cd ..
flutter build ios --release
```


## Database Migrations (Alembic)

For fresh databases (development or production):
```bash
cd backend
alembic upgrade head
```

For existing databases that already have all tables created:
```bash
cd backend
alembic stamp head
```

## Production HTTPS Requirement

Release Android builds block plain HTTP (`usesCleartextTraffic` is enabled only in `debug` builds). In production, terminate TLS in front of FastAPI using a reverse proxy such as Caddy or nginx and configure `API_BASE_URL=https://your-domain.example`.
