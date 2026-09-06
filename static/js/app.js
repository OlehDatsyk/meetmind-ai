/* MeetMind AI - app.js
   Client-side router + view rendering. Talks only to our own backend via
   API (api.js). No AI provider keys ever exist in this file. */

const state = {
  route: "dashboard",
  meetingId: null,
  meetingTab: "overview",
  pollHandle: null,
  meetingTypes: ["General", "Team Meeting", "Project Meeting", "Client Meeting", "Interview", "Planning", "Technical", "Sales", "One-to-One", "Other"],
};

const content = () => document.getElementById("app-content");
const setTitle = (t) => (document.getElementById("topbar-title").textContent = t);

// ------------------------------- Router -------------------------------

function parseHash() {
  const hash = (location.hash || "#/dashboard").replace(/^#\//, "");
  const parts = hash.split("/").filter(Boolean);
  return parts;
}

async function router() {
  stopPolling();
  const parts = parseHash();
  const route = parts[0] || "dashboard";
  state.route = route;
  highlightNav(route);
  document.getElementById("sidebar").classList.remove("open");

  const routes = {
    dashboard: () => renderDashboard(),
    record: () => renderRecord(),
    upload: () => renderUpload(),
    meetings: () => (parts[1] ? renderMeetingDetail(parts[1], parts[2] || "overview") : renderMeetingsList()),
    "action-items": () => renderActionItems(),
    decisions: () => renderDecisions(),
    "ask-ai": () => renderAskAI(),
    reports: () => renderReports(),
    "ai-providers": () => renderAIProviders(),
    settings: () => renderSettings(),
  };

  const titles = {
    dashboard: "Dashboard", record: "Record Meeting", upload: "Upload Recording", meetings: "Meetings",
    "action-items": "Action Items", decisions: "Decisions", "ask-ai": "Ask Across Meetings", reports: "Reports",
    "ai-providers": "AI Providers", settings: "Settings",
  };
  setTitle(parts[0] === "meetings" && parts[1] ? "Meeting Details" : (titles[route] || "MeetMind AI"));

  const fn = routes[route] || routes.dashboard;
  content().innerHTML = UI.loading();
  try {
    await fn();
  } catch (err) {
    content().innerHTML = UI.errorState(err.message || "Something went wrong loading this page.");
  }
}

function highlightNav(route) {
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.route === route);
  });
}

function navigate(hash) {
  location.hash = hash;
}

window.addEventListener("hashchange", router);

// ------------------------------- Init -------------------------------

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigate("#/" + btn.dataset.route));
  });
  document.getElementById("menu-toggle").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });
  document.getElementById("theme-toggle").addEventListener("click", toggleTheme);
  API.meetingTypes().then((r) => { if (r.types) state.meetingTypes = r.types; }).catch(() => {});
  router();
});

function toggleTheme() {
  const html = document.documentElement;
  const current = html.getAttribute("data-theme") ||
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const next = current === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  try { localStorage.setItem("meetmind_theme", next); } catch (e) {}
}

// ==========================================================================
// DASHBOARD
// ==========================================================================

async function renderDashboard() {
  const [analytics, meetingsResp] = await Promise.all([API.analytics(), API.listMeetings({ limit: 5 })]);
  const a = analytics;

  content().innerHTML = `
    <div class="section">
      <div class="grid grid-cols-4">
        ${statCard("Total Meetings", a.total_meetings, "")}
        ${statCard("Meeting Hours", a.total_meeting_hours.toFixed(1) + "h", "")}
        ${statCard("Action Items", a.total_action_items, `${a.open_action_items} open`)}
        ${statCard("Decisions", a.total_decisions, "")}
      </div>
    </div>

    <div class="section">
      <div class="grid grid-cols-2">
        <div class="card">
          <div class="card-title">Meetings Over Time</div>
          <canvas class="small-chart" id="chart-over-time"></canvas>
        </div>
        <div class="card">
          <div class="card-title">Meetings by Type</div>
          <canvas class="small-chart" id="chart-by-type"></canvas>
        </div>
        <div class="card">
          <div class="card-title">AI Provider Usage</div>
          <canvas class="small-chart" id="chart-provider-usage"></canvas>
        </div>
        <div class="card">
          <div class="card-title">Action Items by Status</div>
          <canvas class="small-chart" id="chart-action-status"></canvas>
        </div>
      </div>
    </div>

    <div class="section">
      <div class="section-header">
        <h2>Recent Meetings</h2>
        <button class="btn btn-primary" onclick="navigate('#/upload')">+ New Meeting</button>
      </div>
      <div id="recent-meetings">${meetingsResp.meetings.length ? meetingsResp.meetings.map(meetingRowHtml).join("") : UI.emptyState("🗂️", "No meetings yet", "Record or upload your first meeting to get started.")}</div>
    </div>
  `;

  bindMeetingRowClicks();

  Charts.lineChart(document.getElementById("chart-over-time"), a.meetings_over_time, { labelKey: "date", valueKey: "count" });
  Charts.barChart(document.getElementById("chart-by-type"), a.meetings_by_type, { labelKey: "type", valueKey: "count" });
  Charts.barChart(document.getElementById("chart-provider-usage"), a.ai_provider_usage, { labelKey: "provider", valueKey: "count" });
  Charts.barChart(document.getElementById("chart-action-status"), a.action_items_by_status, { labelKey: "status", valueKey: "count" });

  if (!a.meetings_over_time.length) document.getElementById("chart-over-time").insertAdjacentHTML("afterend", "<div class='text-sm text-muted'>No data yet.</div>");
  if (!a.meetings_by_type.length) document.getElementById("chart-by-type").insertAdjacentHTML("afterend", "<div class='text-sm text-muted'>No data yet.</div>");
  if (!a.ai_provider_usage.length) document.getElementById("chart-provider-usage").insertAdjacentHTML("afterend", "<div class='text-sm text-muted'>No AI analysis run yet.</div>");
  if (!a.action_items_by_status.length) document.getElementById("chart-action-status").insertAdjacentHTML("afterend", "<div class='text-sm text-muted'>No action items yet.</div>");
}

function statCard(title, value, sub) {
  return `<div class="card"><div class="card-title">${UI.escapeHtml(title)}</div><div class="card-value">${value}</div>${sub ? `<div class="card-sub">${UI.escapeHtml(sub)}</div>` : ""}</div>`;
}

function meetingRowHtml(m) {
  return `
    <div class="meeting-row" data-id="${m.id}">
      <div class="meeting-row-main">
        <div class="meeting-row-title">${UI.escapeHtml(m.title)}</div>
        <div class="meeting-row-meta">
          <span>📅 ${UI.formatDate(m.meeting_date || m.created_at)}</span>
          <span>🏷️ ${UI.escapeHtml(m.meeting_type)}</span>
          <span>⏱️ ${UI.formatDuration(m.audio_duration_seconds)}</span>
          <span class="badge badge-${UI.statusBadgeClass(m.status)}">${UI.escapeHtml(m.status)}</span>
        </div>
      </div>
      <div class="meeting-row-actions">
        <button class="btn btn-sm" onclick="event.stopPropagation(); navigate('#/meetings/${m.id}')">Open</button>
      </div>
    </div>`;
}

function bindMeetingRowClicks() {
  document.querySelectorAll(".meeting-row").forEach((row) => {
    row.addEventListener("click", () => navigate("#/meetings/" + row.dataset.id));
  });
}

// ==========================================================================
// RECORD
// ==========================================================================

let recorder = null;

