"""
MeetMind AI - meeting_service.py

CRUD operations for meetings plus the background processing pipeline that
orchestrates transcription (transcription_service.py) and meeting
intelligence (analysis_service.py).

    Audio ready
      -> ProcessingJob(status=Queued)
      -> Transcribing  (transcription_service)
      -> Analysing     (analysis_service, 3 grounded stages)
      -> Completed / Failed
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

import models
from config import get_settings
from database import db_session
from schemas import MeetingCreate, MeetingUpdate

logger = logging.getLogger("meetmind.meeting_service")
settings = get_settings()


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def create_meeting(db: Session, data: MeetingCreate) -> models.Meeting:
    meeting = models.Meeting(
        title=data.title.strip(),
        meeting_date=data.meeting_date,
        meeting_type=data.meeting_type or models.MeetingType.GENERAL.value,
        notes=data.notes,
        ai_provider_mode=(data.ai_provider_mode or "automatic").lower(),
        status=models.MeetingStatus.CREATED.value,
    )
    db.add(meeting)
    db.flush()
    for name in data.participants:
        name = (name or "").strip()
        if name:
            db.add(models.Participant(meeting_id=meeting.id, name=name))
    db.commit()
    db.refresh(meeting)
    return meeting


def get_meeting(db: Session, meeting_id: str) -> Optional[models.Meeting]:
    return db.get(models.Meeting, meeting_id)


def list_meetings(
    db: Session,
    q: Optional[str] = None,
    meeting_type: Optional[str] = None,
    ai_provider: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[models.Meeting], int]:
    query = db.query(models.Meeting)

    if meeting_type:
        query = query.filter(models.Meeting.meeting_type == meeting_type)
    if ai_provider:
        query = query.filter(models.Meeting.ai_provider_mode == ai_provider)
    if status:
        query = query.filter(models.Meeting.status == status)
    if date_from:
        query = query.filter(models.Meeting.meeting_date >= date_from)
    if date_to:
        query = query.filter(models.Meeting.meeting_date <= date_to)

    if q:
        like = f"%{q.strip()}%"
        participant_meeting_ids = (
            db.query(models.Participant.meeting_id).filter(models.Participant.name.ilike(like)).subquery()
        )
        transcript_meeting_ids = (
            db.query(models.Transcript.meeting_id)
            .filter(or_(models.Transcript.original_text.ilike(like), models.Transcript.edited_text.ilike(like)))
            .subquery()
        )
        topic_meeting_ids = db.query(models.Topic.meeting_id).filter(models.Topic.name.ilike(like)).subquery()
        action_meeting_ids = db.query(models.ActionItem.meeting_id).filter(models.ActionItem.task.ilike(like)).subquery()
        decision_meeting_ids = (
            db.query(models.Decision.meeting_id).filter(models.Decision.decision_text.ilike(like)).subquery()
        )
        query = query.filter(
            or_(
                models.Meeting.title.ilike(like),
                models.Meeting.notes.ilike(like),
                models.Meeting.id.in_(participant_meeting_ids),
                models.Meeting.id.in_(transcript_meeting_ids),
                models.Meeting.id.in_(topic_meeting_ids),
                models.Meeting.id.in_(action_meeting_ids),
                models.Meeting.id.in_(decision_meeting_ids),
            )
        )

    total = query.count()
    meetings = query.order_by(models.Meeting.created_at.desc()).offset(offset).limit(limit).all()
    return meetings, total


def update_meeting(db: Session, meeting: models.Meeting, data: MeetingUpdate) -> models.Meeting:
    if data.title is not None:
        title = data.title.strip()
        if title:
            meeting.title = title
    if data.meeting_date is not None:
        meeting.meeting_date = data.meeting_date
    if data.meeting_type is not None:
        meeting.meeting_type = data.meeting_type
    if data.notes is not None:
        meeting.notes = data.notes
    if data.ai_provider_mode is not None:
        meeting.ai_provider_mode = data.ai_provider_mode.lower()
    if data.participants is not None:
        db.query(models.Participant).filter(models.Participant.meeting_id == meeting.id).delete()
        for name in data.participants:
            name = (name or "").strip()
            if name:
                db.add(models.Participant(meeting_id=meeting.id, name=name))
    db.commit()
    db.refresh(meeting)
    return meeting


def delete_meeting(db: Session, meeting: models.Meeting) -> None:
    if meeting.audio_filename:
        audio_path = settings.UPLOAD_DIR / meeting.audio_filename
        try:
            audio_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete audio file for meeting %s", meeting.id)
    db.delete(meeting)
    db.commit()


# ---------------------------------------------------------------------------
# Processing job helpers
# ---------------------------------------------------------------------------

def create_job(db: Session, meeting_id: str) -> models.ProcessingJob:
    job = models.ProcessingJob(
        meeting_id=meeting_id,
        status=models.ProcessingStatus.UPLOADED.value,
        current_step="Uploading audio...",
        progress_percent=5,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_latest_job(db: Session, meeting_id: str) -> Optional[models.ProcessingJob]:
    return (
        db.query(models.ProcessingJob)
        .filter(models.ProcessingJob.meeting_id == meeting_id)
        .order_by(models.ProcessingJob.started_at.desc())
        .first()
    )


def _update_job(db: Session, job: models.ProcessingJob, *, status: str, step: str, progress: int, error: Optional[str] = None) -> None:
    job.status = status
    job.current_step = step
    job.progress_percent = progress
    if error:
        job.error_message = error
    if status in (models.ProcessingStatus.COMPLETED.value, models.ProcessingStatus.FAILED.value):
        job.finished_at = datetime.now(timezone.utc)
    db.add(job)
    db.commit()


# ---------------------------------------------------------------------------
# Full pipeline (runs in a background task, so it owns its own DB session)
# ---------------------------------------------------------------------------

def run_full_pipeline_sync(meeting_id: str) -> None:
    """Synchronous entry point suitable for FastAPI BackgroundTasks.
    Owns its own DB session (must not reuse a request-scoped session)."""
    import asyncio

    asyncio.run(run_full_pipeline(meeting_id))


async def run_full_pipeline(meeting_id: str) -> None:
    from analysis_service import run_full_analysis
    from transcription_service import get_transcription_service, TranscriptionError

    pipeline_start = time.perf_counter()

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        if not meeting:
            return
        job = create_job(db, meeting_id)
        job_id = job.id
        meeting.status = models.MeetingStatus.QUEUED.value
        db.commit()

    # ---- Transcription stage ----
    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        job = db.get(models.ProcessingJob, job_id)
        meeting.status = models.MeetingStatus.TRANSCRIBING.value
        _update_job(db, job, status=models.ProcessingStatus.TRANSCRIBING.value, step="Transcribing audio...", progress=20)

        if not meeting.audio_filename:
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=0,
                        error="No audio file is attached to this meeting.")
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = "No audio file is attached to this meeting."
            db.commit()
            return

        audio_path = settings.UPLOAD_DIR / meeting.audio_filename
        service = get_transcription_service()
        try:
            result = await service.transcribe(audio_path)
        except TranscriptionError as exc:
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=0, error=exc.message)
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = exc.message
            db.commit()
            return
        except Exception as exc:  # noqa: BLE001
            safe_msg = "Transcription failed due to an unexpected error."
            logger.exception("Unexpected transcription failure for meeting %s", meeting_id)
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=0, error=safe_msg)
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = safe_msg
            db.commit()
            return

        transcript = models.Transcript(
            meeting_id=meeting.id,
            original_text=result.text,
            language=result.language,
            duration_seconds=result.duration_seconds,
            word_count=result.word_count,
            processing_time_seconds=result.processing_time_seconds,
            provider=result.provider,
            has_speaker_labels=result.has_speaker_labels,
        )
        db.add(transcript)
        for idx, seg in enumerate(result.segments):
            db.add(
                models.TranscriptSegment(
                    meeting_id=meeting.id,
                    order_index=idx,
                    start_time=seg.start,
                    end_time=seg.end,
                    text=seg.text,
                    speaker=seg.speaker,
                )
            )
        meeting.transcription_provider = result.provider
        meeting.audio_duration_seconds = result.duration_seconds
        _update_job(db, job, status=models.ProcessingStatus.ANALYSING.value, step="Analysing transcript...", progress=45)
        meeting.status = models.MeetingStatus.ANALYSING.value
        db.commit()

        transcript_text = transcript.current_text
        provider_mode = meeting.ai_provider_mode

        if settings.DELETE_AUDIO_AFTER_TRANSCRIPTION:
            try:
                audio_path.unlink(missing_ok=True)
            except OSError:
                pass

    # ---- Analysis stage (3 grounded AI calls, real progress updates) ----
    try:
        provider_used = await run_full_analysis(
            meeting_id=meeting_id,
            transcript_text=transcript_text,
            provider_mode=provider_mode,
            on_progress=lambda step, pct: _report_progress(job_id, step, pct),
        )
    except Exception as exc:  # noqa: BLE001
        with db_session() as db:
            meeting = get_meeting(db, meeting_id)
            job = db.get(models.ProcessingJob, job_id)
            safe_msg = str(exc)[:400] if str(exc) else "Meeting analysis failed."
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=45, error=safe_msg)
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = safe_msg
            db.commit()
        return

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        job = db.get(models.ProcessingJob, job_id)
        meeting.status = models.MeetingStatus.COMPLETED.value
        meeting.ai_provider_used = provider_used
        meeting.total_processing_time_seconds = time.perf_counter() - pipeline_start
        _update_job(db, job, status=models.ProcessingStatus.COMPLETED.value, step="Completed.", progress=100)
        db.commit()


def _report_progress(job_id: str, step: str, pct: int) -> None:
    with db_session() as db:
        job = db.get(models.ProcessingJob, job_id)
        if job:
            job.current_step = step
            job.progress_percent = pct
            db.commit()


async def run_transcription_only(meeting_id: str) -> None:
    """Used by POST /api/meetings/{id}/transcribe when a caller wants transcription
    without immediately running full analysis."""
    from transcription_service import get_transcription_service, TranscriptionError

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        if not meeting or not meeting.audio_filename:
            return
        job = create_job(db, meeting_id)
        job_id = job.id
        audio_path = settings.UPLOAD_DIR / meeting.audio_filename
        meeting.status = models.MeetingStatus.TRANSCRIBING.value
        _update_job(db, job, status=models.ProcessingStatus.TRANSCRIBING.value, step="Transcribing audio...", progress=30)
        db.commit()

    service = get_transcription_service()
    try:
        result = await service.transcribe(audio_path)
    except TranscriptionError as exc:
        with db_session() as db:
            meeting = get_meeting(db, meeting_id)
            job = db.get(models.ProcessingJob, job_id)
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=0, error=exc.message)
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = exc.message
            db.commit()
        return

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        job = db.get(models.ProcessingJob, job_id)
        existing = db.query(models.Transcript).filter(models.Transcript.meeting_id == meeting_id).first()
        if existing:
            db.delete(existing)
            db.flush()
        db.query(models.TranscriptSegment).filter(models.TranscriptSegment.meeting_id == meeting_id).delete()

        transcript = models.Transcript(
            meeting_id=meeting.id,
            original_text=result.text,
            language=result.language,
            duration_seconds=result.duration_seconds,
            word_count=result.word_count,
            processing_time_seconds=result.processing_time_seconds,
            provider=result.provider,
            has_speaker_labels=result.has_speaker_labels,
        )
        db.add(transcript)
        for idx, seg in enumerate(result.segments):
            db.add(
                models.TranscriptSegment(
                    meeting_id=meeting.id,
                    order_index=idx,
                    start_time=seg.start,
                    end_time=seg.end,
                    text=seg.text,
                    speaker=seg.speaker,
                )
            )
        meeting.transcription_provider = result.provider
        meeting.audio_duration_seconds = result.duration_seconds
        meeting.status = models.MeetingStatus.UPLOADED.value  # transcribed but not yet analysed
        _update_job(db, job, status=models.ProcessingStatus.COMPLETED.value, step="Transcription completed.", progress=100)
        db.commit()


async def run_analysis_only(meeting_id: str) -> None:
    """Used by POST /api/meetings/{id}/analyze when a transcript already exists."""
    from analysis_service import run_full_analysis

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        transcript = db.query(models.Transcript).filter(models.Transcript.meeting_id == meeting_id).first()
        if not meeting or not transcript:
            return
        job = create_job(db, meeting_id)
        job_id = job.id
        meeting.status = models.MeetingStatus.ANALYSING.value
        _update_job(db, job, status=models.ProcessingStatus.ANALYSING.value, step="Analysing transcript...", progress=20)
        transcript_text = transcript.current_text
        provider_mode = meeting.ai_provider_mode
        db.commit()

    try:
        provider_used = await run_full_analysis(
            meeting_id=meeting_id,
            transcript_text=transcript_text,
            provider_mode=provider_mode,
            on_progress=lambda step, pct: _report_progress(job_id, step, pct),
        )
    except Exception as exc:  # noqa: BLE001
        with db_session() as db:
            meeting = get_meeting(db, meeting_id)
            job = db.get(models.ProcessingJob, job_id)
            safe_msg = str(exc)[:400] if str(exc) else "Meeting analysis failed."
            _update_job(db, job, status=models.ProcessingStatus.FAILED.value, step="Failed", progress=20, error=safe_msg)
            meeting.status = models.MeetingStatus.FAILED.value
            meeting.error_message = safe_msg
            db.commit()
        return

    with db_session() as db:
        meeting = get_meeting(db, meeting_id)
        job = db.get(models.ProcessingJob, job_id)
        meeting.status = models.MeetingStatus.COMPLETED.value
        meeting.ai_provider_used = provider_used
        _update_job(db, job, status=models.ProcessingStatus.COMPLETED.value, step="Completed.", progress=100)
        db.commit()
