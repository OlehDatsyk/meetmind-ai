"""
MeetMind AI - transcription_service.py

Dedicated speech-to-text layer, intentionally separate from ai_router.py.

Pipeline:
    Audio -> Validation -> Audio Processing -> Speech-to-Text Provider
          -> Transcript -> Transcript Cleaning -> (handed to analysis_service.py)

Transcription provider: OpenAI's Whisper API (audio.transcriptions), used
via the OPENAI_API_KEY. This is intentionally the only transcription
provider wired up right now - it is affordable, works well on Render
(no local multi-gigabyte speech models), and returns REAL segment-level
timestamps via verbose_json. It does NOT provide speaker diarization;
this module never fabricates speaker labels to compensate for that.
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import UploadFile

from config import get_settings

settings = get_settings()

MAGIC_BYTES: dict[bytes, str] = {
    b"ID3": "mp3",
    b"\xff\xfb": "mp3",
    b"\xff\xf3": "mp3",
    b"\xff\xf2": "mp3",
    b"RIFF": "wav",
    b"OggS": "ogg",
    b"\x1a\x45\xdf\xa3": "webm",  # also matches .mkv/.webm (EBML header)
}


class AudioValidationError(Exception):
    pass


class TranscriptionError(Exception):
    def __init__(self, message: str, recoverable: bool = True):
        self.message = message
        self.recoverable = recoverable
        super().__init__(message)


@dataclass
class TranscriptSegmentData:
    start: float
    end: float
    text: str
    speaker: str | None = None


@dataclass
class TranscriptionResult:
    text: str
    language: str | None
    duration_seconds: float | None
    segments: list[TranscriptSegmentData] = field(default_factory=list)
    provider: str = "openai_whisper"
    processing_time_seconds: float = 0.0
    has_speaker_labels: bool = False
    word_count: int = 0


def _safe_internal_filename(original_name: str) -> str:
    """Never trust the user's filename. Keep only a safe extension, generate a random name."""
    ext = Path(original_name or "").suffix.lower()
    if ext not in settings.ALLOWED_AUDIO_EXTENSIONS:
        ext = ".bin"
    return f"{uuid.uuid4().hex}{ext}"


def _sanitize_display_name(original_name: str) -> str:
    """Strip path components and unsafe characters for display purposes only."""
    name = Path(original_name or "audio").name
    name = re.sub(r"[^A-Za-z0-9 ._-]", "_", name)
    return name[:200] or "audio"


async def validate_and_save_upload(file: UploadFile, dest_dir: Path) -> tuple[str, str, int, str | None]:
    """Validate an uploaded audio file and store it under a randomized internal name.

    Returns (internal_filename, sanitized_display_name, size_bytes, detected_mime).
    Raises AudioValidationError with a user-safe message on any problem.
    """
    original_name = file.filename or "audio"
    ext = Path(original_name).suffix.lower()
    if ext not in settings.ALLOWED_AUDIO_EXTENSIONS:
        allowed = ", ".join(sorted(settings.ALLOWED_AUDIO_EXTENSIONS))
        raise AudioValidationError(f"Unsupported audio format '{ext or 'unknown'}'. Allowed formats: {allowed}.")

    content_type = (file.content_type or "").lower()
    if content_type and not any(content_type.startswith(p) for p in settings.ALLOWED_AUDIO_MIME_PREFIXES):
        raise AudioValidationError(f"Unsupported content type '{content_type}' for uploaded audio.")

    dest_dir.mkdir(parents=True, exist_ok=True)
    internal_name = _safe_internal_filename(original_name)
    dest_path = dest_dir / internal_name

    size = 0
    first_chunk = b""
    chunk_size = 1024 * 1024
    try:
        with open(dest_path, "wb") as out:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                if not first_chunk:
                    first_chunk = chunk[:16]
                size += len(chunk)
                if size > settings.MAX_AUDIO_UPLOAD_BYTES:
                    out.close()
                    dest_path.unlink(missing_ok=True)
                    raise AudioValidationError(
                        f"File exceeds the maximum upload size of {settings.MAX_AUDIO_UPLOAD_MB} MB."
                    )
                out.write(chunk)
    except AudioValidationError:
        raise
    except Exception as exc:  # noqa: BLE001
        dest_path.unlink(missing_ok=True)
        raise AudioValidationError(f"Failed to save uploaded audio: {exc}") from exc

    if size == 0:
        dest_path.unlink(missing_ok=True)
        raise AudioValidationError("The uploaded audio file is empty.")

    detected = None
    for magic, kind in MAGIC_BYTES.items():
        if first_chunk.startswith(magic):
            detected = kind
            break
    # We don't hard-fail on an unrecognised magic number (many valid m4a/mp4 containers vary),
    # but we do reject files that are suspiciously tiny (likely corrupt/truncated).
    if size < 200:
        dest_path.unlink(missing_ok=True)
        raise AudioValidationError("The uploaded audio file appears to be corrupt or truncated.")

    return internal_name, _sanitize_display_name(original_name), size, content_type or None


