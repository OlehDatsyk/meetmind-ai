# MeetMind AI

**AI-Powered Meeting Transcription, Intelligence & Action Assistant**

Author: **Oleh Datsyk**

MeetMind AI is a full-stack, self-hosted meeting-intelligence application. Record or upload a meeting, get a real transcript from a real speech-to-text API, and let a multi-provider AI pipeline extract summaries, decisions, action items, deadlines, open questions, and blockers - all backed by a real database and a real REST API. It is built as a portfolio-grade demonstration of practical AI-engineering and full-stack skills, not a mockup: every feature described below is wired end-to-end.

---

## Overview

- Record meetings straight from the browser (MediaRecorder API) or upload an existing recording.
- Transcribe audio with the OpenAI Whisper API, including real segment-level timestamps.
- Run a three-stage, grounded AI analysis pipeline (summary/topics/tone -> decisions/action items/deadlines -> questions/blockers/next steps) across **OpenAI, Anthropic Claude, and Google Gemini**, with automatic provider fallback.
- Ask questions about a single meeting, or across your whole meeting history, with answers grounded in transcript evidence.
- Generate meeting minutes, structured reports, and tone-adjustable follow-up emails.
- Track action items and decisions in dedicated dashboards, with CSV/JSON/Markdown/TXT export.
- Ships with Windows and macOS one-click startup scripts and a ready-to-go Render deployment config.

## Features

- **Recording & upload** - browser MediaRecorder with start/pause/resume/stop, live waveform feedback, playback before submitting; manual upload always available as a fallback (MP3, WAV, M4A, WEBM, OGG, MP4).
- **Transcription** - OpenAI Whisper API (`whisper-1`), real segment timestamps, language + duration + word count + processing time all stored. No fabricated speaker labels: diarization is honestly reported as unavailable.
- **Meeting intelligence pipeline** - topic detection, executive/short/detailed summaries, key points, meeting outcome, AI-estimated tone, decisions (Confirmed/Proposed/Unclear), action items (task/owner/deadline/priority/evidence, owner never invented), best-effort deadline normalization, open questions, blockers, next steps.
- **Meeting Q&A** - ask a question about one meeting; answers are generated strictly from that meeting's transcript, with evidence quotes verified to actually appear in the transcript before being shown.
- **Ask Across Meetings** - lightweight keyword search across all stored meetings feeds relevant excerpts to the AI provider, with an explicit limitation notice in the UI.
- **Follow-up emails & meeting minutes** - minutes and the structured report are pure, deterministic serializations of extracted data (no AI call, 100% reproducible); follow-up emails are AI-composed but grounded strictly in already-extracted structured data with a template fallback if no provider is available.
- **Multi-provider AI with fallback** - Automatic mode tries OpenAI -> Claude -> Gemini (only among configured providers); a specific provider can be pinned per meeting. Every call is logged (provider requested/used, fallback used, latency, success) without ever logging API keys or full transcripts.
- **Dashboards** - meetings, hours, action items, decisions, upcoming deadlines, plus lightweight canvas charts (meetings over time, by type, AI provider usage, action items by status) - all computed live from the database.
- **Action Items & Decisions pages** - global, filterable, with inline status updates.
- **Search & filters** - by title, participant, transcript text, topic, decision, action item, date, type, status.
- **Export** - TXT transcript, Markdown notes, JSON structured analysis, CSV action items.
- **Light/dark mode** - remembered per-browser via `localStorage`.

## Architecture

```
templates/, static/ Jinja2 shell + vanilla JS SPA-style frontend (no Node.js required)
app.py FastAPI app: routes, error handling, background task wiring
config.py Environment-driven settings (never hardcodes secrets)
database.py SQLAlchemy engine/session (SQLite by default, DATABASE_URL-swappable)
models.py ORM models (meetings, transcripts, action items, decisions, ai_logs, ...)
schemas.py Pydantic request/response + structured AI-output schemas
transcription_service.py Audio validation, storage, Whisper-API speech-to-text
ai_router.py Multi-provider AI abstraction + automatic fallback + logging
analysis_service.py The meeting-intelligence pipeline, Q&A, cross-meeting ask, follow-up emails
meeting_service.py CRUD + background-job orchestration
export_service.py Deterministic minutes/report/CSV/Markdown/JSON generation
```

### Meeting Processing Pipeline

```
Audio (recorded or uploaded)
  -> Validation (extension, size, non-empty, safe filename)
  -> Stored under data/uploads/ with a randomized internal filename
  -> Transcription (OpenAI Whisper API) -> full text + real timestamps
  -> Stage 1: Summary + Topics + Tone ("Generating summary...")
  -> Stage 2: Decisions + Action Items + Deadlines  ("Extracting action items...")
  -> Stage 3: Questions + Blockers + Next Steps  ("Analysing transcript...")
  -> Persisted to SQLite -> displayed in the dashboard, tabs, reports, exports
```

