/* MeetMind AI - ui.js
   Small helpers: toasts, modal, HTML escaping, date/duration formatting. */

const UI = (() => {
  function toast(message, type = "info", timeout = 4500) {
    const container = document.getElementById("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), timeout);
  }

  function openModal(html) {
    document.getElementById("modal-body").innerHTML = html;
    document.getElementById("modal-overlay").classList.add("open");
  }

  function closeModal() {
    document.getElementById("modal-overlay").classList.remove("open");
    document.getElementById("modal-body").innerHTML = "";
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDate(iso) {
    if (!iso) return "Not set";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  }

  function formatDateTime(iso) {
    if (!iso) return "Not set";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function formatDuration(seconds) {
    if (seconds === null || seconds === undefined) return "-";
    seconds = Math.round(seconds);
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = seconds % 60;
    if (h) return `${h}h ${m}m`;
    if (m) return `${m}m ${s}s`;
    return `${s}s`;
  }

  function formatClock(totalSeconds) {
    totalSeconds = Math.floor(totalSeconds);
    const h = Math.floor(totalSeconds / 3600);
    const m = Math.floor((totalSeconds % 3600) / 60);
    const s = totalSeconds % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
  }

  function statusBadgeClass(status) {
    const map = {
      Completed: "success", Failed: "danger", Transcribing: "info", Analysing: "info",
      Queued: "warning", Uploaded: "neutral", Created: "neutral",
      Open: "warning", "In Progress": "info", Cancelled: "neutral",
      Confirmed: "success", Proposed: "warning", Unclear: "neutral",
      High: "danger", Medium: "warning", Low: "neutral",
      Positive: "success", Neutral: "neutral", Mixed: "warning", Concerned: "danger",
    };
    return map[status] || "neutral";
  }

  function loading(msg = "Loading...") {
    return `<div class="loading-block"><span class="spinner"></span> ${escapeHtml(msg)}</div>`;
  }

  function emptyState(icon, title, sub = "") {
    return `<div class="empty-state"><div class="icon">${icon}</div><div><strong>${escapeHtml(title)}</strong></div>${sub ? `<div class="text-sm">${escapeHtml(sub)}</div>` : ""}</div>`;
  }

  function errorState(message) {
    return `<div class="error-state">⚠️ ${escapeHtml(message)}</div>`;
  }

  return { toast, openModal, closeModal, escapeHtml, formatDate, formatDateTime, formatDuration, formatClock, statusBadgeClass, loading, emptyState, errorState };
})();

document.addEventListener("click", (e) => {
  if (e.target && e.target.id === "modal-overlay") UI.closeModal();
  if (e.target && e.target.closest && e.target.closest("[data-close-modal]")) UI.closeModal();
});