async function renderRecord() {
  content().innerHTML = `
    <div class="grid grid-cols-2" style="align-items:start;">
      <div class="card">
        <h3>Meeting Details</h3>
        ${meetingFormFields("rec")}
      </div>
      <div class="card record-panel">
        <div class="consent-note">
          ⚠️ Make sure everyone involved has agreed to the recording and that recording is permitted under
          applicable law and workplace policy.
        </div>
        <div id="record-support-warning"></div>
        <div class="waveform" id="waveform">${Array.from({ length: 24 }).map((_, i) => `<span style="animation-delay:${(i * 0.05).toFixed(2)}s"></span>`).join("")}</div>
        <div class="record-timer" id="record-timer">00:00</div>
        <div id="record-status" class="text-muted text-sm">Ready to record.</div>
        <div class="record-controls">
          <button class="btn btn-primary" id="btn-start-rec">● Start Recording</button>
          <button class="btn" id="btn-pause-rec" disabled>Ⅱ Pause</button>
          <button class="btn" id="btn-resume-rec" disabled>▶ Resume</button>
          <button class="btn btn-danger" id="btn-stop-rec" disabled>■ Stop</button>
        </div>
        <div id="record-playback" class="hidden" style="margin-top:18px;">
          <audio id="record-audio" controls style="width:100%;"></audio>
          <div class="record-controls">
            <button class="btn" id="btn-delete-rec">Delete</button>
            <button class="btn btn-primary" id="btn-process-rec">Process Meeting</button>
          </div>
        </div>
      </div>
    </div>
  `;

  bindChipInput("rec");

  if (!MeetingRecorder.isSupported()) {
    document.getElementById("record-support-warning").innerHTML =
      `<div class="error-state">Microphone recording isn't supported in this browser/context. You can still <a href="#/upload">upload a recording</a> instead.</div>`;
    document.getElementById("btn-start-rec").disabled = true;
  }

  recorder = new MeetingRecorder();
  let waveInterval = null;
  let recordedBlob = null;

  recorder.onTick = (secs) => { document.getElementById("record-timer").textContent = UI.formatClock(secs); };

  const startBtn = document.getElementById("btn-start-rec");
  const pauseBtn = document.getElementById("btn-pause-rec");
  const resumeBtn = document.getElementById("btn-resume-rec");
  const stopBtn = document.getElementById("btn-stop-rec");

  startBtn.addEventListener("click", async () => {
    try {
      await recorder.start();
      document.getElementById("record-status").textContent = "Recording...";
      document.getElementById("record-playback").classList.add("hidden");
      startBtn.disabled = true; pauseBtn.disabled = false; resumeBtn.disabled = true; stopBtn.disabled = false;
      const waveEl = document.getElementById("waveform");
      waveEl.style.opacity = 1;
      waveInterval = setInterval(() => {
        const level = recorder.getAnalyserLevel();
        waveEl.querySelectorAll("span").forEach((s, i) => {
          const h = 8 + Math.min(40, level * 60 * (0.5 + Math.random()));
          s.style.height = h + "px";
        });
      }, 120);
    } catch (err) {
      UI.toast(err.message, "error", 7000);
    }
  });

  pauseBtn.addEventListener("click", () => {
    recorder.pause();
    document.getElementById("record-status").textContent = "Paused.";
    pauseBtn.disabled = true; resumeBtn.disabled = false;
  });

  resumeBtn.addEventListener("click", () => {
    recorder.resume();
    document.getElementById("record-status").textContent = "Recording...";
    pauseBtn.disabled = false; resumeBtn.disabled = true;
  });

  stopBtn.addEventListener("click", async () => {
    const blob = await recorder.stop();
    clearInterval(waveInterval);
    recordedBlob = blob;
    document.getElementById("record-status").textContent = "Recording stopped. Review below.";
    startBtn.disabled = false; pauseBtn.disabled = true; resumeBtn.disabled = true; stopBtn.disabled = true;
    if (blob) {
      const url = URL.createObjectURL(blob);
      document.getElementById("record-audio").src = url;
      document.getElementById("record-playback").classList.remove("hidden");
    }
  });

  document.getElementById("btn-delete-rec").addEventListener("click", () => {
    recordedBlob = null;
    recorder.reset();
    document.getElementById("record-playback").classList.add("hidden");
    document.getElementById("record-timer").textContent = "00:00";
    document.getElementById("record-status").textContent = "Ready to record.";
  });

  document.getElementById("btn-process-rec").addEventListener("click", async (e) => {
    if (!recordedBlob) return;
    const btn = e.target;
    const form = readMeetingForm("rec");
    if (!form.title) { UI.toast("Enter a meeting name first.", "error"); return; }
    btn.disabled = true; btn.textContent = "Processing...";
    try {
      const meeting = await API.createMeeting(form);
      const ext = (recorder.mediaRecorder && recorder.mediaRecorder.mimeType && recorder.mediaRecorder.mimeType.includes("mp4")) ? "mp4" : "webm";
      const fd = new FormData();
      fd.append("file", recordedBlob, `recording.${ext}`);
      await API.uploadAudio(meeting.id, fd);
      await API.process(meeting.id);
      UI.toast("Meeting created. Processing started.", "success");
      navigate("#/meetings/" + meeting.id);
    } catch (err) {
      UI.toast(err.message, "error", 7000);
      btn.disabled = false; btn.textContent = "Process Meeting";
    }
  });
}

// ==========================================================================
// UPLOAD
// ==========================================================================

async function renderUpload() {
  content().innerHTML = `
    <div class="grid grid-cols-2" style="align-items:start;">
      <div class="card">
        <h3>Meeting Details</h3>
        ${meetingFormFields("up")}
      </div>
      <div class="card">
        <h3>Upload Recording</h3>
        <div class="form-group">
          <label>Audio File</label>
          <input type="file" id="up-file" accept=".mp3,.wav,.m4a,.webm,.ogg,.mp4,audio/*">
          <div class="help-text">Supported formats: MP3, WAV, M4A, WEBM, OGG, MP4. Max size depends on server configuration (default 25 MB).</div>
        </div>
        <div id="up-file-info" class="text-sm text-muted"></div>
        <button class="btn btn-primary btn-block" id="btn-upload-submit" style="margin-top:14px;">Upload &amp; Process</button>
      </div>
    </div>
  `;
  bindChipInput("up");

  const fileInput = document.getElementById("up-file");
  fileInput.addEventListener("change", () => {
    const f = fileInput.files[0];
    document.getElementById("up-file-info").textContent = f ? `Selected: ${f.name} (${(f.size / 1024 / 1024).toFixed(2)} MB)` : "";
  });

  document.getElementById("btn-upload-submit").addEventListener("click", async (e) => {
    const btn = e.target;
    const form = readMeetingForm("up");
    const file = fileInput.files[0];
    if (!form.title) { UI.toast("Enter a meeting name first.", "error"); return; }
    if (!file) { UI.toast("Choose an audio file to upload.", "error"); return; }
    btn.disabled = true; btn.textContent = "Uploading...";
    try {
      const meeting = await API.createMeeting(form);
      const fd = new FormData();
      fd.append("file", file);
      await API.uploadAudio(meeting.id, fd);
      await API.process(meeting.id);
      UI.toast("Meeting created. Processing started.", "success");
      navigate("#/meetings/" + meeting.id);
    } catch (err) {
      UI.toast(err.message, "error", 7000);
      btn.disabled = false; btn.textContent = "Upload & Process";
    }
  });
}

// ------------------------ Shared meeting form ------------------------

function meetingFormFields(prefix) {
  const options = state.meetingTypes.map((t) => `<option value="${UI.escapeHtml(t)}">${UI.escapeHtml(t)}</option>`).join("");
  return `
    <div class="form-group">
      <label>Meeting Name</label>
      <input type="text" id="${prefix}-title" placeholder="e.g. Q3 Planning Sync">
    </div>
    <div class="form-row">
      <div class="form-group">
        <label>Meeting Date</label>
        <input type="datetime-local" id="${prefix}-date">
      </div>
      <div class="form-group">
        <label>Meeting Type</label>
        <select id="${prefix}-type">${options}</select>
      </div>
    </div>
    <div class="form-group">
      <label>Participants</label>
      <div class="chip-input" id="${prefix}-participants-wrap">
        <input type="text" id="${prefix}-participant-input" placeholder="Type a name and press Enter">
      </div>
    </div>
    <div class="form-group">
      <label>AI Provider</label>
      <select id="${prefix}-provider">
        <option value="automatic">Automatic (recommended - falls back if one is unavailable)</option>
        <option value="openai">OpenAI only</option>
        <option value="anthropic">Claude only</option>
        <option value="gemini">Gemini only</option>
      </select>
    </div>
    <div class="form-group">
      <label>Notes</label>
      <textarea id="${prefix}-notes" placeholder="Agenda or context (optional)"></textarea>
    </div>
  `;
}

