import { newRequestId } from "./api.js";
import {
  UI_COPY,
  fieldLabel,
  isoToIstDateAndTime,
  istDateAndTimeToIso,
  sourceLabel,
} from "./i18n.js";
import { announce, clearChildren, elText, renderReplyAudio, state } from "./state.js";

export function createReportView(api, recorder, { onOpenConfirm, onReloadReports }) {
  const draftSelect = document.getElementById("draft-select");
  const btnNew = document.getElementById("btn-new-report");
  const btnRecord = document.getElementById("btn-record");
  const btnStop = document.getElementById("btn-stop");
  const btnCancel = document.getElementById("btn-cancel-rec");
  const recBadge = document.getElementById("rec-state-badge");
  const capMsg = document.getElementById("voice-capability-msg");
  const voiceErr = document.getElementById("voice-error-banner");
  const clarifyBox = document.getElementById("clarification-box");
  const clarifyMsg = document.getElementById("clarify-message");
  const clarifyOpts = document.getElementById("clarify-options");
  const transcriptEl = document.getElementById("transcript-text");
  const replyDisplayEl = document.getElementById("reply-display-text");
  const replyAudioEl = document.getElementById("reply-audio");
  const replyFallbackEl = document.getElementById("reply-audio-fallback");

  const form = document.getElementById("report-form");
  const fSource = document.getElementById("field-source");
  const fSample = document.getElementById("field-sample-id");
  const fColDate = document.getElementById("field-collected-date");
  const fColTime = document.getElementById("field-collected-time");
  const fObsDate = document.getElementById("field-observed-date");
  const fObsTime = document.getElementById("field-observed-time");
  const fAppear = document.getElementById("field-appearance");

  const stateBadge = document.getElementById("report-state-badge");
  const sampleHero = document.getElementById("report-sample-hero");
  const metaText = document.getElementById("report-meta-text");
  const missingEl = document.getElementById("missing-summary");
  const conflictBanner = document.getElementById("conflict-banner");
  const conflictMsg = document.getElementById("conflict-message");
  const btnReload = document.getElementById("btn-reload-report");
  const btnSave = document.getElementById("btn-save-draft");
  const btnConfirm = document.getElementById("btn-open-confirm");
  const receiptBanner = document.getElementById("receipt-banner");
  const confirmPanel = document.getElementById("confirm-panel");

  function setFieldError(id, msg) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = msg || "";
    el.classList.toggle("field-msg--error", Boolean(msg));
  }

  function clearErrors() {
    ["err-source", "err-sample-id", "err-collected", "err-observed", "err-appearance"].forEach((id) =>
      setFieldError(id, "")
    );
    [fSource, fSample, fColDate, fColTime, fObsDate, fObsTime, fAppear].forEach((el) =>
      el.removeAttribute("aria-invalid")
    );
    voiceErr.hidden = true;
    voiceErr.textContent = "";
  }

  function invalidateConfirmation() {
    if (state.confirmation || !confirmPanel.hidden) {
      state.confirmation = null;
      state.pendingSubmitRequestId = null;
      state.pendingSubmitKey = null;
      confirmPanel.hidden = true;
    }
  }

  function renderSources() {
    const current = fSource.value;
    clearChildren(fSource);
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = "Select water source";
    fSource.appendChild(blank);
    for (const s of state.sources) {
      const opt = document.createElement("option");
      opt.value = s.source_id;
      opt.textContent = sourceLabel(state.sources, s.source_id, state.language);
      fSource.appendChild(opt);
    }
    if (current) fSource.value = current;
  }

  function renderDraftSelector() {
    clearChildren(draftSelect);
    const visible = state.reports.filter(
      (r) => state.activeActor?.role === "volunteer" || r.state !== "draft"
    );
    if (visible.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No reports available";
      draftSelect.appendChild(opt);
      return;
    }
    for (const rep of visible) {
      const opt = document.createElement("option");
      opt.value = rep.report_id;
      const copy = UI_COPY[state.language] || UI_COPY.en;
      const sid = rep.fields?.sample_id ? `${copy.samplePrefix} ${rep.fields.sample_id}` : copy.unset;
      const stateTxt = copy.states?.[rep.state] || rep.state;
      opt.textContent = `${sid} — ${stateTxt} (${rep.report_id})`;
      draftSelect.appendChild(opt);
    }
    if (state.currentReport) {
      draftSelect.value = state.currentReport.report_id;
    }
  }

  function renderCurrentReport() {
    const rep = state.currentReport;
    const isVolunteer = state.activeActor?.role === "volunteer";
    const editable = Boolean(
      rep && isVolunteer && (rep.state === "draft" || rep.state === "needs_information")
    );
    if (!rep) {
      if (sampleHero) sampleHero.textContent = "—";
      metaText.textContent = "No active draft";
      btnConfirm.disabled = true;
      btnSave.disabled = true;
      return;
    }
    const copy = UI_COPY[state.language] || UI_COPY.en;
    stateBadge.className = `badge badge--${rep.state}`;
    stateBadge.textContent = copy.states?.[rep.state] || rep.state;
    if (sampleHero) {
      sampleHero.textContent = rep.fields.sample_id
        ? `${copy.samplePrefix} ${rep.fields.sample_id}`
        : `${copy.samplePrefix}: ${copy.unset}`;
    }
    metaText.textContent = `Report ${rep.report_id} · Version ${rep.version} · Round ${rep.submission_round}`;
    const missingNames = rep.missing_fields.map((k) => fieldLabel(k, state.language));
    missingEl.textContent =
      missingNames.length > 0
        ? `${copy.missingPrefix}: ${missingNames.join(", ")}`
        : copy.readyConfirm;

    fSource.value = rep.fields.source_id || "";
    fSample.value = rep.fields.sample_id || "";
    const col = isoToIstDateAndTime(rep.fields.collected_at);
    const obs = isoToIstDateAndTime(rep.fields.observed_at);
    fColDate.value = col.date;
    fColTime.value = col.time;
    fObsDate.value = obs.date;
    fObsTime.value = obs.time;
    fAppear.value = rep.fields.appearance || "";

    [fSource, fSample, fColDate, fColTime, fObsDate, fObsTime, fAppear].forEach((el) => {
      el.disabled = !editable;
    });
    btnSave.disabled = !editable;
    btnConfirm.disabled = !(editable && rep.missing_fields.length === 0);
    updateVoiceControls();
  }

  function updateVoiceControls() {
    const canVoice = Boolean(state.capabilities?.stt && state.capabilities?.extraction);
    const isVol = state.activeActor?.role === "volunteer";
    const editable = Boolean(
      state.currentReport &&
        isVol &&
        (state.currentReport.state === "draft" || state.currentReport.state === "needs_information")
    );
    const isRec = recorder.isRecording();
    btnRecord.disabled = !canVoice || !editable || isRec;
    btnStop.disabled = !isRec;
    btnCancel.disabled = !isRec;
    if (!canVoice) {
      capMsg.textContent = UI_COPY[state.language].noKeyVoice;
    } else if (!isVol) {
      capMsg.textContent = "Switch actor to a Volunteer to record or edit observations.";
    } else {
      capMsg.textContent = "Record up to 25 seconds in Tamil, English, or Tanglish.";
    }
  }

  function showClarifications(issues) {
    clearChildren(clarifyOpts);
    if (!issues || issues.length === 0) {
      clarifyBox.hidden = true;
      return;
    }
    clarifyMsg.textContent = issues.map((i) => i.message).join(" ");
    const hasAmbigSource = issues.some((i) => i.field === "source_id");
    if (hasAmbigSource) {
      for (const src of state.sources.filter((s) => s.aliases.includes("school tap"))) {
        const b = elText(
          "button",
          sourceLabel(state.sources, src.source_id, state.language),
          "btn btn--secondary"
        );
        b.type = "button";
        b.addEventListener("click", async () => {
          fSource.value = src.source_id;
          await saveTypedDraft();
        });
        clarifyOpts.appendChild(b);
      }
    }
    clarifyBox.hidden = false;
  }

  async function reloadAuthoritative(reportId) {
    const res = await api.getReport(reportId);
    state.currentReport = res.data.report;
    state.currentEvents = res.data.events || [];
    invalidateConfirmation();
    renderDraftSelector();
    renderCurrentReport();
  }

  async function saveTypedDraft() {
    if (!state.currentReport) return;
    clearErrors();
    conflictBanner.hidden = true;
    invalidateConfirmation();
    const fields = {
      source_id: fSource.value || null,
      sample_id: fSample.value.trim() || null,
      collected_at: istDateAndTimeToIso(fColDate.value, fColTime.value),
      observed_at: istDateAndTimeToIso(fObsDate.value, fObsTime.value),
      appearance: fAppear.value || null,
    };
    btnSave.disabled = true;
    try {
      const res = await api.patchReport(
        state.currentReport.report_id,
        state.currentReport.version,
        fields,
        newRequestId()
      );
      state.currentReport = res.data;
      await onReloadReports();
      renderCurrentReport();
      announce(`Saved draft version ${state.currentReport.version}`);
    } catch (err) {
      if (err.code === "STALE_VERSION") {
        conflictMsg.textContent = `${err.message} Reloaded latest server state.`;
        conflictBanner.hidden = false;
        await reloadAuthoritative(state.currentReport.report_id);
        announce("Draft reloaded after version conflict.", true);
      } else if (err.code === "VALIDATION_ERROR") {
        const fe = err.fieldErrors || {};
        if (fe.source_id) { setFieldError("err-source", fe.source_id); fSource.setAttribute("aria-invalid", "true"); }
        if (fe.sample_id) { setFieldError("err-sample-id", fe.sample_id); fSample.setAttribute("aria-invalid", "true"); }
        if (fe.collected_at) { setFieldError("err-collected", fe.collected_at); fColDate.setAttribute("aria-invalid", "true"); }
        if (fe.observed_at) { setFieldError("err-observed", fe.observed_at); fObsDate.setAttribute("aria-invalid", "true"); }
        if (fe.appearance) { setFieldError("err-appearance", fe.appearance); fAppear.setAttribute("aria-invalid", "true"); }
        announce("Validation error in draft fields.", true);
      } else {
        voiceErr.textContent = err.message;
        voiceErr.hidden = false;
      }
    } finally {
      btnSave.disabled = false;
      renderCurrentReport();
    }
  }

  async function uploadVoiceBlob(blob, mimeType) {
    if (!state.currentReport) return;
    clearErrors();
    invalidateConfirmation();
    const ctrl = new AbortController();
    state.inFlightAbort = ctrl;
    recBadge.textContent = "Processing...";
    const fd = new FormData();
    fd.append("audio", blob, "turn.webm");
    fd.append("language", state.language);
    fd.append("expected_version", String(state.currentReport.version));
    fd.append("request_id", newRequestId());
    try {
      const res = await api.sendVoiceTurn(state.currentReport.report_id, fd, ctrl.signal);
      const turn = res.data;
      transcriptEl.textContent = turn.transcript || "(empty transcript)";
      replyDisplayEl.textContent = turn.reply.display_text;
      renderReplyAudio(replyAudioEl, replyFallbackEl, turn.reply);
      state.currentReport = turn.report;
      showClarifications(turn.issues);
      await onReloadReports();
      renderCurrentReport();
      announce(turn.reply.display_text);
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.code === "STALE_VERSION") {
        conflictMsg.textContent = `${err.message} Reloaded latest server state.`;
        conflictBanner.hidden = false;
        await reloadAuthoritative(state.currentReport.report_id);
      } else {
        voiceErr.textContent = err.message;
        voiceErr.hidden = false;
        announce(err.message, true);
      }
    } finally {
      state.inFlightAbort = null;
      recBadge.textContent = "Idle (00:00 / 00:25)";
      updateVoiceControls();
    }
  }

  [fSource, fSample, fColDate, fColTime, fObsDate, fObsTime, fAppear].forEach((el) => {
    el.addEventListener("input", invalidateConfirmation);
    el.addEventListener("change", invalidateConfirmation);
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    await saveTypedDraft();
  });

  draftSelect.addEventListener("change", async () => {
    if (draftSelect.value) {
      receiptBanner.hidden = true;
      conflictBanner.hidden = true;
      await reloadAuthoritative(draftSelect.value);
    }
  });

  btnNew.addEventListener("click", async () => {
    receiptBanner.hidden = true;
    conflictBanner.hidden = true;
    const res = await api.createReport(state.language, newRequestId());
    state.currentReport = res.data;
    invalidateConfirmation();
    await onReloadReports();
    renderCurrentReport();
    announce(`Created draft ${state.currentReport.report_id}`);
  });

  btnReload.addEventListener("click", async () => {
    if (state.currentReport) {
      conflictBanner.hidden = true;
      await reloadAuthoritative(state.currentReport.report_id);
    }
  });

  btnConfirm.addEventListener("click", () => onOpenConfirm());

  btnRecord.addEventListener("click", async () => {
    clearErrors();
    try {
      await recorder.start();
      updateVoiceControls();
      announce("Recording started");
    } catch (err) {
      voiceErr.textContent =
        err.message === "MIC_UNSUPPORTED" || err.name === "NotAllowedError"
          ? UI_COPY[state.language].micDenied
          : err.message;
      voiceErr.hidden = false;
      updateVoiceControls();
      fSource.focus();
    }
  });

  btnStop.addEventListener("click", async () => {
    try {
      const rec = await recorder.stop();
      updateVoiceControls();
      if (rec) await uploadVoiceBlob(rec.blob, rec.mimeType);
    } catch (err) {
      voiceErr.textContent = err.message;
      voiceErr.hidden = false;
      updateVoiceControls();
    }
  });

  btnCancel.addEventListener("click", () => {
    recorder.cancel();
    updateVoiceControls();
    announce("Recording cancelled");
  });

  window.__jalrelayTestUploadTurn = () =>
    uploadVoiceBlob(new Blob(["mock-audio"], { type: "audio/webm" }), "audio/webm");

  return { renderSources, renderDraftSelector, renderCurrentReport, updateVoiceControls, invalidateConfirmation };
}