def clean_transcript_text(text: str) -> str:
    """Light, non-destructive cleanup: collapse whitespace, trim. No content is invented or removed."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _format_timestamp(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def render_transcript_with_timestamps(segments: list[TranscriptSegmentData]) -> str:
    lines = []
    for seg in segments:
        ts = f"[{_format_timestamp(seg.start)}]"
        if seg.speaker:
            lines.append(f"{ts} {seg.speaker}:\n{seg.text.strip()}\n")
        else:
            lines.append(f"{ts}\n{seg.text.strip()}\n")
    return "\n".join(lines).strip()


class TranscriptionService:
    """Speech-to-text via the OpenAI Whisper API. No local ML models are downloaded."""

    provider_id = "openai_whisper"
    provider_label = "OpenAI Whisper (whisper-1)"

    def is_available(self) -> bool:
        return bool(settings.OPENAI_API_KEY)

    def _transcribe_sync(self, file_path: Path) -> TranscriptionResult:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        start = time.perf_counter()
        with open(file_path, "rb") as f:
            resp = client.audio.transcriptions.create(
                model=settings.TRANSCRIPTION_MODEL,
                file=f,
                response_format="verbose_json",
                timestamp_granularities=["segment"],
            )
        elapsed = time.perf_counter() - start

        # resp is a Transcription object (openai>=1.x) with .text, .language, .duration, .segments
        raw_segments = getattr(resp, "segments", None) or []
        segments: list[TranscriptSegmentData] = []
        for seg in raw_segments:
            seg_text = getattr(seg, "text", None) if not isinstance(seg, dict) else seg.get("text")
            seg_start = getattr(seg, "start", None) if not isinstance(seg, dict) else seg.get("start")
            seg_end = getattr(seg, "end", None) if not isinstance(seg, dict) else seg.get("end")
            if seg_text is None:
                continue
            segments.append(
                TranscriptSegmentData(
                    start=float(seg_start or 0.0),
                    end=float(seg_end or 0.0),
                    text=clean_transcript_text(seg_text),
                    speaker=None,  # Whisper API does not provide diarization - never fabricate this.
                )
            )

        full_text = clean_transcript_text(getattr(resp, "text", "") or "")
        language = getattr(resp, "language", None)
        duration = getattr(resp, "duration", None)

        return TranscriptionResult(
            text=full_text,
            language=language,
            duration_seconds=float(duration) if duration is not None else None,
            segments=segments,
            provider=self.provider_id,
            processing_time_seconds=elapsed,
            has_speaker_labels=False,
            word_count=len(full_text.split()),
        )

    async def transcribe(self, file_path: Path) -> TranscriptionResult:
        if not self.is_available():
            raise TranscriptionError(
                "Transcription is unavailable because no OpenAI API key is configured. "
                "Add OPENAI_API_KEY to your environment to enable speech-to-text.",
                recoverable=False,
            )
        if not file_path.exists() or file_path.stat().st_size == 0:
            raise TranscriptionError("Audio file is missing or empty and cannot be transcribed.", recoverable=False)

        try:
            return await asyncio.wait_for(asyncio.to_thread(self._transcribe_sync, file_path), timeout=600)
        except asyncio.TimeoutError as exc:
            raise TranscriptionError("Transcription timed out. Try a shorter recording.", recoverable=True) from exc
        except TranscriptionError:
            raise
        except Exception as exc:  # noqa: BLE001
            msg = str(exc).lower()
            if "api key" in msg or "unauthorized" in msg or "401" in msg:
                raise TranscriptionError("OpenAI rejected the API key used for transcription.", recoverable=False) from exc
            if "rate limit" in msg or "429" in msg:
                raise TranscriptionError("OpenAI transcription rate limit exceeded. Please try again shortly.") from exc
            if "quota" in msg:
                raise TranscriptionError("OpenAI transcription quota exhausted.", recoverable=False) from exc
            if "format" in msg or "invalid file" in msg or "400" in msg:
                raise TranscriptionError("The audio file could not be processed. It may be corrupt or in an unsupported format.") from exc
            raise TranscriptionError(f"Transcription failed: {str(exc)[:200]}") from exc


_service: TranscriptionService | None = None


def get_transcription_service() -> TranscriptionService:
    global _service
    if _service is None:
        _service = TranscriptionService()
    return _service
