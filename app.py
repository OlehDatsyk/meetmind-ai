"""
MeetMind AI - app.py

FastAPI application entry point. Exposes the REST API and serves the
Jinja2/vanilla-JS frontend. This file must live in the repository root
and expose `app = FastAPI(...)` for Render (uvicorn app:app).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

import analysis_service
import export_service
import meeting_service
import models
from ai_router import AIRouterError, get_ai_router
from config import get_settings
from database import get_db, init_db
from schemas import (
    AnswerOut,
    FollowUpEmailOut,
    FollowUpEmailRequest,
    GlobalAskOut,
    GlobalAskRequest,
    MeetingCreate,
    MeetingListOut,
    MeetingOut,
    MeetingUpdate,
    MessageOut,
    ProcessingStatusOut,
    ProviderTestOut,
    QuestionRequest,
    SpeakerRename,
    TranscriptOut,
    TranscriptUpdate,
)
from transcription_service import AudioValidationError, TranscriptionError, get_transcription_service, validate_and_save_upload

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("meetmind.app")

settings = get_settings()

app = FastAPI(
    title="MeetMind AI",
    description="AI-Powered Meeting Transcription, Intelligence & Action Assistant",
    version="1.0.0",
)

if settings.ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    logger.info("MeetMind AI started. Env=%s DB=%s", settings.APP_ENV, settings.DATABASE_URL.split("://")[0])


# ---------------------------------------------------------------------------
# Error handling - never leak stack traces to clients
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": "internal_server_error", "detail": "An unexpected error occurred."})


def _meeting_or_404(db: Session, meeting_id: str) -> models.Meeting:
    meeting = meeting_service.get_meeting(db, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return meeting


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def index(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "app_name": settings.APP_NAME, "app_subtitle": settings.APP_SUBTITLE, "app_author": settings.APP_AUTHOR},
    )


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": app.version,
        "environment": settings.APP_ENV,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# ---------------------------------------------------------------------------
# Meetings
# ---------------------------------------------------------------------------

@app.post("/api/meetings", response_model=MeetingOut)
async def create_meeting(payload: MeetingCreate, db: Session = Depends(get_db)):
    meeting = meeting_service.create_meeting(db, payload)
    return meeting


@app.get("/api/meetings", response_model=MeetingListOut)
async def list_meetings(
    q: Optional[str] = None,
    meeting_type: Optional[str] = None,
    ai_provider: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    meetings, total = meeting_service.list_meetings(
        db, q=q, meeting_type=meeting_type, ai_provider=ai_provider, status=status,
        date_from=date_from, date_to=date_to, limit=limit, offset=offset,
    )
    return {"meetings": meetings, "total": total}


@app.get("/api/meetings/{meeting_id}", response_model=MeetingOut)
async def get_meeting(meeting_id: str, db: Session = Depends(get_db)):
    return _meeting_or_404(db, meeting_id)


@app.put("/api/meetings/{meeting_id}", response_model=MeetingOut)
async def update_meeting(meeting_id: str, payload: MeetingUpdate, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    return meeting_service.update_meeting(db, meeting, payload)


@app.delete("/api/meetings/{meeting_id}", response_model=MessageOut)
async def delete_meeting(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    meeting_service.delete_meeting(db, meeting)
    return {"message": "Meeting deleted."}


# ---------------------------------------------------------------------------
# Audio upload
# ---------------------------------------------------------------------------

@app.post("/api/meetings/{meeting_id}/audio", response_model=MeetingOut)
async def upload_audio(meeting_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    try:
        internal_name, display_name, size, mime = await validate_and_save_upload(file, settings.UPLOAD_DIR)
    except AudioValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Replace any previous audio file for this meeting
    if meeting.audio_filename:
        old_path = settings.UPLOAD_DIR / meeting.audio_filename
        old_path.unlink(missing_ok=True)

    meeting.audio_filename = internal_name
    meeting.audio_original_name = display_name
    meeting.audio_mime_type = mime
    meeting.status = models.MeetingStatus.UPLOADED.value
    db.commit()
    db.refresh(meeting)
    return meeting


# ---------------------------------------------------------------------------
# Processing (transcribe / analyze / full pipeline / status)
# ---------------------------------------------------------------------------

@app.post("/api/meetings/{meeting_id}/transcribe", response_model=MessageOut)
async def transcribe_meeting(meeting_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.audio_filename:
        raise HTTPException(status_code=400, detail="Upload audio for this meeting before transcribing.")
    if not get_transcription_service().is_available():
        raise HTTPException(
            status_code=503,
            detail="Transcription is unavailable because no OpenAI API key is configured (OPENAI_API_KEY).",
        )
    background_tasks.add_task(_run_async, meeting_service.run_transcription_only(meeting_id))
    return {"message": "Transcription started. Poll GET /api/meetings/{id}/status for progress."}


@app.post("/api/meetings/{meeting_id}/analyze", response_model=MessageOut)
async def analyze_meeting(meeting_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    transcript = db.query(models.Transcript).filter(models.Transcript.meeting_id == meeting_id).first()
    if not transcript:
        raise HTTPException(status_code=400, detail="Transcribe this meeting before running analysis.")
    router = get_ai_router()
    if not router.configured_providers():
        raise HTTPException(status_code=503, detail="No AI provider is configured. Add at least one API key to enable analysis.")
    background_tasks.add_task(_run_async, meeting_service.run_analysis_only(meeting_id))
    return {"message": "Analysis started. Poll GET /api/meetings/{id}/status for progress."}


@app.post("/api/meetings/{meeting_id}/process", response_model=MessageOut)
async def process_meeting(meeting_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Convenience endpoint: runs transcription + full analysis in one background job."""
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.audio_filename:
        raise HTTPException(status_code=400, detail="Upload audio for this meeting before processing.")
    if not get_transcription_service().is_available():
        raise HTTPException(status_code=503, detail="Transcription is unavailable because no OpenAI API key is configured.")
    background_tasks.add_task(_run_async, meeting_service.run_full_pipeline(meeting_id))
    return {"message": "Processing started. Poll GET /api/meetings/{id}/status for progress."}


