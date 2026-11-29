import { newRequestId } from "./api.js";
import { renderDraftOptions, syncDraftDisplay } from "./draft_labels.js";
import { UI_COPY, fieldLabel, isoToIstDateAndTime, istDateAndTimeToIso, sourceLabel } from "./i18n.js";
import { announce, clearChildren, elText, renderReplyAudio, state } from "./state.js";
import { createWaveformController } from "./waveform.js";

const COMPLETENESS_FIELDS = ["source_id", "sample_id", "collected_at", "observed_at", "appearance"];
const $ = (id) => document.getElementById(id);

export function createReportView(api, recorder, { onOpenConfirm, onReloadReports }) {
  const [draftSelect, btnNew, btnRecord, btnStop, btnCancel, recActions, recBadge, recBadgeText] =
    ["draft-select", "btn-new-report", "btn-record", "btn-stop", "btn-cancel-rec", "rec-active-actions", "rec-state-badge", "rec-state-text"].map($);
  const [capMsg, voiceErr, clarifyBox, clarifyMsg, clarifyOpts, turnResultBox, transcriptEl, replyDisplayEl, replyAudioEl, replyFallbackEl] =
    ["voice-capability-msg", "voice-error-banner", "clarification-box", "clarify-message", "clarify-options", "voice-turn-result", "transcript-text", "reply-display-text", "reply-audio", "reply-audio-fallback"].map($);
  const [form, fSource, fSample, fColDate, fColTime, fObsDate, fObsTime, fAppear] =
    ["report-form", "field-source", "field-sample-id", "field-collected-date", "field-collected-time", "field-observed-date", "field-observed-time", "field-appearance"].map($);
  const [stateBadge, sampleHero, coordBanner, metaText, missingEl, conflictBanner, conflictMsg, btnReload, btnSave, btnConfirm, receiptBanner, confirmPanel] =
    ["report-state-badge", "report-sample-hero", "coordinator-request-banner", "report-meta-text", "missing-summary", "conflict-banner", "conflict-message", "btn-reload-report", "btn-save-draft", "btn-open-confirm", "receipt-banner", "confirm-panel"].map($);
  const voiceDock = document.querySelector(".voice-dock");
  const [completenessBar, appearSeg, promptChips] = ["completeness-bar", "appearance-segmented", "voice-prompt-chips"].map($);
  const waveform = createWaveformController($("voice-waveform"));
  const hitTimers = new Map();
  const fieldInputs = [fSource, fSample, fColDate, fColTime, fObsDate, fObsTime, fAppear];

  function updateCompletenessBar(rep) {
    if (!completenessBar) return;
    const filled = rep?.fields ? COMPLETENESS_FIELDS.filter((k) => Boolean(rep.fields[k])).length : 0;
    completenessBar.querySelectorAll(".completeness-seg").forEach((seg, idx) => {
      const on = idx < filled;
      seg.classList.toggle("is-filled", on);
      seg.classList.toggle("completeness-seg--filled", on);
      seg.dataset.filled = String(on);
    });
    completenessBar.setAttribute("aria-valuenow", String(filled));
    const compLabel = $("completeness-label");
    if (compLabel) compLabel.textContent = `${filled}/5`;
  }

  function syncAppearanceSegmented(val, editable) {
    if (!appearSeg) return;
    appearSeg.querySelectorAll(".seg-btn").forEach((btn) => {
      const btnVal = btn.dataset.value ?? btn.getAttribute("value") ?? "";
      const active = Boolean(val) && btnVal === val;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
      btn.disabled = !editable;
    });
  }

  function flashVoiceHits(prevFields, nextFields, updatedFields) {
    if (!nextFields) return;
    const updatedSet = new Set(Array.isArray(updatedFields) ? updatedFields : []);
    const fieldMap = {
      source_id: [fSource], sample_id: [fSample],
      collected_at: [fColDate, fColTime], observed_at: [fObsDate, fObsTime], appearance: [fAppear],
    };
    for (const [k, els] of Object.entries(fieldMap)) {
      if (!nextFields[k] || (nextFields[k] === prevFields?.[k] && !updatedSet.has(k))) continue;
      for (const el of els) {
        if (!el) continue;
        el.classList.add("input--voice-hit");
        if (hitTimers.has(el)) window.clearTimeout(hitTimers.get(el));
        hitTimers.set(el, window.setTimeout(() => { el.classList.remove("input--voice-hit"); hitTimers.delete(el); }, 1800));
      }
    }
  }

  function setFieldError(id, msg) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = msg || "";
    el.classList.toggle("field-msg--error", Boolean(msg));
  }

  function clearErrors() {
    ["err-source", "err-sample-id", "err-collected", "err-observed", "err-appearance"].forEach((id) => setFieldError(id, ""));
    fieldInputs.forEach((el) => el.removeAttribute("aria-invalid"));
    voiceErr.hidden = true;
    voiceErr.textContent = "";
  }

  function setVoiceError(msg) {
    voiceErr.textContent = msg;
    voiceErr.hidden = false;
  }

  async function handleConflict(err) {
    conflictMsg.textContent = `${err.message} Reloaded latest server state.`;
    conflictBanner.hidden = false;
    await reloadAuthoritative(state.currentReport.report_id);
    announce("Draft reloaded after version conflict.", true);
  }

  function invalidateConfirmation() {
    if (state.confirmation || !confirmPanel.hidden) {
      state.confirmation = null;
      state.pendingSubmitRequestId = null;
      state.pendingSubmitKey = null;
      confirmPanel.hidden = true;
    }
  }

  function addOption(select, value, text) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = text;
    select.appendChild(opt);
  }

  function renderSources() {
    const current = fSource.value;
    clearChildren(fSource);
    addOption(fSource, "", "Select water source");
    for (const s of state.sources) addOption(fSource, s.source_id, sourceLabel(state.sources, s.source_id, state.language));
    if (current) fSource.value = current;
  }

  function renderDraftSelector() {
    const visible = state.reports.filter((r) => state.activeActor?.role === "volunteer" || r.state !== "draft");
    const copy = UI_COPY[state.language] || UI_COPY.en;
    renderDraftOptions(draftSelect, visible, state.currentReport, copy, addOption);
  }

  function renderCurrentReport() {
    const rep = state.currentReport;
    const isVolunteer = state.activeActor?.role === "volunteer";
    const editable = Boolean(
      rep && isVolunteer && (rep.state === "draft" || rep.state === "needs_information")
    );
    if (!rep) {
      if (sampleHero) sampleHero.textContent = "—";
      if (coordBanner) coordBanner.hidden = true;
      metaText.textContent = "No active draft";
      btnConfirm.disabled = true;
      btnSave.disabled = true;
      updateCompletenessBar(null);
      syncAppearanceSegmented("", false);
      updateVoiceControls();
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
    if (coordBanner) {
      const reason = rep.latest_event?.reason;
      coordBanner.hidden = !(rep.state === "needs_information" && reason);
      if (!coordBanner.hidden) coordBanner.textContent = `${copy.coordinatorRequest}: ${reason}`;
    }
    metaText.textContent = `Report ${rep.report_id} · Version ${rep.version} · Round ${rep.submission_round}`;
    const missingNames = rep.missing_fields.map((k) => fieldLabel(k, state.language));
    missingEl.textContent = missingNames.length > 0 ? `${copy.missingPrefix}: ${missingNames.join(", ")}` : copy.readyConfirm;
    fSource.value = rep.fields.source_id || "";
    fSample.value = rep.fields.sample_id || "";
    const col = isoToIstDateAndTime(rep.fields.collected_at);
    const obs = isoToIstDateAndTime(rep.fields.observed_at);
    [fColDate.value, fColTime.value, fObsDate.value, fObsTime.value] = [col.date, col.time, obs.date, obs.time];
    fAppear.value = rep.fields.appearance || "";
    fieldInputs.forEach((el) => { el.disabled = !editable; });
    btnSave.disabled = !editable;
    btnConfirm.disabled = !(editable && rep.missing_fields.length === 0);
    updateCompletenessBar(rep);
    syncAppearanceSegmented(fAppear.value, editable);
    updateVoiceControls();
  }

  function updateVoiceControls() {
    const canVoice = Boolean(
      (state.capabilities?.transcription || state.capabilities?.stt) &&
      state.capabilities?.extraction
    );
    const isVol = state.activeActor?.role === "volunteer";
    const editable = Boolean(
      state.currentReport && isVol &&
      (state.currentReport.state === "draft" || state.currentReport.state === "needs_information")
    );
    const isRec = recorder.isRecording();
    const isBusy = Boolean(state.inFlightAbort);
    btnRecord.disabled = !canVoice || !editable || isRec || isBusy;
    btnRecord.classList.toggle("is-recording", isRec);
    if (voiceDock) voiceDock.classList.toggle("is-recording", isRec);
    btnStop.disabled = !isRec;
    btnCancel.disabled = !isRec;
    btnStop.hidden = !isRec;
    btnCancel.hidden = !isRec;
    if (recActions) recActions.hidden = !isRec;
    recBadge.classList.toggle("badge--recording", isRec);
    if (isRec) {
      waveform.setMode("recording");
      waveform.updateFromAnalyser(recorder.getAnalyser?.());
    } else {
      waveform.setMode(isBusy ? "processing" : "idle");
      if (!isBusy) waveform.updateFromAnalyser(null);
    }
    capMsg.textContent = !canVoice
      ? UI_COPY[state.language].noKeyVoice
      : !isVol
        ? "Switch actor to a Volunteer to record or edit observations."
        : "Speak up to 25 seconds in Tamil, English, or Tanglish.";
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
        const b = elText("button", sourceLabel(state.sources, src.source_id, state.language), "btn btn--secondary");
        b.type = "button";
        b.addEventListener("click", async () => { fSource.value = src.source_id; await saveTypedDraft(); });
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
      const res = await api.patchReport(state.currentReport.report_id, state.currentReport.version, fields, newRequestId());
      state.currentReport = res.data;
      await onReloadReports();
      renderCurrentReport();
      announce(`Saved draft version ${state.currentReport.version}`);
    } catch (err) {
      if (err.code === "STALE_VERSION") {
        await handleConflict(err);
      } else if (err.code === "VALIDATION_ERROR") {
        const fe = err.fieldErrors || {};
        const map = [["source_id", "err-source", fSource], ["sample_id", "err-sample-id", fSample], ["collected_at", "err-collected", fColDate], ["observed_at", "err-observed", fObsDate], ["appearance", "err-appearance", fAppear]];
        for (const [k, errId, el] of map) {
          if (fe[k]) { setFieldError(errId, fe[k]); el.setAttribute("aria-invalid", "true"); }
        }
        announce("Validation error in draft fields.", true);
      } else { setVoiceError(err.message); }
    } finally {
      btnSave.disabled = false;
      renderCurrentReport();
    }
  }

  async function uploadVoiceBlob(blob, mimeType) {
    if (!state.currentReport || state.inFlightAbort) return;
    clearErrors();
    invalidateConfirmation();
    const prevFields = { ...(state.currentReport.fields || {}) };
    const ctrl = new AbortController();
    state.inFlightAbort = ctrl;
    waveform.setMode("processing");
    if (recBadgeText) recBadgeText.textContent = "Processing…";
    updateVoiceControls();
    const fd = new FormData();
    const isWav = blob?.type?.includes("wav") || mimeType?.includes("wav");
    fd.append("audio", blob, isWav ? "turn.wav" : "turn.webm");
    fd.append("language", state.language);
    fd.append("expected_version", String(state.currentReport.version));
    fd.append("request_id", newRequestId());
    try {
      const res = await api.sendVoiceTurn(state.currentReport.report_id, fd, ctrl.signal);
      const turn = res.data;
      transcriptEl.textContent = turn.transcript || "(empty transcript)";
      replyDisplayEl.textContent = turn.reply.display_text;
      renderReplyAudio(replyAudioEl, replyFallbackEl, turn.reply);
      if (turnResultBox) turnResultBox.hidden = false;
      state.currentReport = turn.report;
      showClarifications(turn.issues);
      await onReloadReports();
      renderCurrentReport();
      flashVoiceHits(prevFields, turn.report?.fields, turn.updated_fields);
      announce(turn.reply.display_text);
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.code === "STALE_VERSION") {
        await handleConflict(err);
      } else {
        setVoiceError(err.message);
        announce(err.message, true);
      }
    } finally {
      state.inFlightAbort = null;
      if (recBadgeText) recBadgeText.textContent = "Idle · 00:00 / 00:25";
      updateVoiceControls();
    }
  }

  fieldInputs.forEach((el) => {
    el.addEventListener("input", invalidateConfirmation);
    el.addEventListener("change", invalidateConfirmation);
  });

  fAppear.addEventListener("change", () => syncAppearanceSegmented(fAppear.value, !fAppear.disabled));
  if (appearSeg) {
    appearSeg.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".seg-btn");
      if (!btn || btn.disabled || fAppear.disabled) return;
      fAppear.value = btn.dataset.value ?? btn.getAttribute("value") ?? "";
      fAppear.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }
  if (promptChips) {
    promptChips.addEventListener("click", (ev) => {
      const chip = ev.target.closest("button, [data-prompt]");
      if (!chip) return;
      const hint = (chip.dataset.prompt || chip.textContent || "").trim();
      if (!hint) return;
      announce(`Example: ${hint}`);
      if (!btnRecord.disabled) btnRecord.focus();
    });
  }

  form.addEventListener("submit", async (ev) => { ev.preventDefault(); await saveTypedDraft(); });
  draftSelect.addEventListener("change", async () => {
    syncDraftDisplay(draftSelect, null);
    if (!draftSelect.value) return;
    receiptBanner.hidden = true;
    conflictBanner.hidden = true;
    await reloadAuthoritative(draftSelect.value);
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
    if (!state.currentReport) return;
    conflictBanner.hidden = true;
    await reloadAuthoritative(state.currentReport.report_id);
  });
  btnConfirm.addEventListener("click", () => onOpenConfirm());
  btnRecord.addEventListener("click", async () => {
    clearErrors();
    try {
      await recorder.start();
      updateVoiceControls();
      announce("Recording started");
    } catch (err) {
      recorder.cancel();
      setVoiceError(err.message === "MIC_UNSUPPORTED" || err.name === "NotAllowedError" ? UI_COPY[state.language].micDenied : err.message);
      updateVoiceControls();
      fSource.focus();
    }
  });
  btnStop.addEventListener("click", async () => {
    try {
      const rec = await recorder.stop();
      updateVoiceControls();
      if (rec?.blob) await uploadVoiceBlob(rec.blob, rec.mimeType);
    } catch (err) {
      recorder.cancel();
      setVoiceError(err.message);
      updateVoiceControls();
    }
  });
  btnCancel.addEventListener("click", () => {
    recorder.cancel();
    updateVoiceControls();
    announce("Recording cancelled");
  });

  const DUMMY_WAV = new Uint8Array([82,73,70,70,36,0,0,0,87,65,86,69,102,109,116,32,16,0,0,0,1,0,1,0,64,31,0,0,128,62,0,0,2,0,16,0,100,97,116,97,0,0,0,0]);
  window.__jalrelayTestUploadTurn = () =>
    uploadVoiceBlob(new Blob([DUMMY_WAV], { type: "audio/wav" }), "audio/wav");

  return { renderSources, renderDraftSelector, renderCurrentReport, updateVoiceControls, invalidateConfirmation };
}
