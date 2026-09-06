/* MeetMind AI - api.js
   Thin fetch wrapper for the REST API. No API keys ever touch this file -
   the browser only ever talks to our own backend. */

const API = (() => {
  async function request(method, path, { body, isForm, raw } = {}) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      if (isForm) {
        opts.body = body; // FormData - browser sets content-type
      } else {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
      }
    }
    let resp;
    try {
      resp = await fetch(path, opts);
    } catch (networkErr) {
      throw new APIError("Could not reach the MeetMind AI server. Check your connection and try again.", 0);
    }

    if (raw) {
      if (!resp.ok) {
        const text = await resp.text().catch(() => "");
        throw new APIError(text || `Request failed (${resp.status}).`, resp.status);
      }
      return resp;
    }

    const contentType = resp.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await resp.json().catch(() => ({})) : await resp.text();

    if (!resp.ok) {
      const detail = (data && (data.detail || data.error)) || (typeof data === "string" ? data : `Request failed (${resp.status}).`);
      throw new APIError(detail, resp.status);
    }
    return data;
  }

  return {
    get: (path) => request("GET", path),
    post: (path, body) => request("POST", path, { body }),
    put: (path, body) => request("PUT", path, { body }),
    del: (path) => request("DELETE", path),
    postForm: (path, formData) => request("POST", path, { body: formData, isForm: true }),
    getRaw: (path) => request("GET", path, { raw: true }),

    health: () => request("GET", "/api/health"),

    // Meetings
    listMeetings: (params = {}) => request("GET", "/api/meetings" + toQuery(params)),
    getMeeting: (id) => request("GET", `/api/meetings/${id}`),
    createMeeting: (payload) => request("POST", "/api/meetings", { body: payload }),
    updateMeeting: (id, payload) => request("PUT", `/api/meetings/${id}`, { body: payload }),
    deleteMeeting: (id) => request("DELETE", `/api/meetings/${id}`),
    uploadAudio: (id, formData) => request("POST", `/api/meetings/${id}/audio`, { body: formData, isForm: true }),

    transcribe: (id) => request("POST", `/api/meetings/${id}/transcribe`),
    analyze: (id) => request("POST", `/api/meetings/${id}/analyze`),
    process: (id) => request("POST", `/api/meetings/${id}/process`),
    status: (id) => request("GET", `/api/meetings/${id}/status`),

    getTranscript: (id) => request("GET", `/api/meetings/${id}/transcript`),
    updateTranscript: (id, edited_text) => request("PUT", `/api/meetings/${id}/transcript`, { body: { edited_text } }),
    renameSpeaker: (id, from_label, to_name) => request("POST", `/api/meetings/${id}/transcript/rename-speaker`, { body: { from_label, to_name } }),

    getAnalysis: (id) => request("GET", `/api/meetings/${id}/analysis`),
    getReport: (id) => request("GET", `/api/meetings/${id}/report`),
    getMinutes: (id) => request("GET", `/api/meetings/${id}/minutes`),
    followUpEmail: (id, tone) => request("POST", `/api/meetings/${id}/follow-up-email`, { body: { tone } }),

    askMeeting: (id, question) => request("POST", `/api/meetings/${id}/question`, { body: { question } }),
    askAcross: (question, meeting_ids) => request("POST", "/api/ask", { body: { question, meeting_ids } }),

    listActionItems: (params = {}) => request("GET", "/api/action-items" + toQuery(params)),
    updateActionItem: (id, payload) => request("PUT", `/api/action-items/${id}`, { body: payload }),

    listDecisions: (params = {}) => request("GET", "/api/decisions" + toQuery(params)),

    getProviders: () => request("GET", "/api/ai/providers"),
    testProvider: (name) => request("POST", `/api/ai/test/${name}`),

    analytics: () => request("GET", "/api/analytics"),
    meetingTypes: () => request("GET", "/api/meeting-types"),
  };

  function toQuery(params) {
    const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
    if (!entries.length) return "";
    return "?" + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");
  }
})();

class APIError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}
