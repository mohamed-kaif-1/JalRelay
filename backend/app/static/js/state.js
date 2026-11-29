export const state = {
  isMock: false,
  actors: [],
  activeActor: null,
  csrfToken: "",
  capabilities: {
    transcription: false,
    extraction: false,
    synthesis: false,
    stt: false,
    tts: false,
  },
  sources: [],
  reports: [],
  currentReport: null,
  currentEvents: [],
  confirmation: null,
  pendingSubmitRequestId: null,
  pendingSubmitKey: null,
  activeView: "report",
  language: "en",
  inFlightAbort: null,
  selectedReviewId: null,
};

export function clearChildren(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

export function elText(tag, text, className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

export function announce(message, urgent = false) {
  const id = urgent ? "live-alert" : "live-status";
  const box = document.getElementById(id);
  if (!box) return;
  box.textContent = "";
  window.setTimeout(() => {
    box.textContent = message;
  }, 20);
}

export function renderReplyAudio(audioEl, fallbackEl, reply) {
  if (!audioEl) return;
  if (reply?.speech_status === "ready" && reply.audio_base64) {
    const mime = reply.audio_mime || "audio/mpeg";
    audioEl.src = `data:${mime};base64,${reply.audio_base64}`;
    audioEl.hidden = false;
    if (fallbackEl) fallbackEl.hidden = true;
    return;
  }
  audioEl.hidden = true;
  audioEl.removeAttribute("src");
  if (fallbackEl) {
    if (reply?.speech_status === "unavailable") {
      fallbackEl.textContent = "Spoken audio unavailable; text reply is shown above.";
      fallbackEl.hidden = false;
    } else {
      fallbackEl.hidden = true;
    }
  }
}

export function resetTransientReportState() {
  state.confirmation = null;
  state.pendingSubmitRequestId = null;
  state.pendingSubmitKey = null;
  state.currentReport = null;
  state.currentEvents = [];
  state.selectedReviewId = null;
  if (state.inFlightAbort) {
    state.inFlightAbort.abort();
    state.inFlightAbort = null;
  }
}
