#!/bin/bash
# ===========================================================
# MeetMind AI - Starting Up
# AI-Powered Meeting Intelligence Assistant
# Was made by Oleh Datsyk
# ===========================================================

set -u
cd "$(dirname "$0")"

echo "==========================================="
echo "MeetMind AI - Starting Up"
echo "AI-Powered Meeting Intelligence Assistant"
echo "Was made by Oleh Datsyk"
echo "==========================================="
echo ""
echo "Working directory: $(pwd)"
echo ""

fail() {
    echo ""
    echo "[ERROR] $1"
    echo ""
    read -n 1 -s -r -p "Press any key to close..."
    exit 1
}

# --- Check app.py exists ---
if [ ! -f "app.py" ]; then
    fail "app.py was not found in this folder. Make sure this script sits in the MeetMind AI project root."
fi

# --- Check requirements.txt exists ---
if [ ! -f "requirements.txt" ]; then
    fail "requirements.txt was not found in this folder."
fi

# --- Check python3 ---
if ! command -v python3 >/dev/null 2>&1; then
    fail "python3 was not found. Install Python 3.11+ from https://www.python.org/downloads/ (or 'brew install python3')."
fi

PY_VERSION=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
echo "Detected Python version: $PY_VERSION"
PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 11 ]; }; then
    echo "[WARNING] Python 3.11+ is recommended for best compatibility. You have $PY_VERSION."
fi
echo ""

# --- Create/rebuild venv if necessary ---
VENV_OK=1
if [ ! -x ".venv/bin/python3" ]; then
    VENV_OK=0
fi
if [ "$VENV_OK" = "1" ]; then
    ".venv/bin/python3" -c "import sys" >/dev/null 2>&1 || VENV_OK=0
fi

if [ "$VENV_OK" = "0" ]; then
    echo "Virtual environment missing or broken - creating a fresh one..."
    rm -rf ".venv"
    python3 -m venv ".venv" || fail "Failed to create the virtual environment."
else
    echo "Existing virtual environment looks OK."
fi
echo ""

# --- Activate venv ---
# shellcheck disable=SC1091
source ".venv/bin/activate" || fail "Failed to activate the virtual environment."

# --- Upgrade pip ---
echo "Upgrading pip..."
python3 -m pip install --upgrade pip >/dev/null

# --- Install dependencies ---
echo "Installing dependencies from requirements.txt (this can take a minute the first time)..."
python3 -m pip install -r requirements.txt || fail "Dependency installation failed. See the output above for details."
echo ""

# --- Check .env, create from .env.example if missing ---
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp ".env.example" ".env"
        echo "Created .env from .env.example."
    else
        echo "[WARNING] No .env or .env.example file found. The app will run with no AI providers configured."
    fi
else
    echo "Found existing .env file."
fi
echo ""

echo "-----------------------------------------------------------"
echo "IMPORTANT: Open \".env\" in a text editor and set at least:"
echo "  OPENAI_API_KEY=...        (required for transcription, and for OpenAI analysis)"
echo "  ANTHROPIC_API_KEY=...     (optional - enables Claude analysis + fallback)"
echo "  GEMINI_API_KEY=...        (optional - enables Gemini analysis + fallback)"
echo "MeetMind AI will still start without any keys, but transcription and"
echo "AI analysis features will be unavailable until at least OPENAI_API_KEY is set."
echo "-----------------------------------------------------------"
echo ""

# --- Launch Uvicorn ---
echo "Starting MeetMind AI server..."
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload > /tmp/meetmind_server.log 2>&1 &
SERVER_PID=$!
echo "Server process started (PID $SERVER_PID). Logs: /tmp/meetmind_server.log"
echo ""

# --- Wait for health endpoint (up to ~30 seconds) ---
echo "Waiting for the server to become ready..."
READY=0
for i in $(seq 1 30); do
    if curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/health 2>/dev/null | grep -q "200"; then
        READY=1
        break
    fi
    sleep 1
done

if [ "$READY" != "1" ]; then
    echo "[WARNING] The server did not respond within 30 seconds."
    echo "Check /tmp/meetmind_server.log for errors:"
    tail -n 40 /tmp/meetmind_server.log 2>/dev/null
    read -n 1 -s -r -p "Press any key to close..."
    exit 1
fi

echo "Server is up."
echo ""

# --- Open browser ---
echo "Opening MeetMind AI in your default browser..."
open "http://localhost:8000" 2>/dev/null || true

echo ""
echo "==========================================================="
echo "MeetMind AI is running at http://localhost:8000"
echo "Server logs: tail -f /tmp/meetmind_server.log"
echo "To stop the app, run:  kill $SERVER_PID"
echo "(or close this Terminal window and end the process)"
echo "==========================================================="
echo ""
echo "This window will keep tailing the server log. Press Ctrl+C to stop watching (the server keeps running)."
tail -f /tmp/meetmind_server.log