async def _run_async(coro) -> None:
    try:
        await coro
    except Exception:  # noqa: BLE001
        logger.exception("Background task failed")


@app.get("/api/meetings/{meeting_id}/status", response_model=ProcessingStatusOut)
async def processing_status(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    job = meeting_service.get_latest_job(db, meeting_id)
    if not job:
        return {
            "meeting_id": meeting_id,
            "status": meeting.status,
            "current_step": None,
            "progress_percent": 100 if meeting.status == models.MeetingStatus.COMPLETED.value else 0,
            "error_message": meeting.error_message,
            "started_at": meeting.created_at,
            "finished_at": None,
        }
    return {
        "meeting_id": meeting_id,
        "status": job.status,
        "current_step": job.current_step,
        "progress_percent": job.progress_percent,
        "error_message": job.error_message,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


# ---------------------------------------------------------------------------
# Transcript
# ---------------------------------------------------------------------------

def _transcript_out(meeting: models.Meeting) -> dict:
    t = meeting.transcript
    if not t:
        raise HTTPException(status_code=404, detail="No transcript available for this meeting yet.")
    return {
        "id": t.id,
        "meeting_id": meeting.id,
        "original_text": t.original_text,
        "edited_text": t.edited_text,
        "current_text": t.current_text,
        "language": t.language,
        "duration_seconds": t.duration_seconds,
        "word_count": t.word_count,
        "processing_time_seconds": t.processing_time_seconds,
        "provider": t.provider,
        "has_speaker_labels": t.has_speaker_labels,
        "created_at": t.created_at,
        "edited_at": t.edited_at,
        "segments": meeting.segments,
    }


@app.get("/api/meetings/{meeting_id}/transcript", response_model=TranscriptOut)
async def get_transcript(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    return _transcript_out(meeting)


@app.put("/api/meetings/{meeting_id}/transcript", response_model=TranscriptOut)
async def edit_transcript(meeting_id: str, payload: TranscriptUpdate, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.transcript:
        raise HTTPException(status_code=404, detail="No transcript available for this meeting yet.")
    meeting.transcript.edited_text = payload.edited_text
    meeting.transcript.edited_at = datetime.utcnow()
    db.commit()
    return _transcript_out(meeting)


@app.post("/api/meetings/{meeting_id}/transcript/rename-speaker", response_model=TranscriptOut)
async def rename_speaker(meeting_id: str, payload: SpeakerRename, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.segments or not any(s.speaker for s in meeting.segments):
        raise HTTPException(
            status_code=400,
            detail="Speaker renaming is unavailable because this transcript has no speaker labels "
                   "(diarization was not available from the transcription provider).",
        )
    changed = False
    for seg in meeting.segments:
        if seg.speaker == payload.from_label:
            seg.speaker = payload.to_name
            changed = True
    if not changed:
        raise HTTPException(status_code=404, detail=f"No segments found with speaker label '{payload.from_label}'.")
    db.commit()
    return _transcript_out(meeting)


# ---------------------------------------------------------------------------
# Analysis / report / minutes / follow-up email
# ---------------------------------------------------------------------------

@app.get("/api/meetings/{meeting_id}/analysis")
async def get_analysis(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.report:
        raise HTTPException(status_code=404, detail="No analysis available for this meeting yet.")
    r = meeting.report
    return {
        "summary": {
            "executive_summary": r.executive_summary,
            "short_summary": r.short_summary,
            "detailed_summary": r.detailed_summary,
            "key_points": export_service.json_list(r.key_points_json),
            "meeting_outcome": r.meeting_outcome,
            "topics": [t.name for t in meeting.topics],
            "tone_label": r.tone_label,
            "tone_note": r.tone_note,
        },
        "decisions": [{"id": d.id, "decision": d.decision_text, "context": d.context, "status": d.status} for d in meeting.decisions],
        "action_items": [
            {
                "id": a.id, "task": a.task, "owner": a.owner, "deadline": a.deadline_text,
                "deadline_normalized": a.deadline_date, "priority": a.priority, "status": a.status, "evidence": a.evidence,
            }
            for a in meeting.action_items
        ],
        "questions": [{"id": q.id, "text": q.question_text, "category": q.category} for q in meeting.questions],
        "blockers": export_service.json_list(r.blockers_json),
        "next_steps": export_service.json_list(r.next_steps_json),
        "ai_provider_used": r.ai_provider_used,
    }


@app.get("/api/meetings/{meeting_id}/report")
async def get_report(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    return export_service.build_meeting_report(meeting)


@app.get("/api/meetings/{meeting_id}/minutes", response_class=PlainTextResponse)
async def get_minutes(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    return export_service.build_meeting_minutes(meeting)


@app.post("/api/meetings/{meeting_id}/follow-up-email", response_model=FollowUpEmailOut)
async def follow_up_email(meeting_id: str, payload: FollowUpEmailRequest, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.report:
        raise HTTPException(status_code=400, detail="Run analysis on this meeting before generating a follow-up email.")
    result = await analysis_service.generate_follow_up_email(meeting, payload.tone, meeting.ai_provider_mode)
    return result


# ---------------------------------------------------------------------------
# Q&A
# ---------------------------------------------------------------------------

@app.post("/api/meetings/{meeting_id}/question", response_model=AnswerOut)
async def ask_meeting_question(meeting_id: str, payload: QuestionRequest, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    if not meeting.transcript:
        raise HTTPException(status_code=400, detail="This meeting has no transcript yet, so it can't be asked about.")
    try:
        result = await analysis_service.answer_question(
            meeting_id, payload.question, meeting.transcript.current_text, meeting.ai_provider_mode
        )
    except AIRouterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result


@app.post("/api/ask", response_model=GlobalAskOut)
async def ask_across_meetings(payload: GlobalAskRequest, db: Session = Depends(get_db)):
    result = await analysis_service.ask_across_meetings(db, payload.question, payload.meeting_ids)
    return result


# ---------------------------------------------------------------------------
# Action items (global)
# ---------------------------------------------------------------------------

@app.get("/api/action-items")
async def list_action_items(
    status: Optional[str] = None,
    owner: Optional[str] = None,
    priority: Optional[str] = None,
    meeting_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.ActionItem)
    if status:
        query = query.filter(models.ActionItem.status == status)
    if owner:
        query = query.filter(models.ActionItem.owner.ilike(f"%{owner}%"))
    if priority:
        query = query.filter(models.ActionItem.priority == priority)
    if meeting_id:
        query = query.filter(models.ActionItem.meeting_id == meeting_id)
    items = query.order_by(models.ActionItem.created_at.desc()).all()
    return {
        "action_items": [
            {
                "id": a.id, "meeting_id": a.meeting_id, "meeting_title": a.meeting.title if a.meeting else None,
                "task": a.task, "owner": a.owner, "deadline_text": a.deadline_text, "deadline_date": a.deadline_date,
                "priority": a.priority, "status": a.status, "evidence": a.evidence, "created_at": a.created_at,
            }
            for a in items
        ],
        "total": len(items),
    }


@app.put("/api/action-items/{item_id}")
async def update_action_item(item_id: str, payload: dict, db: Session = Depends(get_db)):
    item = db.get(models.ActionItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Action item not found.")
    for field in ("task", "owner", "deadline_text", "priority", "status"):
        if field in payload and payload[field] is not None:
            setattr(item, field, payload[field])
    db.commit()
    db.refresh(item)
    return {
        "id": item.id, "meeting_id": item.meeting_id, "task": item.task, "owner": item.owner,
        "deadline_text": item.deadline_text, "deadline_date": item.deadline_date,
        "priority": item.priority, "status": item.status, "evidence": item.evidence,
    }


@app.get("/api/action-items/export/csv")
async def export_action_items_csv_endpoint(meeting_id: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(models.ActionItem)
    if meeting_id:
        query = query.filter(models.ActionItem.meeting_id == meeting_id)
    items = query.order_by(models.ActionItem.created_at.desc()).all()
    csv_text = export_service.export_action_items_csv(items)
    return Response(content=csv_text, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=action_items.csv"})


# ---------------------------------------------------------------------------
# Decisions (global)
# ---------------------------------------------------------------------------

@app.get("/api/decisions")
async def list_decisions(status: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(models.Decision)
    if status:
        query = query.filter(models.Decision.status == status)
    decisions = query.order_by(models.Decision.created_at.desc()).all()
    return {
        "decisions": [
            {
                "id": d.id, "meeting_id": d.meeting_id, "meeting_title": d.meeting.title if d.meeting else None,
                "decision_text": d.decision_text, "context": d.context, "status": d.status, "created_at": d.created_at,
            }
            for d in decisions
        ],
        "total": len(decisions),
    }


# ---------------------------------------------------------------------------
# Export (per meeting)
# ---------------------------------------------------------------------------

@app.get("/api/meetings/{meeting_id}/export/txt", response_class=PlainTextResponse)
async def export_txt(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    content = export_service.export_transcript_txt(meeting)
    return Response(content=content, media_type="text/plain",
                     headers={"Content-Disposition": f"attachment; filename=meeting_{meeting_id}_transcript.txt"})


@app.get("/api/meetings/{meeting_id}/export/markdown", response_class=PlainTextResponse)
async def export_markdown(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    content = export_service.export_report_markdown(meeting)
    return Response(content=content, media_type="text/markdown",
                     headers={"Content-Disposition": f"attachment; filename=meeting_{meeting_id}_notes.md"})


@app.get("/api/meetings/{meeting_id}/export/json")
async def export_json(meeting_id: str, db: Session = Depends(get_db)):
    meeting = _meeting_or_404(db, meeting_id)
    return export_service.build_meeting_report(meeting)


# ---------------------------------------------------------------------------
# AI providers
# ---------------------------------------------------------------------------

@app.get("/api/ai/providers")
async def get_providers(db: Session = Depends(get_db)):
    router = get_ai_router()
    out = []
    for name, provider in router.providers.items():
        last_log = (
            db.query(models.AILog)
            .filter(models.AILog.provider_used == name)
            .order_by(models.AILog.created_at.desc())
            .first()
        )
        out.append(
            {
                "name": name,
                "configured": provider.is_configured(),
                "model": provider.model_name() if provider.is_configured() else None,
                "last_used_at": last_log.created_at if last_log else None,
                "last_used_success": last_log.success if last_log else None,
            }
        )
    return {
        "providers": out,
        "primary_mode": settings.PRIMARY_AI_PROVIDER,
        "transcription_provider": {
            "name": "openai_whisper",
            "label": "OpenAI Whisper (whisper-1)",
            "configured": get_transcription_service().is_available(),
        },
    }


@app.post("/api/ai/test/{provider}", response_model=ProviderTestOut)
async def test_provider(provider: str):
    router = get_ai_router()
    if provider not in router.providers:
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider}'.")
    p = router.providers[provider]
    if not p.is_configured():
        return {"provider": provider, "success": False, "latency_ms": None, "message": f"{provider} is not configured (no API key set)."}
    start = time.perf_counter()
    try:
        await p.complete(
            "You are a connectivity test. Respond only with JSON.",
            'Respond with exactly: {"ok": true}',
            json_mode=True,
            max_tokens=20,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        return {"provider": provider, "success": True, "latency_ms": latency_ms, "message": f"{provider} responded successfully."}
    except Exception as exc:  # noqa: BLE001
        latency_ms = int((time.perf_counter() - start) * 1000)
        message = getattr(exc, "message", str(exc))
        return {"provider": provider, "success": False, "latency_ms": latency_ms, "message": message}


# ---------------------------------------------------------------------------
# Analytics / dashboard
# ---------------------------------------------------------------------------

@app.get("/api/analytics")
async def analytics(db: Session = Depends(get_db)):
    meetings = db.query(models.Meeting).all()
    action_items = db.query(models.ActionItem).all()
    decisions = db.query(models.Decision).all()

    total_hours = sum((m.audio_duration_seconds or 0) for m in meetings) / 3600.0
    open_items = [a for a in action_items if a.status in ("Open", "In Progress")]

    now = datetime.utcnow()
    upcoming = [
        a for a in action_items
        if a.deadline_date and a.status not in ("Completed", "Cancelled")
        and a.deadline_date >= now.date().isoformat()
    ]

    by_type: dict[str, int] = {}
    for m in meetings:
        by_type[m.meeting_type] = by_type.get(m.meeting_type, 0) + 1

    by_provider: dict[str, int] = {}
    for m in meetings:
        if m.ai_provider_used:
            by_provider[m.ai_provider_used] = by_provider.get(m.ai_provider_used, 0) + 1

    by_status: dict[str, int] = {}
    for a in action_items:
        by_status[a.status] = by_status.get(a.status, 0) + 1

    over_time: dict[str, int] = {}
    for m in meetings:
        day = m.created_at.strftime("%Y-%m-%d") if m.created_at else "unknown"
        over_time[day] = over_time.get(day, 0) + 1
    over_time_sorted = [{"date": k, "count": v} for k, v in sorted(over_time.items())]

    return {
        "total_meetings": len(meetings),
        "total_meeting_hours": round(total_hours, 2),
        "total_action_items": len(action_items),
        "open_action_items": len(open_items),
        "total_decisions": len(decisions),
        "upcoming_deadlines": len(upcoming),
        "meetings_over_time": over_time_sorted,
        "meetings_by_type": [{"type": k, "count": v} for k, v in by_type.items()],
        "ai_provider_usage": [{"provider": k, "count": v} for k, v in by_provider.items()],
        "action_items_by_status": [{"status": k, "count": v} for k, v in by_status.items()],
    }


@app.get("/api/meeting-types")
async def meeting_types():
    return {"types": [t.value for t in models.MeetingType]}
