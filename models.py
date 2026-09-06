"""
MeetMind AI - models.py

SQLAlchemy ORM models. Tables:
  meetings, meeting_participants, transcripts, transcript_segments,
  action_items, decisions, meeting_topics, meeting_questions,
  meeting_reports, ai_logs, processing_jobs
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class MeetingStatus(str, enum.Enum):
    CREATED = "created"
    UPLOADED = "uploaded"
    QUEUED = "queued"
    TRANSCRIBING = "transcribing"
    ANALYSING = "analysing"
    COMPLETED = "completed"
    FAILED = "failed"


class MeetingType(str, enum.Enum):
    GENERAL = "General"
    TEAM = "Team Meeting"
    PROJECT = "Project Meeting"
    CLIENT = "Client Meeting"
    INTERVIEW = "Interview"
    PLANNING = "Planning"
    TECHNICAL = "Technical"
    SALES = "Sales"
    ONE_TO_ONE = "One-to-One"
    OTHER = "Other"


class AIProviderName(str, enum.Enum):
    AUTOMATIC = "automatic"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"


class ActionItemStatus(str, enum.Enum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


class ActionItemPriority(str, enum.Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class DecisionStatus(str, enum.Enum):
    CONFIRMED = "Confirmed"
    PROPOSED = "Proposed"
    UNCLEAR = "Unclear"


class QuestionCategory(str, enum.Enum):
    OPEN_QUESTION = "open_question"
    UNRESOLVED = "unresolved"
    BLOCKER = "blocker"


class ProcessingStatus(str, enum.Enum):
    UPLOADED = "Uploaded"
    QUEUED = "Queued"
    TRANSCRIBING = "Transcribing"
    ANALYSING = "Analysing"
    COMPLETED = "Completed"
    FAILED = "Failed"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    meeting_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    meeting_type: Mapped[str] = mapped_column(String(50), default=MeetingType.GENERAL.value)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(20), default=MeetingStatus.CREATED.value)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audio
    audio_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)  # internal, randomized
    audio_original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)  # display only, sanitized
    audio_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # AI / transcription provenance
    ai_provider_mode: Mapped[str] = mapped_column(String(20), default=AIProviderName.AUTOMATIC.value)
    ai_provider_used: Mapped[str | None] = mapped_column(String(20), nullable=True)
    transcription_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)

    total_processing_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    participants: Mapped[list["Participant"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    transcript: Mapped["Transcript | None"] = relationship(
        back_populates="meeting", cascade="all, delete-orphan", uselist=False
    )
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan", order_by="TranscriptSegment.order_index"
    )
    action_items: Mapped[list["ActionItem"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    decisions: Mapped[list["Decision"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    topics: Mapped[list["Topic"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    questions: Mapped[list["MeetingQuestion"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )
    report: Mapped["MeetingReport | None"] = relationship(
        back_populates="meeting", cascade="all, delete-orphan", uselist=False
    )
    jobs: Mapped[list["ProcessingJob"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )


class Participant(Base):
    __tablename__ = "meeting_participants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)

    meeting: Mapped["Meeting"] = relationship(back_populates="participants")


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False, unique=True)

    original_text: Mapped[str] = mapped_column(Text, nullable=False)  # immutable, as produced by STT
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # user-corrected version, if edited

    language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    has_speaker_labels: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    meeting: Mapped["Meeting"] = relationship(back_populates="transcript")

    @property
    def current_text(self) -> str:
        return self.edited_text if self.edited_text else self.original_text


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)

    order_index: Mapped[int] = mapped_column(Integer, default=0)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)  # seconds, real value from STT provider
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    speaker: Mapped[str | None] = mapped_column(String(50), nullable=True)  # null unless diarization available

    meeting: Mapped["Meeting"] = relationship(back_populates="segments")


class ActionItem(Base):
    __tablename__ = "action_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)

    task: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    deadline_text: Mapped[str | None] = mapped_column(String(255), nullable=True)  # original wording
    deadline_date: Mapped[str | None] = mapped_column(String(20), nullable=True)  # normalized ISO date, if derivable
    priority: Mapped[str] = mapped_column(String(20), default=ActionItemPriority.MEDIUM.value)
    status: Mapped[str] = mapped_column(String(20), default=ActionItemStatus.OPEN.value)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    meeting: Mapped["Meeting"] = relationship(back_populates="action_items")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)

    decision_text: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=DecisionStatus.UNCLEAR.value)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    meeting: Mapped["Meeting"] = relationship(back_populates="decisions")


class Topic(Base):
    __tablename__ = "meeting_topics"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)

    meeting: Mapped["Meeting"] = relationship(back_populates="topics")


class MeetingQuestion(Base):
    __tablename__ = "meeting_questions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)

    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(30), default=QuestionCategory.OPEN_QUESTION.value)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    meeting: Mapped["Meeting"] = relationship(back_populates="questions")


class MeetingReport(Base):
    """Stores the structured analysis output (summary, tone, blockers, next steps, etc.)."""

    __tablename__ = "meeting_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False, unique=True)

    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    short_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    detailed_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_points_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list[str]
    meeting_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)

    blockers_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list[str]
    next_steps_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list[str]

    tone_label: Mapped[str | None] = mapped_column(String(30), nullable=True)  # Positive/Neutral/Mixed/Concerned
    tone_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    ai_provider_used: Mapped[str | None] = mapped_column(String(20), nullable=True)
    analysis_processing_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    meeting: Mapped["Meeting"] = relationship(back_populates="report")


class AILog(Base):
    """Every AI provider call is logged here for transparency/debugging. Never logs API keys or full transcripts."""

    __tablename__ = "ai_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str | None] = mapped_column(ForeignKey("meetings.id"), nullable=True)

    operation: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "summary", "action_items", "qa"
    provider_requested: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_used: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(20), default=ProcessingStatus.UPLOADED.value)
    current_step: Mapped[str | None] = mapped_column(String(120), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    meeting: Mapped["Meeting"] = relationship(back_populates="jobs")
