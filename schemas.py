"""
MeetMind AI - schemas.py

Pydantic models for:
  1. REST API request/response validation
  2. Structured AI-output validation (the JSON we ask providers to return,
     validated before it ever reaches the database).
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Meetings
# ---------------------------------------------------------------------------

class MeetingCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    meeting_date: Optional[datetime] = None
    meeting_type: str = "General"
    participants: list[str] = Field(default_factory=list)
    notes: Optional[str] = None
    ai_provider_mode: str = "automatic"

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title cannot be empty")
        return v


class MeetingUpdate(BaseModel):
    title: Optional[str] = None
    meeting_date: Optional[datetime] = None
    meeting_type: Optional[str] = None
    notes: Optional[str] = None
    participants: Optional[list[str]] = None
    ai_provider_mode: Optional[str] = None


class ParticipantOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class MeetingOut(BaseModel):
    id: str
    title: str
    meeting_date: Optional[datetime]
    meeting_type: str
    notes: Optional[str]
    status: str
    error_message: Optional[str]
    audio_original_name: Optional[str]
    audio_duration_seconds: Optional[float]
    ai_provider_mode: str
    ai_provider_used: Optional[str]
    transcription_provider: Optional[str]
    total_processing_time_seconds: Optional[float]
    created_at: datetime
    updated_at: datetime
    participants: list[ParticipantOut] = []

    class Config:
        from_attributes = True


class MeetingListOut(BaseModel):
    meetings: list[MeetingOut]
    total: int


# ---------------------------------------------------------------------------
# Transcript
# ---------------------------------------------------------------------------

class TranscriptSegmentOut(BaseModel):
    id: str
    start_time: float
    end_time: float
    text: str
    speaker: Optional[str]

    class Config:
        from_attributes = True


class TranscriptOut(BaseModel):
    id: str
    meeting_id: str
    original_text: str
    edited_text: Optional[str]
    current_text: str
    language: Optional[str]
    duration_seconds: Optional[float]
    word_count: Optional[int]
    processing_time_seconds: Optional[float]
    provider: Optional[str]
    has_speaker_labels: bool
    created_at: datetime
    edited_at: Optional[datetime]
    segments: list[TranscriptSegmentOut] = []


class TranscriptUpdate(BaseModel):
    edited_text: str = Field(..., min_length=1)


class SpeakerRename(BaseModel):
    from_label: str
    to_name: str


# ---------------------------------------------------------------------------
# Action Items / Decisions / Topics / Questions
# ---------------------------------------------------------------------------

class ActionItemOut(BaseModel):
    id: str
    meeting_id: str
    meeting_title: Optional[str] = None
    task: str
    owner: Optional[str]
    deadline_text: Optional[str]
    deadline_date: Optional[str]
    priority: str
    status: str
    evidence: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ActionItemUpdate(BaseModel):
    task: Optional[str] = None
    owner: Optional[str] = None
    deadline_text: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None


class DecisionOut(BaseModel):
    id: str
    meeting_id: str
    meeting_title: Optional[str] = None
    decision_text: str
    context: Optional[str]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class TopicOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class QuestionOut(BaseModel):
    id: str
    question_text: str
    category: str

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Structured AI analysis output (what we ask the LLM to produce, validated)
# ---------------------------------------------------------------------------

class AIActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    deadline: Optional[str] = None
    priority: str = "Medium"
    evidence: Optional[str] = None

    @field_validator("priority")
    @classmethod
    def norm_priority(cls, v: str) -> str:
        v = (v or "Medium").strip().title()
        return v if v in {"Low", "Medium", "High"} else "Medium"


class AIDecision(BaseModel):
    decision: str
    context: Optional[str] = None
    status: str = "Unclear"

    @field_validator("status")
    @classmethod
    def norm_status(cls, v: str) -> str:
        v = (v or "Unclear").strip().title()
        return v if v in {"Confirmed", "Proposed", "Unclear"} else "Unclear"


class AIDeadline(BaseModel):
    description: str
    original_text: str
    normalized_date: Optional[str] = None


class AIQuestion(BaseModel):
    text: str
    category: str = "open_question"

    @field_validator("category")
    @classmethod
    def norm_cat(cls, v: str) -> str:
        v = (v or "open_question").strip().lower().replace(" ", "_")
        return v if v in {"open_question", "unresolved", "blocker"} else "open_question"


class SummaryAnalysis(BaseModel):
    """Stage 1 AI output: summary + topics + tone."""
    executive_summary: str = ""
    short_summary: str = ""
    detailed_summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    meeting_outcome: str = ""
    topics: list[str] = Field(default_factory=list)
    tone_label: str = "Neutral"
    tone_note: str = ""

    @field_validator("tone_label")
    @classmethod
    def norm_tone(cls, v: str) -> str:
        v = (v or "Neutral").strip().title()
        return v if v in {"Positive", "Neutral", "Mixed", "Concerned"} else "Neutral"


class DecisionsAndActionsAnalysis(BaseModel):
    """Stage 2 AI output: decisions + action items + deadlines."""
    decisions: list[AIDecision] = Field(default_factory=list)
    action_items: list[AIActionItem] = Field(default_factory=list)
    deadlines: list[AIDeadline] = Field(default_factory=list)


class QuestionsAndRisksAnalysis(BaseModel):
    """Stage 3 AI output: questions + blockers + next steps."""
    questions: list[AIQuestion] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


class FullMeetingAnalysis(BaseModel):
    """Combined structured analysis, as returned by GET /api/meetings/{id}/analysis."""
    summary: SummaryAnalysis
    decisions_actions: DecisionsAndActionsAnalysis
    questions_risks: QuestionsAndRisksAnalysis
    ai_provider_used: Optional[str] = None


# ---------------------------------------------------------------------------
# Q&A
# ---------------------------------------------------------------------------

class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


class EvidenceItem(BaseModel):
    timestamp: Optional[str] = None
    quote: str


class AnswerOut(BaseModel):
    answer: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    ai_provider_used: Optional[str] = None
    grounded: bool = True


class GlobalAskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    meeting_ids: Optional[list[str]] = None


class GlobalAskOut(BaseModel):
    answer: str
    sources: list[dict] = Field(default_factory=list)
    ai_provider_used: Optional[str] = None
    limitation_note: str = (
        "This answer is based on a lightweight keyword search across your stored meetings, "
        "not a full semantic index, so relevant context can occasionally be missed."
    )


class FollowUpEmailRequest(BaseModel):
    tone: str = "Professional"  # Professional | Friendly | Concise | Detailed

    @field_validator("tone")
    @classmethod
    def norm_tone(cls, v: str) -> str:
        v = (v or "Professional").strip().title()
        return v if v in {"Professional", "Friendly", "Concise", "Detailed"} else "Professional"


class FollowUpEmailOut(BaseModel):
    subject: str
    body: str
    ai_provider_used: Optional[str] = None


# ---------------------------------------------------------------------------
# AI providers
# ---------------------------------------------------------------------------

class ProviderStatus(BaseModel):
    name: str
    configured: bool
    model: Optional[str] = None
    last_test_success: Optional[bool] = None
    last_test_latency_ms: Optional[int] = None
    last_test_message: Optional[str] = None


class ProviderTestOut(BaseModel):
    provider: str
    success: bool
    latency_ms: Optional[int] = None
    message: str


# ---------------------------------------------------------------------------
# Processing / status
# ---------------------------------------------------------------------------

class ProcessingStatusOut(BaseModel):
    meeting_id: str
    status: str
    current_step: Optional[str]
    progress_percent: int
    error_message: Optional[str]
    started_at: datetime
    finished_at: Optional[datetime]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

class AnalyticsOut(BaseModel):
    total_meetings: int
    total_meeting_hours: float
    total_action_items: int
    open_action_items: int
    total_decisions: int
    upcoming_deadlines: int
    meetings_over_time: list[dict]
    meetings_by_type: list[dict]
    ai_provider_usage: list[dict]
    action_items_by_status: list[dict]


# ---------------------------------------------------------------------------
# Generic
# ---------------------------------------------------------------------------

class MessageOut(BaseModel):
    message: str


class ErrorOut(BaseModel):
    error: str
    detail: Optional[str] = None
