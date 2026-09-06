"""
MeetMind AI - export_service.py

Deterministic formatting and export logic. Everything in this module is
built directly from data already stored in the database - no new AI calls,
so results are 100% reproducible and grounded (meeting minutes and the
meeting report are pure serialisation of extracted structured data).

Supports:
    - TXT transcript export
    - Markdown meeting notes / minutes export
    - JSON structured analysis export
    - CSV action items export
    - Formal meeting minutes (for on-screen display)
    - Structured meeting report (for on-screen display + JSON export)
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime

import models
from transcription_service import render_transcript_with_timestamps


@dataclass
class _SegmentView:
    """Lightweight adapter so ORM TranscriptSegment rows (start_time/end_time)
    can be rendered by render_transcript_with_timestamps (start/end) without
    coupling that function to SQLAlchemy models."""
    start: float
    end: float
    text: str
    speaker: str | None


def _fmt_date(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if dt else "Not set"


def json_list(raw: str | None) -> list:
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


# Backwards-compatible alias
_json_list = json_list


# ---------------------------------------------------------------------------
# TXT transcript export
# ---------------------------------------------------------------------------

def export_transcript_txt(meeting: models.Meeting) -> str:
    lines = [f"MEETMIND AI - TRANSCRIPT", f"Meeting: {meeting.title}", f"Date: {_fmt_date(meeting.meeting_date)}", ""]
    if not meeting.transcript:
        lines.append("No transcript is available for this meeting yet.")
        return "\n".join(lines)

    if meeting.segments:
        lines.append(render_transcript_with_timestamps(
            [_SegmentView(start=s.start_time, end=s.end_time, text=s.text, speaker=s.speaker) for s in meeting.segments]
        ))
    else:
        lines.append(meeting.transcript.current_text)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Meeting minutes (formal format) - pure template, grounded in stored data
# ---------------------------------------------------------------------------

def build_meeting_minutes(meeting: models.Meeting) -> str:
    report = meeting.report
    participants = ", ".join(p.name for p in meeting.participants) or "Not recorded"

    lines = [
        f"MEETING MINUTES",
        f"================",
        "",
        f"Meeting Title: {meeting.title}",
        f"Date: {_fmt_date(meeting.meeting_date)}",
        f"Meeting Type: {meeting.meeting_type}",
        f"Participants: {participants}",
        "",
        "Agenda / Notes:",
        meeting.notes.strip() if meeting.notes else "Not recorded.",
        "",
        "Discussion Summary:",
        (report.detailed_summary or report.short_summary) if report else "No analysis available yet.",
        "",
        "Decisions:",
    ]
    if meeting.decisions:
        for d in meeting.decisions:
            lines.append(f"  - [{d.status}] {d.decision_text}")
    else:
        lines.append("  None recorded.")

    lines += ["", "Action Items:"]
    if meeting.action_items:
        for a in meeting.action_items:
            owner = a.owner or "Unassigned"
            deadline = a.deadline_text or "No deadline stated"
            lines.append(f"  - {a.task} | Owner: {owner} | Deadline: {deadline} | Priority: {a.priority}")
    else:
        lines.append("  None recorded.")

    lines += ["", "Open Questions:"]
    if meeting.questions:
        for q in meeting.questions:
            lines.append(f"  - ({q.category}) {q.question_text}")
    else:
        lines.append("  None recorded.")

    lines += ["", "Next Meeting: Not scheduled.", "", "Prepared by MeetMind AI"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Structured meeting report
# ---------------------------------------------------------------------------

def build_meeting_report(meeting: models.Meeting) -> dict:
    report = meeting.report
    return {
        "meeting_information": {
            "id": meeting.id,
            "title": meeting.title,
            "date": meeting.meeting_date.isoformat() if meeting.meeting_date else None,
            "type": meeting.meeting_type,
            "status": meeting.status,
            "duration_seconds": meeting.audio_duration_seconds,
        },
        "executive_summary": report.executive_summary if report else None,
        "participants": [p.name for p in meeting.participants],
        "topics": [t.name for t in meeting.topics],
        "decisions": [
            {"decision": d.decision_text, "context": d.context, "status": d.status} for d in meeting.decisions
        ],
        "tasks": [
            {
                "task": a.task,
                "owner": a.owner,
                "deadline": a.deadline_text,
                "deadline_normalized": a.deadline_date,
                "priority": a.priority,
                "status": a.status,
                "evidence": a.evidence,
            }
            for a in meeting.action_items
        ],
        "deadlines": [
            {"task": a.task, "deadline": a.deadline_text, "deadline_normalized": a.deadline_date}
            for a in meeting.action_items
            if a.deadline_text
        ],
        "questions": [{"text": q.question_text, "category": q.category} for q in meeting.questions],
        "blockers": _json_list(report.blockers_json) if report else [],
        "next_steps": _json_list(report.next_steps_json) if report else [],
        "meeting_outcome": report.meeting_outcome if report else None,
        "tone": {"label": report.tone_label, "note": report.tone_note} if report else None,
        "ai_provider_used": meeting.ai_provider_used,
        "transcription_provider": meeting.transcription_provider,
        "processing_time_seconds": meeting.total_processing_time_seconds,
        "generated_by": "MeetMind AI",
    }


def export_report_markdown(meeting: models.Meeting) -> str:
    report = build_meeting_report(meeting)
    mi = report["meeting_information"]
    lines = [
        f"# Meeting Report: {mi['title']}",
        "",
        f"- **Date:** {mi['date'] or 'Not set'}",
        f"- **Type:** {mi['type']}",
        f"- **Status:** {mi['status']}",
        f"- **Participants:** {', '.join(report['participants']) or 'Not recorded'}",
        "",
        "## Executive Summary",
        report["executive_summary"] or "_No analysis available yet._",
        "",
        "## Topics",
    ]
    lines += [f"- {t}" for t in report["topics"]] or ["_None detected._"]
    lines += ["", "## Decisions"]
    lines += [f"- **[{d['status']}]** {d['decision']}" for d in report["decisions"]] or ["_None recorded._"]
    lines += ["", "## Action Items"]
    lines += [
        f"- {t['task']} - Owner: {t['owner'] or 'Unassigned'}, Deadline: {t['deadline'] or 'None stated'}, "
        f"Priority: {t['priority']}, Status: {t['status']}"
        for t in report["tasks"]
    ] or ["_None recorded._"]
    lines += ["", "## Open Questions & Blockers"]
    lines += [f"- ({q['category']}) {q['text']}" for q in report["questions"]]
    lines += [f"- **Blocker:** {b}" for b in report["blockers"]]
    if not report["questions"] and not report["blockers"]:
        lines.append("_None recorded._")
    lines += ["", "## Next Steps"]
    lines += [f"- {n}" for n in report["next_steps"]] or ["_None recorded._"]
    processing_time = report["processing_time_seconds"]
    processing_time_str = f"{processing_time:.1f}s" if processing_time else "N/A"
    lines += [
        "",
        "---",
        f"AI Provider Used: {report['ai_provider_used'] or 'N/A'}  ",
        f"Transcription Provider: {report['transcription_provider'] or 'N/A'}  ",
        f"Processing Time: {processing_time_str}",
        "",
        "_Generated by MeetMind AI_",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CSV action items export
# ---------------------------------------------------------------------------

def export_action_items_csv(action_items: list[models.ActionItem]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Meeting", "Task", "Owner", "Deadline", "Priority", "Status", "Evidence", "Created At"])
    for a in action_items:
        writer.writerow(
            [
                a.meeting.title if a.meeting else "",
                a.task,
                a.owner or "",
                a.deadline_text or "",
                a.priority,
                a.status,
                a.evidence or "",
                a.created_at.isoformat() if a.created_at else "",
            ]
        )
    return buf.getvalue()
