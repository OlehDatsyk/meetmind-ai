# MeetMind AI - Full Setup & Usage Instructions

This guide assumes you're relatively new to running a Python web app and deploying it online. Follow the sections in order the first time.

## 1. What MeetMind AI Is

MeetMind AI is a web app you run on your own computer (or deploy to Render) that turns a meeting recording into a searchable transcript, an AI-generated summary, a list of decisions and action items, and more. You interact with it entirely through your web browser at `http://localhost:8000` once it's running.

## 2. Requirements

- A computer running Windows, macOS, or Linux.
- [Python 3.11 or newer](https://www.python.org/downloads/) (3.10 will likely work, but 3.11+ is recommended).
- A modern browser (Chrome, Edge, Firefox, Safari) for microphone recording support.
- Optional but recommended: an OpenAI API key (needed for transcription and can also power AI analysis), and optionally Anthropic and/or Google Gemini keys for multi-provider analysis.
- [Visual Studio Code](https://code.visualstudio.com/) (optional, but this guide assumes you're using it).

## 3. Installing Python

1. Go to https://www.python.org/downloads/ and download the latest 3.11+ installer for your OS.
2. **Windows:** during install, check **"Add python.exe to PATH"** before clicking Install.
3. **macOS:** the installer handles this automatically; alternatively use `brew install python3` if you have Homebrew.
4. Verify it worked by opening a terminal (Command Prompt/PowerShell on Windows, Terminal on macOS) and running:
   ```
   python --version      # Windows
   python3 --version     # macOS/Linux
   ```
   You should see something like `Python 3.11.x`.

## 4. Opening the Project in Visual Studio Code

1. Unzip the MeetMind AI project folder somewhere convenient (e.g. `Documents\MeetMindAI` or `~/Documents/MeetMindAI`).
2. Open VS Code -> File -> Open Folder... -> select the `meetmind-ai` folder.
3. VS Code may prompt to install the Python extension - accept it if so; it isn't required to run the app, but it makes editing easier.

## 5. Creating Your `.env` File

The app reads configuration (API keys, model choices, etc.) from a file named `.env` in the project root. It is **not** included by default (it would contain your secrets), but `.env.example` is.

1. Copy `.env.example` and rename the copy to `.env` (exact name, with the leading dot).
   - Windows (Command Prompt, from the project folder): `copy .env.example .env`
   - macOS/Linux: `cp .env.example .env`
   - Or just do it in VS Code's file explorer (right-click -> Copy, Paste, Rename).
2. Open `.env` in VS Code. You'll fill in the values in the next few steps.

**Never commit your real `.env` file to GitHub** - `.gitignore` already excludes it, so a normal `git add .` won't pick it up.

## 6. Getting/Configuring OpenAI

1. Go to https://platform.openai.com/api-keys and sign in (or create an account).
2. Create a new secret key, copy it immediately (you won't be able to see it again).
3. In `.env`, set:
   ```
   OPENAI_API_KEY=sk-...your key...
   ```
4. This key powers **both** transcription (Whisper API) and, optionally, AI analysis. If you only configure one provider, make it this one - transcription requires it.

## 7. Getting/Configuring Claude (Anthropic)

1. Go to https://console.anthropic.com/ and sign in/create an account.
2. Create an API key under API Keys.
3. In `.env`, set:
   ```
   ANTHROPIC_API_KEY=sk-ant-...your key...
   ```
4. This is optional - it adds Claude as a second AI analysis option and as a fallback if OpenAI analysis fails.

## 8. Getting/Configuring Gemini (Google)

1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Create an API key.
3. In `.env`, set:
   ```
   GEMINI_API_KEY=...your key...
   ```
4. Also optional - adds Gemini as a third AI analysis option/fallback.

You can run MeetMind AI with **just one** of these three keys configured (OpenAI is the most useful single choice since it also covers transcription), or all three for full automatic fallback.

## 9. Understanding Transcription Configuration

Transcription (turning audio into text) is handled separately from AI analysis (turning text into summaries/action items/etc.). MeetMind AI uses the **OpenAI Whisper API** for transcription, so `OPENAI_API_KEY` is required for the Transcribe step even if you plan to use Claude or Gemini for the analysis step. There's nothing else to configure here - `TRANSCRIPTION_MODEL=whisper-1` in `.env.example` is already the right default.

## 10. Installing Dependencies

You generally don't need to do this manually - the startup scripts (steps 12/13) do it for you. But if you want to do it by hand:
```bash
python3 -m venv .venv
source .venv/bin/activate # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 11. Running Manually

Once dependencies are installed and `.env` is configured:
```bash
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```
Then open http://localhost:8000 in your browser.

## 12. Using `Start App.bat` (Windows)

Double-click `Start App.bat` in the project folder. It will:
1. Verify `app.py`/`requirements.txt` exist and Python is installed.
2. Create (or recreate, if broken) a `.venv` virtual environment.
3. Install/update dependencies.
4. Create `.env` from `.env.example` if you haven't already.
5. Start the server in its own window (keep that window open - closing it stops the app).
6. Wait for the server to respond, then open it in Chrome (or your default browser).

If anything fails, the window will pause with an explanation instead of closing immediately, so you can read the error.

## 13. Using `Start App (Mac).command` (macOS)

First, make it executable (one-time step):
```bash
chmod +x "Start App (Mac).command"
```
Then double-click it in Finder, or run `./Start\ App\ \(Mac\).command` from Terminal. It performs the same steps as the Windows script, then opens your browser to http://localhost:8000. Server logs stream in that same Terminal window.

## 14. Granting Microphone Permission

When you click **Start Recording** on the Record page, your browser will ask for microphone permission - click **Allow**. Browser recording requires a "secure context" (either `https://` or `http://localhost`), which `http://localhost:8000` satisfies automatically. If you deploy to Render, recording will work there too since Render serves over HTTPS. If permission is denied, MeetMind AI shows a clear message and you can still use **Upload** instead.

## 15. Recording a Meeting

1. Go to the **Record** tab.
2. Fill in Meeting Name, Date, Type, Participants, and Notes (optional but helpful).
3. Read the consent notice, then click **● Start Recording**.
4. Use **Ⅱ Pause** / **▶ Resume** as needed; the timer and a live waveform show recording status.
5. Click **■ Stop** when done. You can play back the recording, **Delete** and re-record, or click **Process Meeting** to upload it and kick off transcription + analysis.

## 16. Uploading Meeting Audio

1. Go to the **Upload** tab.
2. Fill in the same meeting details.
3. Choose an audio file (MP3/WAV/M4A/WEBM/OGG/MP4).
4. Click **Upload & Process**.

## 17. Transcribing

Uploading/recording automatically starts full processing (transcribe + analyze) via **Process Meeting**/**Upload & Process**. You can also do it step-by-step from a meeting's **Overview** tab: **Transcribe Only**, then later **Re-run Analysis**. Progress is shown live (Uploading -> Transcribing -> Analysing -> Completed) and updates automatically without needing to refresh the page.

## 18. Generating Summaries

Once analysis completes, open the meeting and go to the **Summary** tab for the executive/short/detailed summaries, key points, meeting outcome, and AI-estimated tone.

## 19. Viewing Action Items

Per-meeting: the **Action Items** tab on a meeting. Across all meetings: the **Action Items** page in the left sidebar, where you can filter by status and update status inline.

## 20. Viewing Decisions

Per-meeting: the **Decisions** tab. Across all meetings: the **Decisions** page in the sidebar, filterable by Confirmed/Proposed/Unclear.

## 21. Asking Questions

- **Per meeting:** open a meeting -> **Ask AI** tab -> type a question like *"What deadline did we agree on?"*. Answers are grounded in that meeting's transcript, with evidence quotes shown when available.
- **Across meetings:** sidebar -> **Ask AI** page -> ask something like *"What tasks were assigned to Oleh?"*. This uses a lightweight keyword search across your stored meetings before asking the AI - it's explicitly labeled as such, since it can occasionally miss relevant context.

## 22. Exporting Transcripts

From a meeting's **Overview** or **Transcript** tab: **Export Transcript (.txt)** gives you a plain-text transcript with timestamps (and speaker labels, if available).

## 23. Exporting Reports

From a meeting's **Report** tab (or Overview): export as **Markdown** (meeting notes), **JSON** (full structured analysis), or download the **Action Items CSV**. Meeting minutes can be copied directly from the Report tab.

## 24. AI Provider Selection

When creating a meeting (Record or Upload form), choose **AI Provider**: Automatic (recommended), or pin a specific provider (OpenAI/Claude/Gemini). Automatic tries them in order and falls back automatically if one fails.

## 25. Testing Provider Fallback

Go to the sidebar's **AI Providers** page. Each configured provider shows a **Test Connection** button that sends a tiny real request and reports success/failure and latency. To manually test fallback: temporarily set an invalid key for your primary provider in `.env`, restart the server, and process a meeting with "Automatic" selected - it should fall back to the next configured provider and the meeting's AI Provider Used field will reflect that.

## 26. Troubleshooting

| Problem | Likely Fix |
|---|---|
| `Start App.bat`/`.command` closes immediately with an error | Re-run it - it now pauses on error; read the message. Usually a missing Python install. |
| "Transcription is unavailable" | Set `OPENAI_API_KEY` in `.env` and restart the server. |
| "No AI provider is configured" | Set at least one of `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`. |
| Microphone recording doesn't work | Make sure you're on `http://localhost:8000` (not a raw IP) or HTTPS, and that you clicked Allow on the browser's permission prompt. Otherwise, use Upload. |
| Upload rejected | Check the file extension is one of MP3/WAV/M4A/WEBM/OGG/MP4 and under `MAX_AUDIO_UPLOAD_MB` (default 25MB). |
| Port 8000 already in use | Stop whatever else is using it, or run `uvicorn app:app --port 8001` manually and visit that port instead. |
| Dependencies fail to install | Confirm Python 3.11+, then delete the `.venv` folder and re-run the startup script to rebuild it. |

## 27. GitHub Upload

From the project folder:
```bash
git init # if not already a repo
git add .
git commit -m "Initial commit: MeetMind AI"
git branch -M main
git remote add origin https://github.com/<your-username>/meetmind-ai.git
git push -u origin main
```
Because of `.gitignore`, your `.env`, `data/` folder (audio + database), and virtual environment are automatically excluded - only source code and docs get pushed.

## 28. Render Deployment

1. Push the project to GitHub (step 27).
2. Go to https://render.com, sign in, click **New +** -> **Web Service**.
3. Connect your GitHub repo and select it.
4. Render should auto-detect `render.yaml`; if not, set manually:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
   - **Runtime:** Python 3
5. Click **Create Web Service**.

## 29. Render Environment Variables

In the Render dashboard, go to your service -> **Environment**, and add:
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (whichever you have)
- Optionally override `OPENAI_MODEL` / `ANTHROPIC_MODEL` / `GEMINI_MODEL`
- `APP_ENV=production`

These are intentionally **not** in `render.yaml` (so they're never committed to Git) - you enter them directly in Render's dashboard, which stores them securely.

## 30. Audio-Storage Limitations on Render

Render's local disk on most plans is **not guaranteed to persist** across deploys, restarts, or scaling. That means:
- The SQLite database and any uploaded audio may reset when the service restarts or redeploys.
- This is fine for a live portfolio demo but is not a durable production setup.
- For durability, either attach a Render persistent disk, or migrate `DATABASE_URL` to a managed PostgreSQL instance (no code changes needed) and add external object storage for audio (not included in this build - see "Future Improvements" in `README.md`).

## 31. How to Stop the Application

- **Local (Windows):** close the "MeetMind AI - Server" window, or press Ctrl+C inside it.
- **Local (macOS):** press Ctrl+C in the Terminal window running the script (it will keep the server running in the background - to fully stop it, run the `kill <PID>` command it printed, or `pkill -f "uvicorn app:app"`).
- **Manual run:** press Ctrl+C in the terminal running `uvicorn`.
- **Render:** suspend or delete the service from the Render dashboard.
