import { createApiClient, newRequestId } from "./api.js";
import { createConfirmView } from "./confirm_view.js";
import { UI_COPY } from "./i18n.js";
import { createLookupView } from "./lookup_view.js";
import { createRecorderController } from "./recorder.js";
import { createReportView } from "./report_view.js";
import { createReviewView } from "./review_view.js";
import {
  announce,
  clearChildren,
  resetTransientReportState,
  state,
} from "./state.js";

const api = createApiClient(() => state.csrfToken);

const actorSelect = document.getElementById("actor-select");
const actorAvatar = document.getElementById("actor-avatar");
const actorShortLabel = document.getElementById("actor-short-label");
const langSelect = document.getElementById("lang-select");
const langShortLabel = document.getElementById("lang-short-label");
const navIsland = document.querySelector(".nav-island");
const navPill = document.querySelector(".nav-pill-indicator");
const globalBanner = document.getElementById("global-banner");
const recBadgeText = document.getElementById("rec-state-text");

const LANG_SHORT_CODES = {
  en: { code: "EN", name: "English" },
  ta: { code: "TA", name: "தமிழ் (Tamil)" },
  tanglish: { code: "TN", name: "Tanglish" },
};

const tabs = {
  report: document.getElementById("tab-report"),
  lookup: document.getElementById("tab-lookup"),
  review: document.getElementById("tab-review"),
};

const views = {
  report: document.getElementById("view-report"),
  lookup: document.getElementById("view-lookup"),
  review: document.getElementById("view-review"),
};

function fmtClock(sec) {
  const s = String(sec).padStart(2, "0");
  return `00:${s}`;
}

const recorder = createRecorderController({
  onTick: (sec, maxSec) => {
    if (recBadgeText) recBadgeText.textContent = `${fmtClock(sec)} / ${fmtClock(maxSec)}`;
  },
  onMaxReached: () => {
    document.getElementById("btn-stop")?.click();
  },
  onStatus: (status) => {
    if (status === "idle" && recBadgeText) recBadgeText.textContent = "00:00 / 00:25";
  },
});

let reportView;
let confirmView;
let reviewView;
let lookupView;

function updateNavPill() {
  if (!navIsland || !navPill) return;
  const activeBtn = tabs[state.activeView];
  if (!activeBtn) return;
  const x = activeBtn.offsetLeft - 4;
  const w = activeBtn.offsetWidth;
  if (w <= 0) return;
  navIsland.classList.add("has-pill-indicator");
  navPill.style.width = `${w}px`;
  navPill.style.transform = `translateX(${x}px)`;
}

function switchTab(target) {
  state.activeView = target;
  for (const [key, btn] of Object.entries(tabs)) {
    const active = key === target;
    btn.setAttribute("aria-selected", String(active));
    views[key].hidden = !active;
  }
  updateNavPill();
  if (target === "review") reviewView.renderQueue();
}

