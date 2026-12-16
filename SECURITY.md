# Security Policy & Data Handling

## 1. Secrets Management
- Never commit `.env`, database files (`*.db*`), or real `JWT_SECRET` values.
- Generate a strong random `JWT_SECRET` (at least 32 characters) for any non-local deployment:
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- Setting `ENVIRONMENT=production` enforces a strong `JWT_SECRET`, `DEBUG=false`, and disallows `*` in `CORS_ORIGINS`.

## 2. Transport Security (HTTPS / WSS)
- Release Android builds disallow plain HTTP (`usesCleartextTraffic` is enabled only in `debug` builds).
- In production, terminate TLS in front of FastAPI using a reverse proxy (e.g., Caddy or nginx) and use `https://` / `wss://`.

## 3. Data Retention & Privacy
- Raw video frames are **never** stored on disk or in the database; only numerical framing/posture signals are persisted.
- Temporary audio files are deleted immediately after transcription (`RETAIN_AUDIO_TEMP=false` by default).
- Uploaded CVs and generated reports are stored under `STORAGE_DIR` (git-ignored) and scoped strictly to the owning user.

## 4. Deleting User Data
- Use the authenticated delete endpoints (`DELETE /api/resumes/{resume_id}`, `DELETE /api/interviews/{session_id}`) or delete the user's records from the database and remove their folder under `backend/data/storage/`.
