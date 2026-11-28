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
const langSelect = document.getElementById("lang-select");
const envBadge = document.getElementById("env-badge");
const globalBanner = document.getElementById("global-banner");
const recBadgeText = document.getElementById("rec-state-text");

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

function switchTab(target) {
  state.activeView = target;
  for (const [key, btn] of Object.entries(tabs)) {
    const active = key === target;
    btn.setAttribute("aria-selected", String(active));
    views[key].hidden = !active;
  }
  if (target === "review") reviewView.renderQueue();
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
}

function applySession(sessionRes) {
  const s = sessionRes.data;
  state.isMock = sessionRes.isMock;
  state.actors = s.actors;
  state.activeActor = s.active_actor;
  state.csrfToken = s.csrf_token;
  state.capabilities = s.provider_capabilities;
  envBadge.textContent = s.provider_capabilities?.stt
    ? state.isMock ? "Mock Mode (Synthetic)" : "Synthetic Demo (Voice)"
    : state.isMock ? "Mock Mode (No-Key)" : "Synthetic Demo (No-Key)";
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
    if (tabs.report) tabs.report.textContent = copy.tabs.report;
    if (tabs.lookup) tabs.lookup.textContent = copy.tabs.lookup;
    if (tabs.review) tabs.review.textContent = copy.tabs.review;
  }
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
  } catch (err) {
    globalBanner.textContent = `Startup failed: ${err.message}`;
    globalBanner.hidden = false;
  }
}

bootstrap();