function bindChipInput(prefix) {
  const wrap = document.getElementById(`${prefix}-participants-wrap`);
  const input = document.getElementById(`${prefix}-participant-input`);
  wrap._chips = [];
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && input.value.trim()) {
      e.preventDefault();
      addChip(wrap, input.value.trim());
      input.value = "";
    }
  });
}

function addChip(wrap, name) {
  wrap._chips.push(name);
  const chip = document.createElement("span");
  chip.className = "chip";
  chip.innerHTML = `${UI.escapeHtml(name)} <button type="button">x</button>`;
  chip.querySelector("button").addEventListener("click", () => {
    wrap._chips = wrap._chips.filter((n) => n !== name);
    chip.remove();
  });
  wrap.insertBefore(chip, document.getElementById(wrap.id.replace("-wrap", "-input")));
}

function readMeetingForm(prefix) {
  const wrap = document.getElementById(`${prefix}-participants-wrap`);
  const dateVal = document.getElementById(`${prefix}-date`).value;
  return {
    title: document.getElementById(`${prefix}-title`).value.trim(),
    meeting_date: dateVal ? new Date(dateVal).toISOString() : null,
    meeting_type: document.getElementById(`${prefix}-type`).value,
    participants: wrap && wrap._chips ? wrap._chips : [],
    ai_provider_mode: document.getElementById(`${prefix}-provider`).value,
    notes: document.getElementById(`${prefix}-notes`).value.trim() || null,
  };
}

// ==========================================================================
// MEETINGS LIST
// ==========================================================================

async function renderMeetingsList() {
  content().innerHTML = `
    <div class="section">
      <div class="card" style="margin-bottom:18px;">
        <div class="form-row">
          <div class="form-group mb-0">
            <label>Search</label>
            <input type="search" id="ml-q" placeholder="Title, participant, transcript, topic...">
          </div>
          <div class="form-group mb-0">
            <label>Type</label>
            <select id="ml-type"><option value="">All</option>${state.meetingTypes.map((t) => `<option value="${UI.escapeHtml(t)}">${UI.escapeHtml(t)}</option>`).join("")}</select>
          </div>
          <div class="form-group mb-0">
            <label>Status</label>
            <select id="ml-status"><option value="">All</option>${["Created", "Uploaded", "Queued", "Transcribing", "Analysing", "Completed", "Failed"].map((s) => `<option>${s}</option>`).join("")}</select>
          </div>
          <div class="form-group mb-0" style="max-width:140px; align-self:flex-end;">
            <button class="btn btn-primary btn-block" id="ml-search-btn">Search</button>
          </div>
        </div>
      </div>
      <div class="section-header"><h2>All Meetings</h2><button class="btn btn-primary" onclick="navigate('#/upload')">+ New Meeting</button></div>
      <div id="ml-results">${UI.loading()}</div>
    </div>
  `;

  const doSearch = async () => {
    const params = {
      q: document.getElementById("ml-q").value.trim(),
      meeting_type: document.getElementById("ml-type").value,
      status: document.getElementById("ml-status").value,
      limit: 100,
    };
    const resultsEl = document.getElementById("ml-results");
    resultsEl.innerHTML = UI.loading();
    try {
      const resp = await API.listMeetings(params);
      resultsEl.innerHTML = resp.meetings.length
        ? resp.meetings.map((m) => meetingRowWithActions(m)).join("")
        : UI.emptyState("🔍", "No meetings match", "Try a different search or filter.");
      bindMeetingListActions();
    } catch (err) {
      resultsEl.innerHTML = UI.errorState(err.message);
    }
  };

  document.getElementById("ml-search-btn").addEventListener("click", doSearch);
  document.getElementById("ml-q").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });
  doSearch();
}

function meetingRowWithActions(m) {
  return `
    <div class="meeting-row" data-id="${m.id}">
      <div class="meeting-row-main">
        <div class="meeting-row-title">${UI.escapeHtml(m.title)}</div>
        <div class="meeting-row-meta">
          <span>📅 ${UI.formatDate(m.meeting_date || m.created_at)}</span>
          <span>🏷️ ${UI.escapeHtml(m.meeting_type)}</span>
          <span>⏱️ ${UI.formatDuration(m.audio_duration_seconds)}</span>
          <span>🎧 ${UI.escapeHtml(m.transcription_provider || "-")}</span>
          <span>🤖 ${UI.escapeHtml(m.ai_provider_used || m.ai_provider_mode)}</span>
          <span class="badge badge-${UI.statusBadgeClass(m.status)}">${UI.escapeHtml(m.status)}</span>
        </div>
      </div>
      <div class="meeting-row-actions">
        <button class="btn btn-sm" data-action="rename" data-id="${m.id}" data-title="${UI.escapeHtml(m.title)}">Rename</button>
        <button class="btn btn-sm btn-danger" data-action="delete" data-id="${m.id}">Delete</button>
        <button class="btn btn-sm btn-primary" data-action="open" data-id="${m.id}">Open</button>
      </div>
    </div>`;
}

function bindMeetingListActions() {
  document.querySelectorAll(".meeting-row").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.closest("[data-action]")) return;
      navigate("#/meetings/" + row.dataset.id);
    });
  });
  document.querySelectorAll('[data-action="open"]').forEach((btn) => btn.addEventListener("click", () => navigate("#/meetings/" + btn.dataset.id)));
  document.querySelectorAll('[data-action="rename"]').forEach((btn) => btn.addEventListener("click", () => renameMeetingModal(btn.dataset.id, btn.dataset.title)));
  document.querySelectorAll('[data-action="delete"]').forEach((btn) => btn.addEventListener("click", () => deleteMeetingConfirm(btn.dataset.id)));
}

function renameMeetingModal(id, currentTitle) {
  UI.openModal(`
    <div class="modal-header"><h3>Rename Meeting</h3><button class="modal-close" data-close-modal>✕</button></div>
    <div class="form-group"><label>Meeting Name</label><input type="text" id="rename-input" value="${UI.escapeHtml(currentTitle)}"></div>
    <div class="modal-actions"><button class="btn" data-close-modal>Cancel</button><button class="btn btn-primary" id="rename-save">Save</button></div>
  `);
  document.getElementById("rename-save").addEventListener("click", async () => {
    const title = document.getElementById("rename-input").value.trim();
    if (!title) return;
    try {
      await API.updateMeeting(id, { title });
      UI.toast("Meeting renamed.", "success");
      UI.closeModal();
      router();
    } catch (err) { UI.toast(err.message, "error"); }
  });
}

function deleteMeetingConfirm(id) {
  UI.openModal(`
    <div class="modal-header"><h3>Delete Meeting</h3><button class="modal-close" data-close-modal>✕</button></div>
    <p>This permanently deletes the meeting, its transcript, and all extracted data. This can't be undone.</p>
    <div class="modal-actions"><button class="btn" data-close-modal>Cancel</button><button class="btn btn-danger" id="confirm-delete">Delete</button></div>
  `);
  document.getElementById("confirm-delete").addEventListener("click", async () => {
    try {
      await API.deleteMeeting(id);
      UI.toast("Meeting deleted.", "success");
      UI.closeModal();
      router();
    } catch (err) { UI.toast(err.message, "error"); }
  });
}

// ==========================================================================
// MEETING DETAIL
// ==========================================================================

function stopPolling() {
  if (state.pollHandle) { clearInterval(state.pollHandle); state.pollHandle = null; }
}

