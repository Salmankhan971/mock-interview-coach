"""Core FastAPI routers: auth, resumes, interviews, dashboard, health, and WebSocket."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import time
from uuid import uuid4
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import authenticate_websocket, get_current_user
from app.config.settings import get_settings
from app.core.rate_limit import (
    client_ip,
    client_key,
    login_ip_limiter,
    login_limiter,
    register_ip_limiter,
    register_limiter,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.database import session as db_session
from app.database.session import get_db
from app.models.entities import (
    AnswerEvaluation,
    ExtractedCVData,
    ImprovementPlan,
    InterviewAnswer,
    InterviewQuestion,
    InterviewReport,
    InterviewSession,
    LanguageSegmentRow,
    ModelUsageLog,
    PresentationScore,
    Resume,
    SpeechMetric,
    Transcript,
    User,
    UserProfile,
    VisualObservation,
)
from app.schemas.api import (
    CompleteSessionRequest,
    ConfidenceAnalysisRequest,
    EvaluateSessionRequest,
    GenerateInterviewRequest,
    GenerateReportRequest,
    LoginRequest,
    QuestionActionRequest,
    RegisterRequest,
    ResumeAnalyzeRequest,
    ResumeAnalyzeResponse,
    ResumeConfirmRequest,
    ResumeExtractRequest,
    SpeechMetricsRequest,
    StartInterviewRequest,
    SubmitAnswerRequest,
    TokenResponse,
    VisualObservationsRequest,
)
from app.schemas.cv import StructuredCVData
from app.schemas.evaluation import AnswerEvaluationResult
from app.schemas.interview import SubmittedAnswerRecord
from app.schemas.questions import InterviewQuestionItem, QuestionGenerationRequest
from app.schemas.report import InterviewReportPayload, QuestionReportEntry
from app.schemas.speech import BilingualTranscript, SpeechMetricsResult
from app.schemas.vision import BodyPostureFeatures, FacialExpressionFeatures, FrameObservation
from app.services.computer_vision.analyzer import summarize_visual_observations
from app.services.computer_vision.feature_extractor import (
    compute_prediction_metadata,
    extract_features_from_landmark_payload,
)
from app.services.confidence.prediction_aggregator import PredictionAggregator
from app.services.evaluation.evaluator import AnswerEvaluator
from app.services.interview.orchestrator import build_opening_greeting
from app.services.llm.ollama_client import OllamaClient
from app.services.ocr.pdf_extractor import PDFTextExtractor
from app.services.ocr.pdf_validator import CVValidationError, validate_pdf_bytes
from app.services.questions.generator import QuestionGenerator
from app.services.reporting.plan_generator import generate_seven_day_plan
from app.services.reporting.report_generator import ReportGenerator
from app.services.resume.analyzer import CVAnalyzer
from app.services.resume.parser import parse_resume_text
from app.services.scoring.scoring_engine import (
    compute_final_scores,
    compute_presentation_delivery_score,
)
from app.services.speech.asr import MultilingualTranscriber, WhisperUnavailableError
from app.services.speech.bilingual import build_bilingual_transcript
from app.services.speech.metrics import compute_speech_metrics
from app.services.speech.vad import SpeechSegment, VADResult, VoiceActivityDetector, read_wav_mono_16k

router = APIRouter()


async def read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an upload in 1 MB chunks and abort as soon as it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File too large. Maximum allowed is {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


# ---------------------------------------------------------------------------
# Health & Auth
# ---------------------------------------------------------------------------

@router.get("/api/health")
async def health_check():
    ollama = OllamaClient()
    ollama_ok = await ollama.is_available()
    models = await ollama.list_models() if ollama_ok else []
    return {
        "status": "ok",
        "ollama_available": ollama_ok,
        "ollama_models": models,
        "free_local_mode": True,
    }


@router.post("/api/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(request: Request, payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    register_limiter.check(client_key(request, payload.email))
    register_ip_limiter.check(client_ip(request))
    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
    )
    db.add(user)
    await db.flush()
    db.add(UserProfile(user_id=user.id))
    await db.commit()

    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email, full_name=user.full_name)


@router.post("/api/auth/login", response_model=TokenResponse)
async def login(request: Request, payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    login_limiter.check(client_key(request, payload.email))
    login_ip_limiter.check(client_ip(request))
    res = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = res.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email, full_name=user.full_name)


@router.get("/api/auth/me")
async def me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
    }


# ---------------------------------------------------------------------------
# Resume / CV Endpoints
# ---------------------------------------------------------------------------

async def _get_owned_resume(resume_id: str, user_id: str, db: AsyncSession) -> Resume:
    res = await db.execute(
        select(Resume).options(selectinload(Resume.extracted_data)).where(Resume.id == resume_id, Resume.user_id == user_id)
    )
    resume = res.scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return resume


@router.post("/api/resumes/upload")
async def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    data = await read_upload_limited(file, settings.max_cv_size_mb * 1024 * 1024)
    try:
        validation = validate_pdf_bytes(
            data,
            file.filename or "resume.pdf",
            max_size_mb=settings.max_cv_size_mb,
            max_pages=settings.max_cv_pages,
        )
    except CVValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resume_id = str(uuid4())
    user_dir = settings.storage_dir / "resumes" / current_user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    dest = user_dir / f"{resume_id}.pdf"
    dest.write_bytes(data)

    resume = Resume(
        id=resume_id,
        user_id=current_user.id,
        filename=validation.filename,
        storage_path=str(dest),
        file_size_bytes=validation.file_size_bytes,
        page_count=validation.page_count,
        extraction_status="uploaded",
    )
    db.add(resume)
    await db.commit()
    return {
        "resume_id": resume.id,
        "validation": validation.model_dump(),
    }


@router.post("/api/resumes/extract")
async def extract_resume(
    payload: ResumeExtractRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    resume = await _get_owned_resume(payload.resume_id, current_user.id, db)
    pdf_path = Path(resume.storage_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Stored resume PDF file is missing.")

    extracted = PDFTextExtractor().extract(pdf_path.read_bytes())
    structured = parse_resume_text(extracted)

    if resume.extracted_data is None:
        cv_row = ExtractedCVData(
            resume_id=resume.id,
            raw_text=extracted.full_text,
            structured_json=structured.model_dump(),
            used_ocr=extracted.used_ocr,
            ocr_confidence=extracted.average_ocr_confidence,
            user_confirmed=False,
        )
        db.add(cv_row)
    else:
        resume.extracted_data.raw_text = extracted.full_text
        resume.extracted_data.structured_json = structured.model_dump()
        resume.extracted_data.used_ocr = extracted.used_ocr
        resume.extracted_data.ocr_confidence = extracted.average_ocr_confidence

    resume.extraction_status = "extracted"
    await db.commit()
    return {
        "resume_id": resume.id,
        "used_ocr": extracted.used_ocr,
        "ocr_confidence": extracted.average_ocr_confidence,
        "warnings": extracted.warnings,
        "structured_cv": structured.model_dump(),
    }


@router.post("/api/resumes/confirm")
async def confirm_resume(
    payload: ResumeConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    resume = await _get_owned_resume(payload.resume_id, current_user.id, db)
    if resume.extracted_data is None:
        raise HTTPException(status_code=400, detail="Extract CV before confirming.")
    confirmed = payload.confirmed_data.model_copy(update={"requires_user_confirmation": False})
    resume.extracted_data.structured_json = confirmed.model_dump()
    resume.extracted_data.user_confirmed = True
    await db.commit()
    return {"resume_id": resume.id, "user_confirmed": True, "structured_cv": confirmed.model_dump()}


@router.post("/api/resumes/analyze", response_model=ResumeAnalyzeResponse)
async def analyze_resume(
    payload: ResumeAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    resume = await _get_owned_resume(payload.resume_id, current_user.id, db)
    if resume.extracted_data is None:
        raise HTTPException(status_code=400, detail="Resume must be extracted before analysis.")

    structured = StructuredCVData.model_validate(resume.extracted_data.structured_json)
    t0 = time.perf_counter()
    analysis = await CVAnalyzer().analyze(structured)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    resume.extracted_data.analysis_json = analysis.model_dump()
    resume.extraction_status = "analyzed"
    db.add(
        ModelUsageLog(
            user_id=current_user.id,
            task_name="cv_analysis",
            model_name=analysis.model_used or "deterministic_fallback",
            source=analysis.analysis_source,
            latency_ms=latency_ms,
            success=True,
        )
    )
    await db.commit()
    return ResumeAnalyzeResponse(resume_id=resume.id, structured_cv=structured, analysis=analysis)


@router.delete("/api/resumes/{resume_id}")
async def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    resume = await _get_owned_resume(resume_id, current_user.id, db)
    pdf_path = Path(resume.storage_path)
    if pdf_path.exists():
        pdf_path.unlink(missing_ok=True)
    await db.delete(resume)
    await db.commit()
    return {"deleted": True, "resume_id": resume_id}


# ---------------------------------------------------------------------------
# Interview Lifecycle, Transcription, Visual & Speech Metrics
# ---------------------------------------------------------------------------

async def _get_owned_session(session_id: str, user_id: str, db: AsyncSession) -> InterviewSession:
    res = await db.execute(
        select(InterviewSession)
        .options(
            selectinload(InterviewSession.questions),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.transcript).selectinload(Transcript.segments),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.speech_metric),
            selectinload(InterviewSession.answers).selectinload(InterviewAnswer.evaluation),
            selectinload(InterviewSession.presentation_score),
            selectinload(InterviewSession.report),
            selectinload(InterviewSession.improvement_plan),
        )
        .where(InterviewSession.id == session_id, InterviewSession.user_id == user_id)
    )
    sess = res.scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    return sess


@router.post("/api/interviews/generate")
async def generate_interview(
    payload: GenerateInterviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cv_data = StructuredCVData()
    if payload.resume_id:
        resume = await _get_owned_resume(payload.resume_id, current_user.id, db)
        if resume.extracted_data is not None:
            cv_data = StructuredCVData.model_validate(resume.extracted_data.structured_json)

    t0 = time.perf_counter()
    plan = await QuestionGenerator().generate_plan(
        QuestionGenerationRequest(
            cv_data=cv_data,
            job_role=payload.job_role,
            experience_level=payload.experience_level,  # type: ignore[arg-type]
            interview_type=payload.interview_type,
            duration_minutes=payload.duration_minutes,
            difficulty=payload.difficulty,  # type: ignore[arg-type]
            language_preference=payload.language_preference,
        )
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)

    session = InterviewSession(
        user_id=current_user.id,
        resume_id=payload.resume_id,
        job_role=payload.job_role,
        experience_level=payload.experience_level,
        interview_type=payload.interview_type,
        difficulty=payload.difficulty,
        language_preference=payload.language_preference,
        duration_minutes=payload.duration_minutes,
        status="created",
        opening_prompt=build_opening_greeting(payload.language_preference),
    )
    db.add(session)
    await db.flush()

    for idx, q in enumerate(plan.questions):
        db.add(
            InterviewQuestion(
                id=q.question_id,
                session_id=session.id,
                order_index=idx,
                question_text=q.question,
                question_ur=q.question_ur,
                category=q.category,
                difficulty=q.difficulty,
                expected_concepts=q.expected_answer_concepts,
                evaluation_rubric=q.evaluation_rubric,
                related_cv_skills=q.related_cv_skills,
                follow_up_instructions=q.follow_up_instructions,
            )
        )

    db.add(
        ModelUsageLog(
            user_id=current_user.id,
            session_id=session.id,
            task_name="question_generation",
            model_name=plan.model_used or "deterministic_fallback",
            source=plan.generation_source,
            latency_ms=latency_ms,
            success=True,
        )
    )
    await db.commit()

    return {
        "session_id": session.id,
        "opening_prompt": session.opening_prompt,
        "plan": plan.model_dump(),
    }


@router.post("/api/interviews/start")
async def start_interview(
    payload: StartInterviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    c = payload.consent
    if not c.text_only_mode and not c.microphone_consent:
        raise HTTPException(status_code=400, detail="Microphone consent required unless text-only mode is selected.")
    if c.camera_analysis_enabled and not c.camera_consent:
        raise HTTPException(status_code=400, detail="Explicit camera consent required when camera analysis is enabled.")

    sess.camera_consent = c.camera_consent
    sess.microphone_consent = c.microphone_consent
    sess.camera_enabled = c.camera_analysis_enabled
    sess.text_only_mode = c.text_only_mode
    sess.status = "in_progress"
    await db.commit()

    ordered_qs = sorted(sess.questions, key=lambda q: q.order_index)
    return {
        "session_id": sess.id,
        "status": sess.status,
        "opening_prompt": sess.opening_prompt,
        "first_question": ordered_qs[0].question_text if ordered_qs else None,
    }


@router.post("/api/interviews/transcribe")
async def transcribe_audio(
    session_id: str = Form(...),
    language_mode: str = Form("bilingual"),
    audio: UploadFile | None = File(None),
    fallback_text: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(session_id, current_user.id, db)
    settings = get_settings()

    if audio is None:
        if fallback_text is None:
            raise HTTPException(status_code=400, detail="Provide either a WAV audio file or fallback_text.")
        bt = build_bilingual_transcript(fallback_text)
        return {"transcript": bt.model_dump(), "speech_metrics": None, "asr_source": "text_input"}

    raw_bytes = await read_upload_limited(audio, settings.max_audio_mb * 1024 * 1024)
    if len(raw_bytes) < 12 or raw_bytes[:4] != b"RIFF" or raw_bytes[8:12] != b"WAVE":
        raise HTTPException(status_code=415, detail="Unsupported audio format. Only WAV (RIFF/WAVE) is supported.")

    tmp_dir = settings.storage_dir / "temp_audio" / current_user.id
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_wav = tmp_dir / f"{uuid4()}.wav"
    tmp_wav.write_bytes(raw_bytes)
    try:
        try:
            samples, sr = read_wav_mono_16k(tmp_wav)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid or corrupt WAV audio: {exc}") from exc
        vad_res = VoiceActivityDetector().analyze_samples(samples, sr)
        try:
            bt = MultilingualTranscriber(settings).transcribe_file(tmp_wav, language_mode=language_mode)
            asr_source = "faster_whisper"
        except WhisperUnavailableError as exc:
            if not fallback_text:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            bt = build_bilingual_transcript(fallback_text)
            asr_source = "text_fallback"
        metrics = compute_speech_metrics(bt.original_transcript, vad_res)
        return {
            "session_id": sess.id,
            "transcript": bt.model_dump(),
            "speech_metrics": metrics.model_dump(),
            "asr_source": asr_source,
        }
    finally:
        if not settings.retain_audio_temp:
            tmp_wav.unlink(missing_ok=True)


@router.post("/api/interviews/answer")
async def submit_answer(
    payload: SubmitAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    if sess.status not in ("in_progress", "paused"):
        raise HTTPException(status_code=400, detail=f"Session status '{sess.status}' does not accept answers.")

    q_obj = next((q for q in sess.questions if q.id == payload.question_id), None)
    if q_obj is None:
        raise HTTPException(status_code=404, detail="Question does not belong to this session.")

    if any(a.question_id == payload.question_id for a in sess.answers):
        raise HTTPException(status_code=409, detail="Duplicate submission: answer already recorded for this question.")

    bt = (
        BilingualTranscript(original_transcript="", normalized_transcript="")
        if payload.skipped
        else build_bilingual_transcript(payload.transcript_text, english_translation=payload.english_translation)
    )

    answer = InterviewAnswer(
        session_id=sess.id,
        question_id=payload.question_id,
        started_at_ms=payload.answer_start_ms,
        ended_at_ms=payload.answer_end_ms,
        skipped=payload.skipped,
        timeline_events=[],
    )
    db.add(answer)
    await db.flush()

    tr = Transcript(
        answer_id=answer.id,
        original_transcript=bt.original_transcript,
        normalized_transcript=bt.normalized_transcript,
        english_translation=bt.english_translation,
        primary_language=bt.primary_language,
        is_code_switched=bt.is_code_switched,
        preserved_technical_terms=bt.preserved_technical_terms,
        flagged_for_review=bt.flagged_for_review,
    )
    db.add(tr)
    await db.flush()

    for seg in bt.language_segments:
        db.add(
            LanguageSegmentRow(
                transcript_id=tr.id,
                segment_index=seg.segment_index,
                text=seg.text,
                start_ms=seg.start_ms,
                end_ms=seg.end_ms,
                detected_language=seg.detected_language,
                technical_terms=seg.technical_terms,
                confidence=seg.confidence,
                needs_review=seg.needs_review,
            )
        )

    if payload.speech_metrics:
        sm = payload.speech_metrics
        db.add(
            SpeechMetric(
                answer_id=answer.id,
                word_count=sm.word_count,
                speaking_duration_seconds=sm.speaking_duration_seconds,
                total_response_duration_seconds=sm.total_response_duration_seconds,
                words_per_minute=sm.words_per_minute,
                speech_activity_percentage=sm.speech_activity_percentage,
                long_pause_count=sm.long_pause_count,
                filler_counts=sm.filler_counts,
                total_filler_words=sm.total_filler_words,
                repeated_phrases=sm.repeated_phrases,
                suggestions=sm.suggestions,
            )
        )

    await db.commit()
    return {
        "answer_id": answer.id,
        "question_id": answer.question_id,
        "skipped": answer.skipped,
        "transcript": bt.model_dump(),
    }


@router.post("/api/interviews/visual-observations")
async def record_visual_observations(
    payload: VisualObservationsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    if not sess.camera_enabled:
        raise HTTPException(status_code=400, detail="Camera analysis is disabled for this session.")

    existing_res = await db.execute(
        select(VisualObservation.timestamp_ms).where(VisualObservation.session_id == sess.id)
    )
    seen_timestamps = {int(ts) for ts in existing_res.scalars().all()}

    processed: list[FrameObservation] = []
    saved_count = 0
    skipped_duplicates = 0

    for raw_obs in payload.observations:
        obs = raw_obs
        if raw_obs.landmarks is not None:
            enriched = extract_features_from_landmark_payload(
                raw_obs.landmarks,
                timestamp_ms=raw_obs.timestamp_ms,
                capture_interval_ms=raw_obs.capture_interval_ms or 3000,
            )
            if raw_obs.prediction_metadata:
                enriched.prediction_metadata = {**enriched.prediction_metadata, **raw_obs.prediction_metadata}
            obs = enriched
        elif not raw_obs.prediction_metadata:
            obs = raw_obs.model_copy(
                update={
                    "prediction_metadata": compute_prediction_metadata(
                        raw_obs,
                        detector="client_feature_capture",
                        capture_interval_ms=raw_obs.capture_interval_ms or 3000,
                    )
                }
            )

        processed.append(obs)
        if obs.timestamp_ms in seen_timestamps:
            skipped_duplicates += 1
            continue
        seen_timestamps.add(obs.timestamp_ms)

        face_features_json = {
            "head_center_x": obs.head_center_x,
            "head_center_y": obs.head_center_y,
            "face_box_area_ratio": obs.face_box_area_ratio,
            "gaze_horizontal_offset": obs.gaze_horizontal_offset,
            "gaze_vertical_offset": obs.gaze_vertical_offset,
            "expression_features": obs.expression_features.model_dump() if obs.expression_features else None,
        }
        body_features_json = obs.body_features.model_dump() if obs.body_features else {}

        db.add(
            VisualObservation(
                session_id=sess.id,
                question_id=payload.question_id,
                answer_id=payload.answer_id,
                timestamp_ms=obs.timestamp_ms,
                face_visible=obs.face_visible,
                face_count=obs.face_count,
                face_centered=obs.face_centered,
                face_partially_outside=obs.face_partially_outside,
                approx_camera_gaze=obs.approx_camera_gaze,
                head_yaw_deg=obs.head_yaw_deg,
                head_pitch_deg=obs.head_pitch_deg,
                head_roll_deg=obs.head_roll_deg,
                shoulders_visible=obs.shoulders_visible,
                shoulder_tilt_deg=obs.shoulder_tilt_deg,
                upper_body_distance_status=obs.upper_body_distance_status,
                brightness_luma=obs.brightness_luma,
                quality_flags=obs.quality_flags,
                capture_interval_ms=obs.capture_interval_ms or 3000,
                face_features_json=face_features_json,
                body_features_json=body_features_json,
                prediction_metadata_json=obs.prediction_metadata,
            )
        )
        saved_count += 1

    await db.commit()
    summary = summarize_visual_observations(processed)
    confidence_analysis = PredictionAggregator().analyze(processed)
    return {
        "saved_count": saved_count,
        "skipped_duplicates": skipped_duplicates,
        "capture_interval_ms": processed[0].capture_interval_ms if processed else 3000,
        "summary": summary.model_dump(),
        "confidence_analysis": confidence_analysis.model_dump(),
    }


async def _load_session_frame_observations(session_id: str, db: AsyncSession) -> list[FrameObservation]:
    vis_res = await db.execute(
        select(VisualObservation)
        .where(VisualObservation.session_id == session_id)
        .order_by(VisualObservation.timestamp_ms.asc())
    )
    frames: list[FrameObservation] = []
    for v in vis_res.scalars().all():
        ff = v.face_features_json or {}
        bf = v.body_features_json or {}
        expr_raw = ff.get("expression_features")
        frames.append(
            FrameObservation(
                timestamp_ms=v.timestamp_ms,
                face_visible=v.face_visible,
                face_count=v.face_count,
                face_centered=v.face_centered,
                face_partially_outside=bool(v.face_partially_outside),
                approx_camera_gaze=v.approx_camera_gaze,  # type: ignore[arg-type]
                head_center_x=ff.get("head_center_x"),
                head_center_y=ff.get("head_center_y"),
                face_box_area_ratio=ff.get("face_box_area_ratio"),
                head_yaw_deg=v.head_yaw_deg,
                head_pitch_deg=v.head_pitch_deg,
                head_roll_deg=v.head_roll_deg,
                gaze_horizontal_offset=ff.get("gaze_horizontal_offset"),
                gaze_vertical_offset=ff.get("gaze_vertical_offset"),
                shoulders_visible=v.shoulders_visible,
                shoulder_tilt_deg=v.shoulder_tilt_deg,
                upper_body_distance_status=v.upper_body_distance_status or "unavailable",  # type: ignore[arg-type]
                brightness_luma=v.brightness_luma,
                quality_flags=v.quality_flags or [],
                expression_features=FacialExpressionFeatures.model_validate(expr_raw) if expr_raw else None,
                body_features=BodyPostureFeatures.model_validate(bf) if bf else None,
                capture_interval_ms=v.capture_interval_ms or 3000,
                prediction_metadata=v.prediction_metadata_json or {},
            )
        )
    return frames


@router.post("/api/interviews/confidence-analysis")
async def analyze_confidence_signals(
    payload: ConfidenceAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    observations = list(payload.observations)
    if not observations and payload.session_id:
        sess = await _get_owned_session(payload.session_id, current_user.id, db)
        observations = await _load_session_frame_observations(sess.id, db)
    result = PredictionAggregator().analyze(observations, speech_metrics=payload.speech_metrics)
    return result.model_dump()


@router.get("/api/interviews/{session_id}/confidence-analysis")
async def get_session_confidence_analysis(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(session_id, current_user.id, db)
    observations = await _load_session_frame_observations(sess.id, db)
    result = PredictionAggregator().analyze(observations)
    return result.model_dump()


@router.post("/api/interviews/speech-metrics")
async def record_speech_metrics(
    payload: SpeechMetricsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    ans = next((a for a in sess.answers if a.id == payload.answer_id), None)
    if ans is None:
        raise HTTPException(status_code=404, detail="Answer not found in session.")

    vad = VADResult(
        sample_rate=16000,
        total_duration_ms=payload.total_duration_ms,
        speech_segments=[SpeechSegment(0, payload.speaking_duration_ms)],
        long_pause_timestamps_ms=payload.long_pause_timestamps_ms,
        speaking_duration_ms=payload.speaking_duration_ms,
        response_start_ms=0,
        response_end_ms=payload.total_duration_ms,
        speech_activity_percentage=round(
            (payload.speaking_duration_ms / max(payload.total_duration_ms, 1)) * 100.0, 2
        ),
        vad_backend="client_reported",
    )
    metrics = compute_speech_metrics(payload.transcript_text, vad)
    if ans.speech_metric is None:
        db.add(
            SpeechMetric(
                answer_id=ans.id,
                word_count=metrics.word_count,
                speaking_duration_seconds=metrics.speaking_duration_seconds,
                total_response_duration_seconds=metrics.total_response_duration_seconds,
                words_per_minute=metrics.words_per_minute,
                speech_activity_percentage=metrics.speech_activity_percentage,
                long_pause_count=metrics.long_pause_count,
                filler_counts=metrics.filler_counts,
                total_filler_words=metrics.total_filler_words,
                repeated_phrases=metrics.repeated_phrases,
                suggestions=metrics.suggestions,
            )
        )
    await db.commit()
    return metrics.model_dump()


@router.post("/api/interviews/evaluate")
async def evaluate_interview(
    payload: EvaluateSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    cv_data: StructuredCVData | None = None
    if sess.resume_id:
        res_cv = await db.execute(select(ExtractedCVData).where(ExtractedCVData.resume_id == sess.resume_id))
        row = res_cv.scalar_one_or_none()
        if row:
            cv_data = StructuredCVData.model_validate(row.structured_json)

    evaluator = AnswerEvaluator()
    q_map = {q.id: q for q in sess.questions}
    results: list[AnswerEvaluationResult] = []

    for ans in sess.answers:
        q_row = q_map.get(ans.question_id)
        if q_row is None:
            continue
        q_item = InterviewQuestionItem(
            question_id=q_row.id,
            question=q_row.question_text,
            question_ur=q_row.question_ur,
            category=q_row.category,  # type: ignore[arg-type]
            difficulty=q_row.difficulty,  # type: ignore[arg-type]
            expected_answer_concepts=q_row.expected_concepts or [],
            evaluation_rubric=q_row.evaluation_rubric or {},
            related_cv_skills=q_row.related_cv_skills or [],
            follow_up_instructions=q_row.follow_up_instructions or "",
        )
        tr_row = ans.transcript
        bt = BilingualTranscript(
            original_transcript=tr_row.original_transcript if tr_row else "",
            normalized_transcript=tr_row.normalized_transcript if tr_row else "",
            primary_language=(tr_row.primary_language if tr_row else "unknown"),  # type: ignore[arg-type]
        )
        record = SubmittedAnswerRecord(
            answer_id=ans.id,
            session_id=sess.id,
            question_id=ans.question_id,
            question_text=q_row.question_text,
            started_at_ms=ans.started_at_ms,
            ended_at_ms=ans.ended_at_ms,
            skipped=ans.skipped,
            transcript=bt,
        )
        t0 = time.perf_counter()
        ev = await evaluator.evaluate_answer(q_item, record, cv_data)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        if ans.evaluation is None:
            db.add(
                AnswerEvaluation(
                    answer_id=ans.id,
                    rubric_applied=ev.rubric_applied,
                    relevance=ev.relevance,
                    technical_accuracy=ev.technical_accuracy,
                    completeness=ev.completeness,
                    clarity=ev.clarity,
                    structure=ev.structure,
                    feedback_json=ev.model_dump(),
                    evaluation_source=ev.evaluation_source,
                )
            )
        db.add(
            ModelUsageLog(
                user_id=current_user.id,
                session_id=sess.id,
                task_name="answer_evaluation",
                model_name=ev.model_used or "deterministic_fallback",
                source=ev.evaluation_source,
                latency_ms=latency_ms,
                success=True,
            )
        )
        results.append(ev)

    await db.commit()
    return {"session_id": sess.id, "evaluations": [r.model_dump() for r in results]}


@router.post("/api/interviews/complete")
async def complete_interview(
    payload: CompleteSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)

    evals: list[AnswerEvaluationResult] = []
    speech_list: list[SpeechMetricsResult] = []
    for ans in sess.answers:
        if ans.evaluation is not None:
            evals.append(AnswerEvaluationResult.model_validate(ans.evaluation.feedback_json))
        if ans.speech_metric is not None:
            sm = ans.speech_metric
            speech_list.append(
                SpeechMetricsResult(
                    word_count=sm.word_count,
                    speaking_duration_seconds=sm.speaking_duration_seconds,
                    total_response_duration_seconds=sm.total_response_duration_seconds,
                    words_per_minute=sm.words_per_minute,
                    speech_activity_percentage=sm.speech_activity_percentage,
                    long_pause_count=sm.long_pause_count,
                    filler_counts=sm.filler_counts,
                    total_filler_words=sm.total_filler_words,
                    repeated_phrases=sm.repeated_phrases,
                    response_start_ms=ans.started_at_ms,
                    response_end_ms=ans.ended_at_ms,
                    suggestions=sm.suggestions,
                )
            )

    frames = await _load_session_frame_observations(sess.id, db)
    vis_summary = summarize_visual_observations(frames) if frames else None
    confidence_analysis = PredictionAggregator().analyze(frames) if frames else None
    from collections import Counter

    lang_counts = Counter(
        e.language_detected for e in evals if e.language_detected and e.language_detected != "unknown"
    )
    dominant_lang = (
        lang_counts.most_common(1)[0][0]
        if lang_counts
        else ("ur_script" if sess.language_preference == "ur" else "en")
    )
    presentation = compute_presentation_delivery_score(speech_list, vis_summary, language=dominant_lang)
    final_scores = compute_final_scores(evals, presentation, interview_type=sess.interview_type)  # type: ignore[arg-type]

    sess.status = "ended_early" if payload.ended_early else "completed"
    sess.completed_at = datetime.now(timezone.utc)
    sess.overall_score = final_scores.overall_coaching_score

    if sess.presentation_score is None:
        db.add(
            PresentationScore(
                session_id=sess.id,
                overall_score=presentation.overall_score,
                visual_score=presentation.visual_score,
                communication_score=presentation.communication_score,
                components_json=[c.model_dump() for c in presentation.components],
                final_breakdown_json=final_scores.model_dump(),
            )
        )
    else:
        sess.presentation_score.overall_score = presentation.overall_score
        sess.presentation_score.visual_score = presentation.visual_score
        sess.presentation_score.communication_score = presentation.communication_score
        sess.presentation_score.components_json = [c.model_dump() for c in presentation.components]
        sess.presentation_score.final_breakdown_json = final_scores.model_dump()

    await db.commit()
    return {
        "session_id": sess.id,
        "status": sess.status,
        "presentation_delivery": presentation.model_dump(),
        "final_scores": final_scores.model_dump(),
        "confidence_analysis": confidence_analysis.model_dump() if confidence_analysis else None,
    }


@router.post("/api/interviews/report")
async def generate_report(
    payload: GenerateReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(payload.session_id, current_user.id, db)
    if sess.presentation_score is None:
        raise HTTPException(status_code=400, detail="Complete the interview before generating a report.")

    from app.schemas.evaluation import FinalScoreBreakdown, PresentationDeliveryScore

    final_scores = FinalScoreBreakdown.model_validate(sess.presentation_score.final_breakdown_json)
    presentation = PresentationDeliveryScore(
        overall_score=sess.presentation_score.overall_score,
        visual_score=sess.presentation_score.visual_score,
        communication_score=sess.presentation_score.communication_score,
        components=sess.presentation_score.components_json,
    )

    q_map = {q.id: q for q in sess.questions}
    q_reports: list[QuestionReportEntry] = []
    evals: list[AnswerEvaluationResult] = []
    speech_list: list[SpeechMetricsResult] = []

    for ans in sess.answers:
        q_row = q_map.get(ans.question_id)
        if not q_row or not ans.evaluation:
            continue
        ev = AnswerEvaluationResult.model_validate(ans.evaluation.feedback_json)
        evals.append(ev)
        score_val = round((ev.relevance + ev.technical_accuracy + ev.completeness + ev.clarity + ev.structure) / 5.0, 1)
        sm_obj = None
        if ans.speech_metric:
            sm = ans.speech_metric
            sm_obj = SpeechMetricsResult(
                word_count=sm.word_count,
                speaking_duration_seconds=sm.speaking_duration_seconds,
                total_response_duration_seconds=sm.total_response_duration_seconds,
                words_per_minute=sm.words_per_minute,
                speech_activity_percentage=sm.speech_activity_percentage,
                long_pause_count=sm.long_pause_count,
                filler_counts=sm.filler_counts,
                total_filler_words=sm.total_filler_words,
                repeated_phrases=sm.repeated_phrases,
                response_start_ms=ans.started_at_ms,
                response_end_ms=ans.ended_at_ms,
                suggestions=sm.suggestions,
            )
            speech_list.append(sm_obj)

        q_reports.append(
            QuestionReportEntry(
                question_id=q_row.id,
                question_text=q_row.question_text,
                original_spoken_answer=ans.transcript.original_transcript if ans.transcript else "",
                normalized_transcript=ans.transcript.normalized_transcript if ans.transcript else "",
                language_detected=ans.transcript.primary_language if ans.transcript else "unknown",
                english_translation=ans.transcript.english_translation if ans.transcript else None,
                answer_score=score_val,
                evaluation_source=ev.evaluation_source,
                model_used=ev.model_used,
                evaluation=ev,
                speech_metrics=sm_obj,
            )
        )

    plan = generate_seven_day_plan(final_scores, evals, presentation, speech_list)
    has_fallback = any(qr.evaluation_source == "deterministic_fallback" for qr in q_reports)
    transparency_note = (
        "Some answers were scored with a simple rule-based check because the local AI model was unavailable. "
        "Treat these scores as rough guidance."
        if has_fallback
        else None
    )
    report_payload = InterviewReportPayload(
        session_id=sess.id,
        candidate_name=current_user.full_name,
        job_role=sess.job_role,
        interview_type=sess.interview_type,
        report_language=payload.report_language,
        final_scores=final_scores,
        presentation_delivery=presentation,
        evaluation_transparency_note=transparency_note,
        question_reports=q_reports,
        improvement_plan=plan,
        generated_at_iso=datetime.now(timezone.utc).isoformat(),
    )

    settings = get_settings()
    rep_dir = settings.storage_dir / "reports" / current_user.id / sess.id
    exporter = ReportGenerator()
    exporter.export_json(report_payload, rep_dir / "report.json")
    docx_path = exporter.export_docx(report_payload, rep_dir / "report.docx")
    pdf_path = exporter.export_pdf(report_payload, rep_dir / "report.pdf")

    if sess.improvement_plan is None:
        db.add(
            ImprovementPlan(
                session_id=sess.id,
                strongest_areas=plan.strongest_areas,
                weakest_areas=plan.weakest_areas,
                days_json=[d.model_dump() for d in plan.days],
            )
        )
    if sess.report is None:
        db.add(
            InterviewReport(
                session_id=sess.id,
                report_language=payload.report_language,
                report_json=report_payload.model_dump(),
                pdf_path=str(pdf_path),
                docx_path=str(docx_path),
            )
        )
    else:
        sess.report.report_json = report_payload.model_dump()
        sess.report.pdf_path = str(pdf_path)
        sess.report.docx_path = str(docx_path)

    await db.commit()
    return report_payload.model_dump()


@router.get("/api/interviews/history")
async def interview_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(InterviewSession)
        .where(InterviewSession.user_id == current_user.id)
        .order_by(InterviewSession.created_at.desc())
    )
    sessions = res.scalars().all()
    return {
        "sessions": [
            {
                "session_id": s.id,
                "job_role": s.job_role,
                "interview_type": s.interview_type,
                "language_preference": s.language_preference,
                "status": s.status,
                "overall_score": s.overall_score,
                "created_at": s.created_at.isoformat(),
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in sessions
        ]
    }


@router.get("/api/interviews/{session_id}/report")
async def get_interview_report(
    session_id: str,
    format: str = Query("json", pattern="^(json|pdf|docx)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(session_id, current_user.id, db)
    if sess.report is None:
        raise HTTPException(status_code=404, detail="Report has not been generated for this session.")
    if format == "json":
        return sess.report.report_json
    if format == "pdf" and sess.report.pdf_path and Path(sess.report.pdf_path).exists():
        return FileResponse(sess.report.pdf_path, media_type="application/pdf", filename=f"report_{session_id}.pdf")
    if format == "docx" and sess.report.docx_path and Path(sess.report.docx_path).exists():
        return FileResponse(
            sess.report.docx_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=f"report_{session_id}.docx",
        )
    raise HTTPException(status_code=404, detail=f"Requested format '{format}' file is missing.")


@router.delete("/api/interviews/{session_id}")
async def delete_interview(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await _get_owned_session(session_id, current_user.id, db)
    if sess.report:
        for p in (sess.report.pdf_path, sess.report.docx_path):
            if p:
                Path(p).unlink(missing_ok=True)
    await db.delete(sess)
    await db.commit()
    return {"deleted": True, "session_id": session_id}


@router.get("/api/dashboard/progress")
async def dashboard_progress(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(InterviewSession)
        .options(selectinload(InterviewSession.improvement_plan))
        .where(InterviewSession.user_id == current_user.id)
        .order_by(InterviewSession.created_at.desc())
    )
    sessions = res.scalars().all()
    completed = [s for s in sessions if s.overall_score is not None]
    avg_score = round(sum(s.overall_score for s in completed if s.overall_score is not None) / len(completed), 1) if completed else None
    latest_plan = next((s.improvement_plan for s in sessions if s.improvement_plan is not None), None)

    return {
        "total_interviews": len(sessions),
        "completed_interviews": len(completed),
        "average_score": avg_score,
        "recent_scores": [
            {"session_id": s.id, "job_role": s.job_role, "score": s.overall_score, "created_at": s.created_at.isoformat()}
            for s in completed[:10]
        ],
        "active_goals": latest_plan.days_json[:3] if latest_plan else [],
    }


@router.websocket("/ws/interviews/{session_id}")
async def interview_websocket(websocket: WebSocket, session_id: str):
    """Authenticated WebSocket channel for live session status, transcript partials, and frame observation acks."""
    user = await authenticate_websocket(websocket)
    if user is None:
        await websocket.close(code=1008)
        return
    async with db_session.AsyncSessionLocal() as db:
        owned = await db.execute(
            select(InterviewSession.id).where(
                InterviewSession.id == session_id, InterviewSession.user_id == user.id
            )
        )
        if owned.scalar_one_or_none() is None:
            await websocket.close(code=1008)
            return

    await websocket.accept()
    MAX_TEXT = 4000
    try:
        await websocket.send_json({"type": "connected", "session_id": session_id})
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            msg_type = msg.get("type", "ping")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
            elif msg_type == "visual_frame_metrics":
                await websocket.send_json(
                    {
                        "type": "visual_ack",
                        "timestamp_ms": msg.get("timestamp_ms", 0),
                        "face_visible": msg.get("face_visible", False),
                    }
                )
            elif msg_type == "transcript_partial":
                text = str(msg.get("text", ""))[:MAX_TEXT]
                bt = build_bilingual_transcript(text)
                await websocket.send_json(
                    {
                        "type": "transcript_ack",
                        "primary_language": bt.primary_language,
                        "technical_terms": bt.preserved_technical_terms,
                    }
                )
    except WebSocketDisconnect:
        return