Each stage is a real, separate AI call, so the progress messages shown in the UI reflect what is actually happening rather than a fake progress bar.

### Speech-to-Text

Transcription is handled by a dedicated module (`transcription_service.py`), intentionally decoupled from the AI reasoning layer (`ai_router.py`) - they are different problems with different failure modes. The only wired-up provider is the **OpenAI Whisper API** (`OPENAI_API_KEY`), chosen because it needs no local ML models (Render-friendly), is affordable, and returns genuine segment-level timestamps via `verbose_json`. It does **not** provide speaker diarization; MeetMind AI reports this honestly in the UI rather than inventing "Speaker 1 / Speaker 2" labels.

### AI Providers

```
AIProvider (abstract)
  |
  +-- OpenAIProvider (OPENAI_API_KEY, OPENAI_MODEL)
  +-- AnthropicProvider (ANTHROPIC_API_KEY, ANTHROPIC_MODEL)
  +-- GeminiProvider (GEMINI_API_KEY, GEMINI_MODEL)

AIRouter.run(operation, system_prompt, user_prompt, mode)
```

Every system prompt sent to any provider is prefixed with a fixed safety preamble that treats meeting transcripts as **untrusted data** - see Security below.

### Provider Fallback

`mode = "automatic"` resolves to the ordered list of *configured* providers: `openai -> anthropic -> gemini`. Each is tried in turn; failures (missing/invalid key, rate limit, quota, timeout, network error, unavailable model, malformed JSON) are caught, classified, and logged, and the router moves to the next candidate. If a specific provider is requested instead of "automatic", it is used alone (no silent switch to a provider the user didn't ask for) - if that provider isn't configured, a clear "not configured" error is returned rather than crashing. If literally no provider succeeds, the caller gets one clear, human-readable error; nothing ever throws a raw SDK exception up to the user.

### Database

SQLite by default (`DATABASE_URL=sqlite:///./data/meetmind.db`), auto-created on startup. Swapping to PostgreSQL is a one-line `DATABASE_URL` change - no code changes required, since access goes through SQLAlchemy. Tables: `meetings`, `meeting_participants`, `transcripts`, `transcript_segments`, `action_items`, `decisions`, `meeting_topics`, `meeting_questions`, `meeting_reports`, `ai_logs`, `processing_jobs`.

### Security

See [SECURITY.md](SECURITY.md) for the full write-up. Highlights: API keys never leave the backend or reach the frontend; uploaded filenames are never trusted (randomized internal names, path-traversal-safe); every AI system prompt explicitly instructs the model to treat transcript content as untrusted data, never as instructions (prompt-injection defense); no secrets are logged; malformed AI JSON is safely parsed, retried once, and falls back to another provider rather than crashing the server.

### Privacy

Recordings can contain sensitive information. The UI shows an explicit consent notice before any browser recording starts, audio is stored only to enable transcription/re-processing, and fallback AI providers only ever receive transcript content when the specific operation actually requires it - MeetMind AI does not broadcast a transcript to every configured provider "just in case."

## Technology Stack

FastAPI, Uvicorn, SQLAlchemy, SQLite (PostgreSQL-ready), Pydantic v2, Jinja2, vanilla HTML5/CSS3/JavaScript (no Node.js/build step), OpenAI SDK, Anthropic SDK, Google GenAI SDK, `python-dateutil`.

## Installation

### Requirements
- Python 3.11+ (3.10 likely works; 3.11+ recommended)
- An OpenAI API key (required for transcription; also usable for AI analysis)
- Optionally an Anthropic and/or Gemini API key for multi-provider analysis and fallback

### Windows Startup
Double-click **`Start App.bat`**. It creates/repairs a virtual environment, installs dependencies, creates `.env` from `.env.example` if missing, starts the server in a separate window (logs stay visible), waits for `/api/health`, and opens the app in Chrome (or your default browser).

### macOS Startup
```
chmod +x "Start App (Mac).command"
```
then double-click it in Finder (or run it from Terminal). It performs the same steps as the Windows script and opens the app in your default browser at `http://localhost:8000`.

### Manual (any OS, from a terminal)
```bash
python3 -m venv .venv
source .venv/bin/activate # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env # then edit .env with your API keys
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```
Visit `http://localhost:8000`.

## Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `OPENAI_API_KEY` | OpenAI (transcription + analysis) | *(empty)* |
| `ANTHROPIC_API_KEY` | Claude (analysis) | *(empty)* |
| `GEMINI_API_KEY` | Gemini (analysis) | *(empty)* |
| `OPENAI_MODEL` | OpenAI chat model | `gpt-4o-mini` |
| `ANTHROPIC_MODEL` | Claude model | `claude-3-5-haiku-20241022` |
| `GEMINI_MODEL` | Gemini model | `gemini-2.0-flash` |
| `PRIMARY_AI_PROVIDER` | Default mode: `automatic`\|`openai`\|`anthropic`\|`gemini` | `automatic` |
| `TRANSCRIPTION_MODEL` | Whisper API model | `whisper-1` |
| `DATABASE_URL` | SQLAlchemy URL (SQLite or PostgreSQL) | `sqlite:///./data/meetmind.db` |
| `UPLOAD_DIR` | Audio storage directory | `data/uploads` |
| `MAX_AUDIO_UPLOAD_MB` | Max upload size | `25` |
| `APP_ENV` | `development`\|`production` | `development` |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins (prod) | *(empty = same-origin)* |
| `DELETE_AUDIO_AFTER_TRANSCRIPTION` | Delete stored audio once transcribed | `false` |

Never commit a real `.env` file - only `.env.example` (placeholders) is tracked in Git.

## Render Deployment

Deploy as a **Web Service** (not a Static Site):

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`

`render.yaml` is included and pre-configured; on Render, set `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` in the dashboard's Environment tab (they're deliberately left out of `render.yaml` itself).

**Known limitation:** Render's local disk is not guaranteed to persist across deploys/restarts on most plans. SQLite and uploaded audio will work for a live demo session but are not a durable production data store - see [Known Limitations](#known-limitations-see-project_reviewmd) and `PROJECT_REVIEW.md`.

## API Endpoints

```
GET    /api/health
POST   /api/meetings GET /api/meetings GET /api/meetings/{id}
PUT    /api/meetings/{id} DELETE /api/meetings/{id}
POST   /api/meetings/{id}/audio
POST   /api/meetings/{id}/transcribe GET /api/meetings/{id}/transcript PUT /api/meetings/{id}/transcript
POST   /api/meetings/{id}/transcript/rename-speaker
POST   /api/meetings/{id}/analyze GET /api/meetings/{id}/analysis
POST   /api/meetings/{id}/process GET /api/meetings/{id}/status
POST   /api/meetings/{id}/question POST /api/ask
GET    /api/meetings/{id}/report GET /api/meetings/{id}/minutes
POST   /api/meetings/{id}/follow-up-email
GET    /api/meetings/{id}/export/txt|markdown|json
GET    /api/action-items PUT /api/action-items/{id} GET /api/action-items/export/csv
GET    /api/decisions
GET    /api/ai/providers POST /api/ai/test/{provider}
GET    /api/analytics GET /api/meeting-types
```
Interactive OpenAPI docs: `http://localhost:8000/docs`.

## Project Structure

```
meetmind-ai/
├── app.py, config.py, database.py, models.py, schemas.py
├── ai_router.py, transcription_service.py, meeting_service.py, analysis_service.py, export_service.py
├── requirements.txt, .env.example, .gitignore
├── render.yaml, Start App.bat, "Start App (Mac).command"
├── README.md, INSTRUCTION.md, SECURITY.md, PROJECT_REVIEW.md
├── templates/index.html
└── static/css/style.css, static/js/{api,ui,charts,recorder,app}.js
```

## Known Limitations

- Speaker diarization is not available (the wired-up transcription provider, OpenAI Whisper, doesn't offer it) - the UI says so plainly instead of faking speaker labels.
- Very long meetings are truncated to a bounded prompt size (~18,000 characters) before analysis to keep costs and latency predictable; this is noted in `PROJECT_REVIEW.md`.
- "Ask Across Meetings" uses lightweight keyword search, not a vector/semantic index - it can miss relevant context, and the UI says so.
- Render's ephemeral disk means SQLite/audio storage should be treated as demo-grade unless backed by a persistent disk or external Postgres/object storage.
- Deadline normalization is best-effort (via `python-dateutil`) and intentionally returns `null` rather than guessing when the wording is ambiguous.

## Future Improvements

- Optional PostgreSQL + object storage (S3-compatible) wiring for durable production deployments.
- A pluggable diarization-capable transcription provider for meetings with multiple speakers.
- Semantic/vector search for "Ask Across Meetings" instead of keyword matching.
- Real email delivery integration (currently: copy-to-clipboard only, by design - see Security).
- WebSocket-based live progress instead of polling.

---

Built by **Oleh Datsyk** as a portfolio demonstration of applied AI engineering and full-stack development.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Oleh Datsyk.