function syncActorDisplay() {
  const actor = state.actors.find((a) => a.actor_id === actorSelect.value) || state.activeActor;
  if (!actor) return;
  const shortName = actor.display_name.split(/\s*\(/)[0].trim() || actor.display_name;
  if (actorAvatar) actorAvatar.textContent = shortName.charAt(0).toUpperCase();
  if (actorShortLabel) actorShortLabel.textContent = shortName;
  actorSelect.setAttribute("aria-label", `Actor: ${actor.display_name} (${actor.role})`);
}

function syncLanguageDisplay() {
  const entry = LANG_SHORT_CODES[state.language] || {
    code: String(state.language || "EN").slice(0, 2).toUpperCase(),
    name: state.language,
  };
  if (langShortLabel) langShortLabel.textContent = entry.code;
  langSelect.setAttribute("aria-label", `Language: ${entry.name}`);
}

function renderActors() {
  clearChildren(actorSelect);
  for (const actor of state.actors) {
    const opt = document.createElement("option");
    opt.value = actor.actor_id;
    opt.textContent = `${actor.display_name} (${actor.role})`;
    actorSelect.appendChild(opt);
  }
  if (state.activeActor) actorSelect.value = state.activeActor.actor_id;
  syncActorDisplay();
}

function applySession(sessionRes) {
  const s = sessionRes.data;
  state.isMock = sessionRes.isMock;
  state.actors = s.actors;
  state.activeActor = s.active_actor;
  state.csrfToken = s.csrf_token;
  const raw = s.provider_capabilities || {};
  state.capabilities = {
    transcription: Boolean(raw.transcription ?? raw.stt),
    extraction: Boolean(raw.extraction),
    synthesis: Boolean(raw.synthesis ?? raw.tts),
    stt: Boolean(raw.stt ?? raw.transcription),
    tts: Boolean(raw.tts ?? raw.synthesis),
  };
  renderActors();
}

async function reloadReports(preferReportId = null) {
  const res = await api.listReports();
  state.reports = res.data || [];
  if (preferReportId) {
    const hit = state.reports.find((r) => r.report_id === preferReportId);
    if (hit) state.currentReport = hit;
  }
  if (!state.currentReport || !state.reports.some((r) => r.report_id === state.currentReport.report_id)) {
    state.currentReport =
      state.reports.find((r) => r.state === "draft" || r.state === "needs_information") ||
      state.reports[0] ||
      null;
  }
  reportView.renderDraftSelector();
  reportView.renderCurrentReport();
  reviewView.renderQueue();
}

function applyLanguageUi() {
  const lang = state.language;
  document.documentElement.lang = lang === "ta" ? "ta" : "en";
  const copy = UI_COPY[lang] || UI_COPY.en;
  if (copy.tabs) {
    for (const [key, btn] of Object.entries(tabs)) {
      if (!btn || !copy.tabs[key]) continue;
      const lbl = btn.querySelector(".tab-label");
      if (lbl) lbl.textContent = copy.tabs[key];
      else btn.textContent = copy.tabs[key];
    }
  }
  syncLanguageDisplay();
  window.requestAnimationFrame(updateNavPill);
  document.getElementById("heading-report").textContent = copy.reportTitle;
  document.getElementById("heading-lookup").textContent = copy.lookupTitle;
  document.getElementById("heading-review").textContent = copy.reviewTitle;
  document.getElementById("heading-voice").textContent = copy.voiceTitle;
  document.getElementById("heading-fields").textContent = copy.fieldsTitle;
  document.getElementById("summary-tech-details").textContent = copy.techDetails;
  document.getElementById("btn-save-draft").textContent = copy.saveDraft;
  document.getElementById("btn-open-confirm").textContent = copy.reviewConfirm;
  document.getElementById("btn-submit-button").textContent = copy.confirmSubmit;
  const btnRec = document.getElementById("btn-record");
  if (btnRec) btnRec.setAttribute("aria-label", copy.record);
  const recLbl = document.getElementById("btn-record-label");
  if (recLbl) recLbl.textContent = copy.recordShort || copy.record;
  document.getElementById("btn-stop").textContent = copy.stop;
  document.getElementById("btn-cancel-rec").textContent = copy.cancel;
  const chips = document.querySelectorAll("#voice-prompt-chips .prompt-chip");
  chips.forEach((chip, idx) => {
    if (copy.promptChips?.[idx]) chip.textContent = copy.promptChips[idx];
  });
  const segBtns = document.querySelectorAll("#appearance-segmented .seg-btn");
  segBtns.forEach((btn) => {
    const val = btn.dataset.value;
    if (val && copy.appearances?.[val]) btn.textContent = copy.appearances[val];
  });
  reportView.renderSources();
  reportView.renderDraftSelector();
  reportView.renderCurrentReport();
  lookupView.renderSources();
  reviewView.renderQueue();
  reviewView.renderDetail();
}

async function bootstrap() {
  confirmView = createConfirmView(api, recorder, {
    onSubmitted: async (reportId) => {
      await reloadReports(reportId);
    },
  });
  reportView = createReportView(api, recorder, {
    onOpenConfirm: () => confirmView.openConfirmation(),
    onReloadReports: () => reloadReports(state.currentReport?.report_id),
  });
  reviewView = createReviewView(api, {
    onUpdated: () => reloadReports(state.currentReport?.report_id),
  });
  lookupView = createLookupView(api, recorder);

  for (const [key, btn] of Object.entries(tabs)) {
    btn.addEventListener("click", () => switchTab(key));
  }

  actorSelect.addEventListener("change", async () => {
    const nextActor = actorSelect.value;
    if (recorder.isRecording()) {
      recorder.cancel();
    }
    resetTransientReportState();
    reviewView.clearSelection();
    reportView.invalidateConfirmation();
    try {
      const res = await api.switchActor(nextActor, newRequestId());
      applySession(res);
      await reloadReports();
      lookupView.updateVoiceCapability();
      announce(`Switched active actor to ${state.activeActor?.display_name}`);
    } catch (err) {
      globalBanner.textContent = err.message;
      globalBanner.hidden = false;
    }
  });

  langSelect.addEventListener("change", () => {
    state.language = langSelect.value;
    reportView.invalidateConfirmation();
    applyLanguageUi();
  });

  window.addEventListener("resize", updateNavPill);

  try {
    const sess = await api.bootstrapSession(newRequestId());
    applySession(sess);
    const srcRes = await api.listSources();
    state.sources = srcRes.data || [];
    reportView.renderSources();
    lookupView.renderSources();
    lookupView.updateVoiceCapability();
    await reloadReports();
    applyLanguageUi();
    updateNavPill();
    window.state = state;
  } catch (err) {
    globalBanner.textContent = `Startup failed: ${err.message}`;
    globalBanner.hidden = false;
  }
}

bootstrap();