async function renderMeetingDetail(id, tab) {
  state.meetingId = id;
  state.meetingTab = tab || "overview";
  let meeting;
  try {
    meeting = await API.getMeeting(id);
  } catch (err) {
    content().innerHTML = UI.errorState("Meeting not found.");
    return;
  }

  const tabs = [
    ["overview", "Overview"], ["transcript", "Transcript"], ["summary", "Summary"],
    ["action-items", "Action Items"], ["decisions", "Decisions"], ["topics", "Topics"],
    ["ask-ai", "Ask AI"], ["report", "Report"],
  ];

  content().innerHTML = `
    <div class="section-header">
      <div>
        <h2 style="margin-bottom:2px;">${UI.escapeHtml(meeting.title)}</h2>
        <div class="text-sm text-muted">${UI.formatDate(meeting.meeting_date || meeting.created_at)} · ${UI.escapeHtml(meeting.meeting_type)}</div>
      </div>
      <div class="flex-gap">
        <span class="badge badge-${UI.statusBadgeClass(meeting.status)}">${UI.escapeHtml(meeting.status)}</span>
        <button class="btn btn-sm" onclick="navigate('#/meetings')"><- Back</button>
      </div>
    </div>
    <div id="processing-banner"></div>
    <div class="tabs">
      ${tabs.map(([key, label]) => `<button class="tab-btn ${key === state.meetingTab ? "active" : ""}" data-tab="${key}">${label}</button>`).join("")}
    </div>
    <div id="tab-content">${UI.loading()}</div>
  `;

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => navigate(`#/meetings/${id}/${btn.dataset.tab}`));
  });

  await renderProcessingBanner(meeting);
  await renderMeetingTab(meeting, state.meetingTab);

  if (["Queued", "Transcribing", "Analysing"].includes(meeting.status)) {
    state.pollHandle = setInterval(async () => {
      try {
        const status = await API.status(id);
        await renderProcessingBanner(null, status);
        if (["Completed", "Failed"].includes(status.status)) {
          stopPolling();
          const fresh = await API.getMeeting(id);
          await renderMeetingTab(fresh, state.meetingTab);
          UI.toast(status.status === "Completed" ? "Processing completed." : "Processing failed.", status.status === "Completed" ? "success" : "error");
        }
      } catch (e) { /* keep polling silently */ }
    }, 3000);
  }
}

