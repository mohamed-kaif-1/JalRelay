import { newRequestId } from "./api.js";
import { UI_COPY, appearanceLabel, formatIstTimestamp, sourceLabel } from "./i18n.js";
import { announce, clearChildren, elText, renderReplyAudio, state } from "./state.js";

export function createConfirmView(api, recorder, { onSubmitted }) {
  const panel = document.getElementById("confirm-panel");
  const dl = document.getElementById("confirm-summary-dl");
  const summaryText = document.getElementById("confirm-summary-text");
  const techText = document.getElementById("confirm-tech-text");
  const audioEl = document.getElementById("confirm-audio");
  const phrasesNote = document.getElementById("confirm-phrases-note");
  const errBanner = document.getElementById("submit-error-banner");
  const errText = document.getElementById("submit-error-text");
  const btnRetry = document.getElementById("btn-retry-submit");
  const btnSubmit = document.getElementById("btn-submit-button");
  const btnVoice = document.getElementById("btn-voice-confirm");
  const btnVoiceStop = document.getElementById("btn-voice-confirm-stop");
  const btnCancel = document.getElementById("btn-cancel-confirm");
  const receiptBanner = document.getElementById("receipt-banner");

  function renderSummary(conf) {
    const rep = state.currentReport;
    const lang = state.language;
    clearChildren(dl);
    const rows = [
      [UI_COPY[lang]?.fields?.sample_id || "Sample ID", rep.fields.sample_id || ""],
      [UI_COPY[lang]?.fields?.source_id || "Water source", sourceLabel(state.sources, rep.fields.source_id, lang)],
      ["Test type", "H2S vial observation"],
      [UI_COPY[lang]?.fields?.collected_at || "Collected at", formatIstTimestamp(rep.fields.collected_at)],
      [UI_COPY[lang]?.fields?.observed_at || "Observed at", formatIstTimestamp(rep.fields.observed_at)],
      [UI_COPY[lang]?.fields?.appearance || "Vial appearance", appearanceLabel(rep.fields.appearance, lang)],
    ];
    for (const [k, v] of rows) {
      dl.appendChild(elText("dt", k));
      const dd = elText("dd", v, "tabular");
      dl.appendChild(dd);
    }
    if (techText) {
      techText.textContent = `Report ${rep.report_id} · Version ${rep.version} · Round ${rep.submission_round}`;
    }
    summaryText.textContent = conf.summary.display_text;
    renderReplyAudio(audioEl, null, conf.summary);
    phrasesNote.textContent = UI_COPY[state.language].affirmations;
    btnVoice.disabled = !(state.capabilities?.transcription || state.capabilities?.stt);
  }

  async function openConfirmation() {
    const rep = state.currentReport;
    if (!rep || rep.missing_fields.length > 0) return;
    errBanner.hidden = true;
    receiptBanner.hidden = true;
    try {
      const res = await api.createConfirmation(
        rep.report_id,
        rep.version,
        state.language,
        newRequestId()
      );
      state.confirmation = res.data;
      state.pendingSubmitRequestId = null;
      state.pendingSubmitKey = null;
      renderSummary(res.data);
      panel.hidden = false;
      panel.focus();
      announce("Confirmation summary ready.");
    } catch (err) {
      errText.textContent = err.message;
      errBanner.hidden = false;
      panel.hidden = false;
      announce(err.message, true);
    }
  }

  async function performButtonSubmit(isRetry = false) {
    const rep = state.currentReport;
    const conf = state.confirmation;
    if (!rep || !conf) return;
    const key = `${rep.report_id}:${rep.version}:${conf.token}`;
    if (!isRetry || state.pendingSubmitKey !== key || !state.pendingSubmitRequestId) {
      state.pendingSubmitKey = key;
      state.pendingSubmitRequestId = newRequestId();
    }
    errBanner.hidden = true;
    btnSubmit.disabled = true;
    btnRetry.disabled = true;
    try {
      const res = await api.submitButton(
        rep.report_id,
        conf.token,
        rep.version,
        state.pendingSubmitRequestId
      );
      const rc = res.data;
      state.confirmation = null;
      state.pendingSubmitRequestId = null;
      state.pendingSubmitKey = null;
      panel.hidden = true;
      const sid = rep.fields?.sample_id || rc.report_id;
      receiptBanner.textContent = `Submitted sample ${sid} at ${formatIstTimestamp(rc.submitted_at)} (${rc.report_id}, round ${rc.submission_round}).`;
      receiptBanner.hidden = false;
      await onSubmitted(rc.report_id);
      announce("Report submitted.");
    } catch (err) {
      errText.textContent = err.message;
      errBanner.hidden = false;
      btnRetry.hidden = !err.retryable;
      announce(err.message, true);
    } finally {
      btnSubmit.disabled = false;
      btnRetry.disabled = false;
    }
  }

  btnSubmit.addEventListener("click", () => performButtonSubmit(false));
  btnRetry.addEventListener("click", () => performButtonSubmit(true));
  btnCancel.addEventListener("click", () => {
    state.confirmation = null;
    panel.hidden = true;
  });

  btnVoice.addEventListener("click", async () => {
    errBanner.hidden = true;
    try {
      await recorder.start();
      btnVoice.hidden = true;
      btnVoiceStop.hidden = false;
    } catch (err) {
      errText.textContent = err.message;
      errBanner.hidden = false;
    }
  });

  btnVoiceStop.addEventListener("click", async () => {
    const rec = await recorder.stop();
    btnVoiceStop.hidden = true;
    btnVoice.hidden = false;
    if (!rec || !state.currentReport || !state.confirmation) return;
    const fd = new FormData();
    const isWav = rec.blob?.type?.includes("wav") || rec.mimeType?.includes("wav");
    fd.append("audio", rec.blob, isWav ? "confirm.wav" : "confirm.webm");
    fd.append("token", state.confirmation.token);
    fd.append("expected_version", String(state.currentReport.version));
    fd.append("request_id", newRequestId());
    fd.append("confirmation_method", "voice");
    fd.append("language", state.language);
    try {
      const res = await api.submitVoice(state.currentReport.report_id, fd);
      const rc = res.data;
      state.confirmation = null;
      panel.hidden = true;
      receiptBanner.textContent = `Voice submitted ${rc.report_id} (round ${rc.submission_round}). State: ${rc.state}.`;
      receiptBanner.hidden = false;
      await onSubmitted(rc.report_id);
    } catch (err) {
      errText.textContent = err.message;
      errBanner.hidden = false;
      announce(err.message, true);
    }
  });

  return { openConfirmation };
}