async function renderProcessingBanner(meeting, statusOverride) {
  const banner = document.getElementById("processing-banner");
  if (!banner) return;
  let status = statusOverride;
  if (!status && meeting && ["Queued", "Transcribing", "Analysing", "Uploaded", "Created"].includes(meeting.status)) {
    try { status = await API.status(meeting.id); } catch (e) { status = null; }
  }
  if (!status || ["Completed"].includes(status.status) && !statusOverride) {
    if (meeting && meeting.status === "Failed") {
      banner.innerHTML = `<div class="error-state" style="margin-bottom:16px;">Processing failed: ${UI.escapeHtml(meeting.error_message || "Unknown error.")}</div>`;
    } else {
      banner.innerHTML = "";
    }
    return;
  }
  if (status.status === "Failed") {
    banner.innerHTML = `<div class="error-state" style="margin-bottom:16px;">Processing failed: ${UI.escapeHtml(status.error_message || "Unknown error.")}</div>`;
    return;
  }
  if (["Queued", "Transcribing", "Analysing", "Uploaded"].includes(status.status)) {
    banner.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="flex-between" style="margin-bottom:8px;">
          <strong>${UI.escapeHtml(status.current_step || status.status + "...")}</strong>
          <span class="text-sm text-muted">${status.progress_percent}%</span>
        </div>
        <div class="progress-bar"><div class="progress-bar-fill" style="width:${status.progress_percent}%;"></div></div>
      </div>`;
  } else {
    banner.innerHTML = "";
  }
}

async function renderMeetingTab(meeting, tab) {
  const el = document.getElementById("tab-content");
  el.innerHTML = UI.loading();
  try {
    switch (tab) {
      case "overview": return (el.innerHTML = await overviewTab(meeting));
      case "transcript": return (el.innerHTML = await transcriptTab(meeting));
      case "summary": return (el.innerHTML = await summaryTab(meeting));
      case "action-items": return (el.innerHTML = await actionItemsTab(meeting));
      case "decisions": return (el.innerHTML = await decisionsTab(meeting));
      case "topics": return (el.innerHTML = await topicsTab(meeting));
      case "ask-ai": return (el.innerHTML = await askAiTab(meeting));
      case "report": return (el.innerHTML = await reportTab(meeting));
      default: return (el.innerHTML = await overviewTab(meeting));
    }
  } catch (err) {
    el.innerHTML = UI.errorState(err.message);
  } finally {
    bindMeetingTabEvents(meeting, tab);
  }
}

// ---- Overview ----

async function overviewTab(meeting) {
  const canProcess = !!meeting.audio_original_name;
  return `
    <div class="grid grid-cols-2">
      <div class="card">
        <h3>Meeting Information</h3>
        <table>
          <tr><td class="text-muted">Meeting Name</td><td>${UI.escapeHtml(meeting.title)}</td></tr>
          <tr><td class="text-muted">Date</td><td>${UI.formatDateTime(meeting.meeting_date)}</td></tr>
          <tr><td class="text-muted">Duration</td><td>${UI.formatDuration(meeting.audio_duration_seconds)}</td></tr>
          <tr><td class="text-muted">Participants</td><td>${meeting.participants.length ? meeting.participants.map((p) => UI.escapeHtml(p.name)).join(", ") : "Not recorded"}</td></tr>
          <tr><td class="text-muted">Status</td><td><span class="badge badge-${UI.statusBadgeClass(meeting.status)}">${meeting.status}</span></td></tr>
          <tr><td class="text-muted">Transcription Provider</td><td>${UI.escapeHtml(meeting.transcription_provider || "Not yet transcribed")}</td></tr>
          <tr><td class="text-muted">AI Provider</td><td>${UI.escapeHtml(meeting.ai_provider_used || meeting.ai_provider_mode)}</td></tr>
          <tr><td class="text-muted">Audio File</td><td>${UI.escapeHtml(meeting.audio_original_name || "None uploaded")}</td></tr>
        </table>
        ${meeting.notes ? `<div class="divider"></div><div class="text-muted text-sm">Notes</div><p>${UI.escapeHtml(meeting.notes)}</p>` : ""}
      </div>
      <div class="card">
        <h3>Actions</h3>
        <div style="display:flex; flex-direction:column; gap:10px;">
          <button class="btn btn-primary" id="ov-process" ${canProcess ? "" : "disabled"}>Run Full Processing (Transcribe + Analyse)</button>
          <button class="btn" id="ov-transcribe" ${canProcess ? "" : "disabled"}>Transcribe Only</button>
          <button class="btn" id="ov-analyze" ${meeting.transcription_provider ? "" : "disabled"}>Re-run Analysis</button>
          <hr class="divider">
          <a class="btn" href="/api/meetings/${meeting.id}/export/txt">⬇ Export Transcript (.txt)</a>
          <a class="btn" href="/api/meetings/${meeting.id}/export/markdown">⬇ Export Notes (.md)</a>
          <a class="btn" href="/api/meetings/${meeting.id}/export/json">⬇ Export Analysis (.json)</a>
          <hr class="divider">
          <button class="btn btn-danger" id="ov-delete">Delete Meeting</button>
        </div>
        ${!canProcess ? `<p class="text-sm text-muted" style="margin-top:10px;">No audio uploaded yet.</p>` : ""}
      </div>
    </div>
  `;
}

function bindMeetingTabEvents(meeting, tab) {
  if (tab === "overview") {
    const processBtn = document.getElementById("ov-process");
    const transcribeBtn = document.getElementById("ov-transcribe");
    const analyzeBtn = document.getElementById("ov-analyze");
    const deleteBtn = document.getElementById("ov-delete");
    if (processBtn) processBtn.addEventListener("click", () => runAction(() => API.process(meeting.id), meeting.id));
    if (transcribeBtn) transcribeBtn.addEventListener("click", () => runAction(() => API.transcribe(meeting.id), meeting.id));
    if (analyzeBtn) analyzeBtn.addEventListener("click", () => runAction(() => API.analyze(meeting.id), meeting.id));
    if (deleteBtn) deleteBtn.addEventListener("click", () => deleteMeetingConfirmThenNavigate(meeting.id));
  }
  if (tab === "transcript") bindTranscriptTabEvents(meeting);
  if (tab === "action-items") bindActionItemsTabEvents(meeting);
  if (tab === "ask-ai") bindAskAiTabEvents(meeting);
  if (tab === "report") bindReportTabEvents(meeting);
}

async function runAction(fn, meetingId) {
  try {
    await fn();
    UI.toast("Started. Watch the progress bar above.", "success");
    const fresh = await API.getMeeting(meetingId);
    await renderProcessingBanner(fresh);
    await renderMeetingTab(fresh, state.meetingTab);
    // (re)start polling
    stopPolling();
    state.pollHandle = setInterval(async () => {
      try {
        const status = await API.status(meetingId);
        await renderProcessingBanner(null, status);
        if (["Completed", "Failed"].includes(status.status)) {
          stopPolling();
          const f = await API.getMeeting(meetingId);
          await renderMeetingTab(f, state.meetingTab);
          UI.toast(status.status === "Completed" ? "Processing completed." : "Processing failed.", status.status === "Completed" ? "success" : "error");
        }
      } catch (e) {}
    }, 3000);
  } catch (err) {
    UI.toast(err.message, "error", 8000);
  }
}

function deleteMeetingConfirmThenNavigate(id) {
  UI.openModal(`
    <div class="modal-header"><h3>Delete Meeting</h3><button class="modal-close" data-close-modal>✕</button></div>
    <p>This permanently deletes the meeting, its transcript, and all extracted data. This can't be undone.</p>
    <div class="modal-actions"><button class="btn" data-close-modal>Cancel</button><button class="btn btn-danger" id="confirm-delete-2">Delete</button></div>
  `);
  document.getElementById("confirm-delete-2").addEventListener("click", async () => {
    try {
      await API.deleteMeeting(id);
      UI.closeModal();
      UI.toast("Meeting deleted.", "success");
      navigate("#/meetings");
    } catch (err) { UI.toast(err.message, "error"); }
  });
}

// ---- Transcript ----

async function transcriptTab(meeting) {
  let transcript;
  try {
    transcript = await API.getTranscript(meeting.id);
  } catch (err) {
    return UI.emptyState("📝", "No transcript yet", "Transcribe this meeting from the Overview tab first.");
  }

  const hasSpeakers = transcript.has_speaker_labels && transcript.segments.some((s) => s.speaker);
  const segmentsHtml = transcript.segments.length
    ? transcript.segments.map((s) => `
        <div class="transcript-segment" data-text="${UI.escapeHtml(s.text.toLowerCase())}">
          <span class="transcript-ts">[${UI.formatClock(s.start_time)}]</span>
          ${s.speaker ? `<span class="transcript-speaker">${UI.escapeHtml(s.speaker)}:</span>` : ""}
          <span class="transcript-text">${UI.escapeHtml(s.text)}</span>
        </div>`).join("")
    : `<p style="white-space:pre-wrap;">${UI.escapeHtml(transcript.current_text)}</p>`;

  return `
    <div class="card" style="margin-bottom:16px;">
      <div class="flex-between">
        <div class="flex-gap">
          <span class="badge badge-info">${UI.escapeHtml(transcript.provider || "")}</span>
          <span class="text-sm text-muted">${transcript.word_count || 0} words · ${UI.formatDuration(transcript.duration_seconds)} · ${transcript.language || "language unknown"}</span>
        </div>
        <div class="flex-gap">
          <input type="search" id="tr-search" placeholder="Search transcript..." style="width:200px;">
          <button class="btn btn-sm" id="tr-copy">Copy</button>
        </div>
      </div>
      ${!hasSpeakers ? `<div class="help-text" style="margin-top:10px;">Speaker diarization is unavailable with the currently configured transcription provider (OpenAI Whisper). The transcript is shown without speaker labels rather than guessing who spoke.</div>` : ""}
      ${transcript.edited_text ? `<div class="help-text" style="margin-top:6px;">This transcript has edits. <button class="btn btn-sm" id="tr-view-original" style="margin-left:6px;">View Original</button></div>` : ""}
    </div>

    <div class="tabs" style="margin-bottom:10px;">
      <button class="tab-btn active" id="tr-tab-view">View</button>
      <button class="tab-btn" id="tr-tab-edit">Edit</button>
    </div>

    <div class="card" id="tr-view-panel">
      <div id="tr-segments">${segmentsHtml}</div>
    </div>

    <div class="card transcript-editor hidden" id="tr-edit-panel">
      <textarea id="tr-edit-text">${UI.escapeHtml(transcript.current_text)}</textarea>
      <div class="modal-actions" style="margin-top:12px;">
        <button class="btn" id="tr-cancel-edit">Cancel</button>
        <button class="btn btn-primary" id="tr-save-edit">Save Corrections</button>
      </div>
    </div>

    ${hasSpeakers ? `
    <div class="card" style="margin-top:16px;">
      <h4>Rename Speakers</h4>
      <div class="form-row" id="tr-speaker-rename">
        <div class="form-group"><label>From</label><input type="text" id="tr-speaker-from" placeholder="e.g. Speaker 1"></div>
        <div class="form-group"><label>To</label><input type="text" id="tr-speaker-to" placeholder="e.g. Oleh"></div>
        <div class="form-group" style="align-self:flex-end;"><button class="btn btn-primary btn-block" id="tr-speaker-save">Rename</button></div>
      </div>
    </div>` : ""}
  `;
}

function bindTranscriptTabEvents(meeting) {
  const searchInput = document.getElementById("tr-search");
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      const q = searchInput.value.toLowerCase();
      document.querySelectorAll(".transcript-segment").forEach((seg) => {
        seg.style.display = !q || seg.dataset.text.includes(q) ? "" : "none";
      });
    });
  }
  const copyBtn = document.getElementById("tr-copy");
  if (copyBtn) copyBtn.addEventListener("click", async () => {
    const t = await API.getTranscript(meeting.id);
    navigator.clipboard.writeText(t.current_text).then(() => UI.toast("Transcript copied.", "success")).catch(() => UI.toast("Could not copy to clipboard.", "error"));
  });

  const viewTab = document.getElementById("tr-tab-view");
  const editTab = document.getElementById("tr-tab-edit");
  const viewPanel = document.getElementById("tr-view-panel");
  const editPanel = document.getElementById("tr-edit-panel");
  if (viewTab && editTab) {
    viewTab.addEventListener("click", () => { viewTab.classList.add("active"); editTab.classList.remove("active"); viewPanel.classList.remove("hidden"); editPanel.classList.add("hidden"); });
    editTab.addEventListener("click", () => { editTab.classList.add("active"); viewTab.classList.remove("active"); editPanel.classList.remove("hidden"); viewPanel.classList.add("hidden"); });
  }
  const cancelEdit = document.getElementById("tr-cancel-edit");
  if (cancelEdit) cancelEdit.addEventListener("click", () => { viewTab.click(); });
  const saveEdit = document.getElementById("tr-save-edit");
  if (saveEdit) saveEdit.addEventListener("click", async () => {
    try {
      await API.updateTranscript(meeting.id, document.getElementById("tr-edit-text").value);
      UI.toast("Transcript corrections saved.", "success");
      const fresh = await API.getMeeting(meeting.id);
      await renderMeetingTab(fresh, "transcript");
    } catch (err) { UI.toast(err.message, "error"); }
  });
  const speakerSave = document.getElementById("tr-speaker-save");
  if (speakerSave) speakerSave.addEventListener("click", async () => {
    const from = document.getElementById("tr-speaker-from").value.trim();
    const to = document.getElementById("tr-speaker-to").value.trim();
    if (!from || !to) return;
    try {
      await API.renameSpeaker(meeting.id, from, to);
      UI.toast("Speaker renamed.", "success");
      const fresh = await API.getMeeting(meeting.id);
      await renderMeetingTab(fresh, "transcript");
    } catch (err) { UI.toast(err.message, "error"); }
  });
}

// ---- Summary ----

async function summaryTab(meeting) {
  let analysis;
  try { analysis = await API.getAnalysis(meeting.id); }
  catch (err) { return UI.emptyState("🧠", "No analysis yet", "Run analysis from the Overview tab first."); }

  const s = analysis.summary;
  return `
    <div class="grid grid-cols-2">
      <div class="card">
        <h3>Executive Summary</h3>
        <p>${UI.escapeHtml(s.executive_summary) || "<span class='text-muted'>Not available.</span>"}</p>
        <div class="divider"></div>
        <h4>Short Summary</h4>
        <p>${UI.escapeHtml(s.short_summary)}</p>
        <h4>Meeting Outcome</h4>
        <p>${UI.escapeHtml(s.meeting_outcome) || "<span class='text-muted'>Not stated.</span>"}</p>
      </div>
      <div class="card">
        <h3>Detailed Summary</h3>
        <p style="white-space:pre-wrap;">${UI.escapeHtml(s.detailed_summary)}</p>
        <div class="divider"></div>
        <h4>Key Points</h4>
        <ul>${(s.key_points || []).map((k) => `<li>${UI.escapeHtml(k)}</li>`).join("") || "<li class='text-muted'>None extracted.</li>"}</ul>
      </div>
    </div>
    <div class="card" style="margin-top:16px;">
      <div class="flex-between">
        <h3 class="mb-0">Meeting Tone</h3>
        <span class="badge badge-${UI.statusBadgeClass(s.tone_label)}">${UI.escapeHtml(s.tone_label)}</span>
      </div>
      <p class="text-sm text-muted">AI-estimated meeting tone (not a psychological assessment of any participant).</p>
      ${s.tone_note ? `<p>${UI.escapeHtml(s.tone_note)}</p>` : ""}
    </div>
  `;
}

// ---- Action Items ----

async function actionItemsTab(meeting) {
  let analysis;
  try { analysis = await API.getAnalysis(meeting.id); }
  catch (err) { return UI.emptyState("✅", "No action items yet", "Run analysis from the Overview tab first."); }

  if (!analysis.action_items.length) return UI.emptyState("✅", "No action items detected", "MeetMind AI didn't find any clearly assigned tasks in this transcript.");

  return `
    <div class="table-wrap"><table>
      <thead><tr><th>Task</th><th>Owner</th><th>Deadline</th><th>Priority</th><th>Status</th><th>Evidence</th></tr></thead>
      <tbody>
        ${analysis.action_items.map((a) => `
          <tr>
            <td>${UI.escapeHtml(a.task)}</td>
            <td>${a.owner ? UI.escapeHtml(a.owner) : "<span class='text-muted'>Unassigned</span>"}</td>
            <td>${a.deadline ? UI.escapeHtml(a.deadline) : "<span class='text-muted'>None stated</span>"}</td>
            <td><span class="badge badge-${UI.statusBadgeClass(a.priority)}">${a.priority}</span></td>
            <td>
              <select class="ai-status-select" data-id="${a.id}">
                ${["Open", "In Progress", "Completed", "Cancelled"].map((st) => `<option value="${st}" ${st === a.status ? "selected" : ""}>${st}</option>`).join("")}
              </select>
            </td>
            <td class="text-sm text-muted">${a.evidence ? `"${UI.escapeHtml(a.evidence)}"` : "-"}</td>
          </tr>`).join("")}
      </tbody>
    </table></div>
  `;
}

function bindActionItemsTabEvents() {
  document.querySelectorAll(".ai-status-select").forEach((sel) => {
    sel.addEventListener("change", async () => {
      try {
        await API.updateActionItem(sel.dataset.id, { status: sel.value });
        UI.toast("Status updated.", "success");
      } catch (err) { UI.toast(err.message, "error"); }
    });
  });
}

// ---- Decisions ----

async function decisionsTab(meeting) {
  let analysis;
  try { analysis = await API.getAnalysis(meeting.id); }
  catch (err) { return UI.emptyState("📌", "No decisions yet", "Run analysis from the Overview tab first."); }

  if (!analysis.decisions.length) return UI.emptyState("📌", "No decisions detected", "MeetMind AI didn't find explicit decisions in this transcript.");

  return analysis.decisions.map((d) => `
    <div class="card" style="margin-bottom:12px;">
      <div class="flex-between"><strong>${UI.escapeHtml(d.decision)}</strong><span class="badge badge-${UI.statusBadgeClass(d.status)}">${d.status}</span></div>
      ${d.context ? `<p class="text-sm text-muted" style="margin-top:8px;">${UI.escapeHtml(d.context)}</p>` : ""}
    </div>
  `).join("");
}

// ---- Topics (+ questions/blockers/next steps) ----

async function topicsTab(meeting) {
  let analysis;
  try { analysis = await API.getAnalysis(meeting.id); }
  catch (err) { return UI.emptyState("🏷️", "No topics yet", "Run analysis from the Overview tab first."); }

  return `
    <div class="card" style="margin-bottom:16px;">
      <h3>Topics</h3>
      <div>${analysis.summary.topics.map((t) => `<span class="tag">${UI.escapeHtml(t)}</span>`).join("") || "<span class='text-muted'>None detected.</span>"}</div>
    </div>
    <div class="grid grid-cols-2">
      <div class="card">
        <h3>Questions &amp; Open Issues</h3>
        ${analysis.questions.length ? `<ul>${analysis.questions.map((q) => `<li><span class="badge badge-neutral" style="margin-right:6px;">${q.category.replace("_", " ")}</span>${UI.escapeHtml(q.text)}</li>`).join("")}</ul>` : "<p class='text-muted'>None detected.</p>"}
      </div>
      <div class="card">
        <h3>Blockers</h3>
        ${analysis.blockers.length ? `<ul>${analysis.blockers.map((b) => `<li>${UI.escapeHtml(b)}</li>`).join("")}</ul>` : "<p class='text-muted'>None detected.</p>"}
        <div class="divider"></div>
        <h3>Next Steps</h3>
        ${analysis.next_steps.length ? `<ul>${analysis.next_steps.map((n) => `<li>${UI.escapeHtml(n)}</li>`).join("")}</ul>` : "<p class='text-muted'>None detected.</p>"}
      </div>
    </div>
  `;
}

// ---- Ask AI (per meeting) ----

async function askAiTab(meeting) {
  if (!(await hasTranscript(meeting.id))) {
    return UI.emptyState("💬", "No transcript yet", "Transcribe this meeting from the Overview tab before asking questions.");
  }
  return `
    <div class="card">
      <div class="chat-log" id="chat-log"></div>
      <div class="form-row">
        <input type="text" id="chat-input" placeholder="e.g. What deadline did we agree on for the API integration?">
        <button class="btn btn-primary" id="chat-send" style="max-width:120px;">Ask</button>
      </div>
    </div>
  `;
}

async function hasTranscript(meetingId) {
  try { await API.getTranscript(meetingId); return true; } catch (e) { return false; }
}

function bindAskAiTabEvents(meeting) {
  const sendBtn = document.getElementById("chat-send");
  const input = document.getElementById("chat-input");
  if (!sendBtn) return;
  const send = async () => {
    const q = input.value.trim();
    if (!q) return;
    appendChat("user", q);
    input.value = "";
    sendBtn.disabled = true;
    const thinkingId = appendChat("ai", "Thinking...");
    try {
      const res = await API.askMeeting(meeting.id, q);
      updateChat(thinkingId, res.answer, res.evidence);
    } catch (err) {
      updateChat(thinkingId, "Sorry - " + err.message, []);
    } finally {
      sendBtn.disabled = false;
    }
  };
  sendBtn.addEventListener("click", send);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
}

let chatCounter = 0;
function appendChat(role, text) {
  const log = document.getElementById("chat-log");
  const id = "chat-" + (++chatCounter);
  const el = document.createElement("div");
  el.className = `chat-msg ${role}`;
  el.id = id;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return id;
}
function updateChat(id, text, evidence) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text;
  if (evidence && evidence.length) {
    const ev = document.createElement("div");
    ev.className = "chat-evidence";
    ev.innerHTML = evidence.map((e) => `"${UI.escapeHtml(e.quote)}"`).join("<br>");
    el.appendChild(ev);
  }
}

// ---- Report ----

async function reportTab(meeting) {
  let report;
  try { report = await API.getReport(meeting.id); }
  catch (err) { return UI.emptyState("📄", "No report available yet", "Run analysis from the Overview tab first."); }

  return `
    <div class="card" style="margin-bottom:16px;">
      <div class="flex-between">
        <h3 class="mb-0">Structured Meeting Report</h3>
        <div class="flex-gap">
          <a class="btn btn-sm" href="/api/meetings/${meeting.id}/export/json">JSON</a>
          <a class="btn btn-sm" href="/api/meetings/${meeting.id}/export/markdown">Markdown</a>
          <a class="btn btn-sm" href="/api/action-items/export/csv?meeting_id=${meeting.id}">CSV</a>
        </div>
      </div>
      <p style="margin-top:12px;">${UI.escapeHtml(report.executive_summary) || "<span class='text-muted'>No summary yet.</span>"}</p>
      <table>
        <tr><td class="text-muted">AI Provider Used</td><td>${UI.escapeHtml(report.ai_provider_used || "N/A")}</td></tr>
        <tr><td class="text-muted">Transcription Provider</td><td>${UI.escapeHtml(report.transcription_provider || "N/A")}</td></tr>
        <tr><td class="text-muted">Processing Time</td><td>${report.processing_time_seconds ? report.processing_time_seconds.toFixed(1) + "s" : "N/A"}</td></tr>
      </table>
    </div>

    <div class="card" style="margin-bottom:16px;">
      <div class="flex-between"><h3 class="mb-0">Meeting Minutes</h3><button class="btn btn-sm" id="report-copy-minutes">Copy</button></div>
      <pre id="minutes-text" style="white-space:pre-wrap; font-family:inherit; margin-top:10px;">${UI.loading()}</pre>
    </div>

    <div class="card">
      <h3>Follow-Up Email</h3>
      <div class="form-row">
        <select id="email-tone">
          <option>Professional</option><option>Friendly</option><option>Concise</option><option>Detailed</option>
        </select>
        <button class="btn btn-primary" id="email-generate" style="max-width:180px;">Generate Email</button>
      </div>
      <div id="email-result" style="margin-top:14px;"></div>
    </div>
  `;
}

function bindReportTabEvents(meeting) {
  const minutesEl = document.getElementById("minutes-text");
  if (minutesEl) {
    API.getRaw(`/api/meetings/${meeting.id}/minutes`).then((r) => r.text()).then((text) => {
      minutesEl.textContent = text;
    }).catch(() => { minutesEl.textContent = "Could not load minutes."; });
  }
  const copyBtn = document.getElementById("report-copy-minutes");
  if (copyBtn) copyBtn.addEventListener("click", () => {
    navigator.clipboard.writeText(minutesEl.textContent).then(() => UI.toast("Minutes copied.", "success"));
  });

  const genBtn = document.getElementById("email-generate");
  if (genBtn) genBtn.addEventListener("click", async () => {
    const tone = document.getElementById("email-tone").value;
    genBtn.disabled = true; genBtn.textContent = "Generating...";
    try {
      const res = await API.followUpEmail(meeting.id, tone);
      document.getElementById("email-result").innerHTML = `
        <div class="form-group"><label>Subject</label><input type="text" readonly value="${UI.escapeHtml(res.subject)}" id="email-subject"></div>
        <div class="form-group"><label>Body</label><textarea readonly style="min-height:240px;" id="email-body">${UI.escapeHtml(res.body)}</textarea></div>
        <div class="flex-gap">
          <button class="btn" id="email-copy">Copy Email</button>
          ${res.ai_provider_used ? `<span class="text-sm text-muted">Generated by ${UI.escapeHtml(res.ai_provider_used)}</span>` : `<span class="text-sm text-muted">Generated from a template (no AI provider available)</span>`}
        </div>
      `;
      document.getElementById("email-copy").addEventListener("click", () => {
        const text = `Subject: ${document.getElementById("email-subject").value}\n\n${document.getElementById("email-body").value}`;
        navigator.clipboard.writeText(text).then(() => UI.toast("Email copied.", "success"));
      });
    } catch (err) {
      UI.toast(err.message, "error", 7000);
    } finally {
      genBtn.disabled = false; genBtn.textContent = "Generate Email";
    }
  });
}

// ==========================================================================
// GLOBAL ACTION ITEMS
// ==========================================================================

async function renderActionItems() {
  content().innerHTML = `
    <div class="section-header">
      <h2>Action Items</h2>
      <div class="flex-gap">
        <select id="gai-status"><option value="">All statuses</option>${["Open", "In Progress", "Completed", "Cancelled"].map((s) => `<option>${s}</option>`).join("")}</select>
        <a class="btn btn-sm" href="/api/action-items/export/csv">⬇ Export CSV</a>
      </div>
    </div>
    <div id="gai-results">${UI.loading()}</div>
  `;

  const load = async () => {
    const status = document.getElementById("gai-status").value;
    const resultsEl = document.getElementById("gai-results");
    resultsEl.innerHTML = UI.loading();
    try {
      const resp = await API.listActionItems({ status });
      if (!resp.action_items.length) { resultsEl.innerHTML = UI.emptyState("✅", "No action items found"); return; }
      resultsEl.innerHTML = `
        <div class="table-wrap"><table>
          <thead><tr><th>Task</th><th>Meeting</th><th>Owner</th><th>Deadline</th><th>Priority</th><th>Status</th></tr></thead>
          <tbody>
            ${resp.action_items.map((a) => `
              <tr>
                <td>${UI.escapeHtml(a.task)}</td>
                <td><a href="#/meetings/${a.meeting_id}">${UI.escapeHtml(a.meeting_title || "-")}</a></td>
                <td>${a.owner ? UI.escapeHtml(a.owner) : "<span class='text-muted'>Unassigned</span>"}</td>
                <td>${a.deadline_text ? UI.escapeHtml(a.deadline_text) : "<span class='text-muted'>None</span>"}</td>
                <td><span class="badge badge-${UI.statusBadgeClass(a.priority)}">${a.priority}</span></td>
                <td><select class="gai-status-select" data-id="${a.id}">${["Open", "In Progress", "Completed", "Cancelled"].map((st) => `<option ${st === a.status ? "selected" : ""}>${st}</option>`).join("")}</select></td>
              </tr>`).join("")}
          </tbody>
        </table></div>`;
      document.querySelectorAll(".gai-status-select").forEach((sel) => {
        sel.addEventListener("change", async () => {
          try { await API.updateActionItem(sel.dataset.id, { status: sel.value }); UI.toast("Updated.", "success"); }
          catch (err) { UI.toast(err.message, "error"); }
        });
      });
    } catch (err) { resultsEl.innerHTML = UI.errorState(err.message); }
  };
  document.getElementById("gai-status").addEventListener("change", load);
  load();
}

// ==========================================================================
// GLOBAL DECISIONS
// ==========================================================================

async function renderDecisions() {
  content().innerHTML = `
    <div class="section-header">
      <h2>Decisions</h2>
      <select id="gd-status"><option value="">All statuses</option>${["Confirmed", "Proposed", "Unclear"].map((s) => `<option>${s}</option>`).join("")}</select>
    </div>
    <div id="gd-results">${UI.loading()}</div>
  `;
  const load = async () => {
    const status = document.getElementById("gd-status").value;
    const resultsEl = document.getElementById("gd-results");
    resultsEl.innerHTML = UI.loading();
    try {
      const resp = await API.listDecisions({ status });
      resultsEl.innerHTML = resp.decisions.length
        ? resp.decisions.map((d) => `
            <div class="card" style="margin-bottom:12px;">
              <div class="flex-between">
                <strong>${UI.escapeHtml(d.decision_text)}</strong>
                <span class="badge badge-${UI.statusBadgeClass(d.status)}">${d.status}</span>
              </div>
              <div class="text-sm text-muted" style="margin-top:6px;">
                <a href="#/meetings/${d.meeting_id}">${UI.escapeHtml(d.meeting_title || "View meeting")}</a> · ${UI.formatDate(d.created_at)}
              </div>
              ${d.context ? `<p class="text-sm" style="margin-top:8px;">${UI.escapeHtml(d.context)}</p>` : ""}
            </div>`).join("")
        : UI.emptyState("📌", "No decisions found");
    } catch (err) { resultsEl.innerHTML = UI.errorState(err.message); }
  };
  document.getElementById("gd-status").addEventListener("change", load);
  load();
}

// ==========================================================================
// ASK ACROSS MEETINGS
// ==========================================================================

async function renderAskAI() {
  content().innerHTML = `
    <div class="card">
      <h3>Ask Across Meetings</h3>
      <p class="text-sm text-muted">Ask a question spanning multiple stored meetings, e.g. "What deployment decisions did we make this month?" or "What tasks were assigned to Oleh?"</p>
      <div class="chat-log" id="global-chat-log"></div>
      <div class="form-row">
        <input type="text" id="global-chat-input" placeholder="Ask about your meetings...">
        <button class="btn btn-primary" id="global-chat-send" style="max-width:120px;">Ask</button>
      </div>
    </div>
  `;
  const sendBtn = document.getElementById("global-chat-send");
  const input = document.getElementById("global-chat-input");
  const send = async () => {
    const q = input.value.trim();
    if (!q) return;
    appendGlobalChat("user", q);
    input.value = "";
    sendBtn.disabled = true;
    const id = appendGlobalChat("ai", "Searching stored meetings...");
    try {
      const res = await API.askAcross(q);
      const sourcesHtml = res.sources.length
        ? "<br>Sources: " + res.sources.map((s) => `<a href="#/meetings/${s.meeting_id}">${UI.escapeHtml(s.title)}</a>`).join(", ")
        : "";
      updateGlobalChat(id, res.answer + sourcesHtml, res.limitation_note);
    } catch (err) {
      updateGlobalChat(id, "Sorry - " + err.message, "");
    } finally {
      sendBtn.disabled = false;
    }
  };
  sendBtn.addEventListener("click", send);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
}

let globalChatCounter = 0;
function appendGlobalChat(role, text) {
  const log = document.getElementById("global-chat-log");
  const id = "gchat-" + (++globalChatCounter);
  const el = document.createElement("div");
  el.className = `chat-msg ${role}`;
  el.id = id;
  el.textContent = text;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
  return id;
}
function updateGlobalChat(id, html, note) {
  const el = document.getElementById(id);
  if (!el) return;
  el.innerHTML = html;
  if (note) {
    const ev = document.createElement("div");
    ev.className = "chat-evidence";
    ev.textContent = note;
    el.appendChild(ev);
  }
}

// ==========================================================================
// REPORTS
// ==========================================================================

async function renderReports() {
  const resp = await API.listMeetings({ limit: 100, status: "Completed" });
  content().innerHTML = `
    <div class="section-header"><h2>Reports</h2></div>
    <p class="text-sm text-muted">Pick a completed meeting to view or export its structured report, minutes, and follow-up email.</p>
    <div id="reports-list">
      ${resp.meetings.length ? resp.meetings.map((m) => `
        <div class="meeting-row" data-id="${m.id}">
          <div class="meeting-row-main">
            <div class="meeting-row-title">${UI.escapeHtml(m.title)}</div>
            <div class="meeting-row-meta"><span>📅 ${UI.formatDate(m.meeting_date || m.created_at)}</span><span>🤖 ${UI.escapeHtml(m.ai_provider_used || "-")}</span></div>
          </div>
          <div class="meeting-row-actions">
            <button class="btn btn-sm" onclick="navigate('#/meetings/${m.id}/report')">View Report</button>
          </div>
        </div>`).join("") : UI.emptyState("📄", "No completed meetings yet", "Reports become available once a meeting finishes processing.")}
    </div>
  `;
}

// ==========================================================================
// AI PROVIDERS
// ==========================================================================

async function renderAIProviders() {
  const data = await API.getProviders();
  content().innerHTML = `
    <div class="section-header"><h2>AI Providers</h2></div>
    <p class="text-sm text-muted">MeetMind AI supports OpenAI, Anthropic Claude, and Google Gemini for meeting analysis, with automatic fallback between them. Transcription is handled separately via the OpenAI Whisper API.</p>
    <div class="grid grid-cols-3" style="margin-top:16px;">
      ${data.providers.map((p) => `
        <div class="card">
          <div class="flex-between">
            <h3 class="mb-0">${providerLabel(p.name)}</h3>
            <span class="badge badge-${p.configured ? "success" : "neutral"}">${p.configured ? "Configured" : "Not configured"}</span>
          </div>
          <div class="text-sm text-muted" style="margin:8px 0;">Model: ${UI.escapeHtml(p.model || "-")}</div>
          <button class="btn btn-sm btn-block" data-test-provider="${p.name}" ${p.configured ? "" : "disabled"}>Test Connection</button>
          <div id="test-result-${p.name}" class="text-sm" style="margin-top:8px;"></div>
        </div>`).join("")}
    </div>
    <div class="card" style="margin-top:20px;">
      <div class="flex-between">
        <h3 class="mb-0">Transcription Provider</h3>
        <span class="badge badge-${data.transcription_provider.configured ? "success" : "neutral"}">${data.transcription_provider.configured ? "Configured" : "Not configured"}</span>
      </div>
      <p class="text-sm text-muted" style="margin-top:8px;">${UI.escapeHtml(data.transcription_provider.label)} - requires OPENAI_API_KEY. Speaker diarization is not provided by this transcription API.</p>
    </div>
    <div class="card" style="margin-top:20px;">
      <h3>Primary Mode</h3>
      <p class="text-sm text-muted">Current default: <strong>${UI.escapeHtml(data.primary_mode)}</strong>. Individual meetings can override this when created. Automatic mode tries OpenAI, then Claude, then Gemini, using whichever are configured.</p>
    </div>
  `;
  document.querySelectorAll("[data-test-provider]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const name = btn.dataset.testProvider;
      const resultEl = document.getElementById(`test-result-${name}`);
      btn.disabled = true;
      resultEl.innerHTML = `<span class="spinner"></span>`;
      try {
        const res = await API.testProvider(name);
        resultEl.innerHTML = res.success
          ? `<span class="badge badge-success">✓ ${res.latency_ms}ms</span> ${UI.escapeHtml(res.message)}`
          : `<span class="badge badge-danger">✗ Failed</span> ${UI.escapeHtml(res.message)}`;
      } catch (err) {
        resultEl.innerHTML = `<span class="badge badge-danger">✗ Error</span> ${UI.escapeHtml(err.message)}`;
      } finally {
        btn.disabled = false;
      }
    });
  });
}

function providerLabel(name) {
  return { openai: "OpenAI", anthropic: "Anthropic Claude", gemini: "Google Gemini" }[name] || name;
}

// ==========================================================================
// SETTINGS
// ==========================================================================

async function renderSettings() {
  const health = await API.health().catch(() => null);
  content().innerHTML = `
    <div class="section-header"><h2>Settings</h2></div>
    <div class="grid grid-cols-2">
      <div class="card">
        <h3>Appearance</h3>
        <div class="form-group">
          <label>Theme</label>
          <select id="settings-theme">
            <option value="system">Match system</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </div>
      </div>
      <div class="card">
        <h3>Application</h3>
        <table>
          <tr><td class="text-muted">Application</td><td>${health ? UI.escapeHtml(health.application) : "MeetMind AI"}</td></tr>
          <tr><td class="text-muted">Environment</td><td>${health ? UI.escapeHtml(health.environment) : "-"}</td></tr>
          <tr><td class="text-muted">Version</td><td>${health ? UI.escapeHtml(health.version) : "-"}</td></tr>
          <tr><td class="text-muted">Author</td><td>Oleh Datsyk</td></tr>
        </table>
      </div>
    </div>
    <div class="card" style="margin-top:16px;">
      <h3>Privacy &amp; Recording Consent</h3>
      <p class="text-sm">Meeting audio is processed for transcription purposes only. Make sure everyone involved has agreed to being recorded and that recording is permitted under applicable law and workplace policy before starting a recording. Uploaded audio is stored on the server so it can be transcribed and re-processed; it is never sent to more AI providers than a given operation requires. See SECURITY.md in the project repository for full details.</p>
    </div>
  `;
  const themeSel = document.getElementById("settings-theme");
  const saved = (() => { try { return localStorage.getItem("meetmind_theme"); } catch (e) { return null; } })();
  themeSel.value = saved || "system";
  themeSel.addEventListener("change", () => {
    const v = themeSel.value;
    if (v === "system") {
      document.documentElement.removeAttribute("data-theme");
      try { localStorage.removeItem("meetmind_theme"); } catch (e) {}
    } else {
      document.documentElement.setAttribute("data-theme", v);
      try { localStorage.setItem("meetmind_theme", v); } catch (e) {}
    }
  });
}
