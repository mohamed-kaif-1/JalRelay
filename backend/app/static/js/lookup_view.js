import { newRequestId } from "./api.js";
import { UI_COPY, formatIstTimestamp, sourceLabel } from "./i18n.js";
import { announce, clearChildren, elText, state } from "./state.js";

export function createLookupView(api, recorder) {
  const form = document.getElementById("lookup-form");
  const sampleInput = document.getElementById("lookup-sample-id");
  const reportInput = document.getElementById("lookup-report-id");
  const sourceSelect = document.getElementById("lookup-source");
  const dateInput = document.getElementById("lookup-date");
  const errEl = document.getElementById("lookup-error");
  const replyEl = document.getElementById("lookup-reply-text");
  const matchesEl = document.getElementById("lookup-matches");
  const btnVoice = document.getElementById("btn-lookup-voice");
  const btnStop = document.getElementById("btn-lookup-stop");

  function renderSources() {
    clearChildren(sourceSelect);
    const anyOpt = document.createElement("option");
    anyOpt.value = "";
    anyOpt.textContent = UI_COPY[state.language]?.anySource || "Any water source";
    sourceSelect.appendChild(anyOpt);
    for (const src of state.sources) {
      const opt = document.createElement("option");
      opt.value = src.source_id;
      opt.textContent = sourceLabel(state.sources, src.source_id, state.language);
      sourceSelect.appendChild(opt);
    }
  }

  function renderSingleMatch(rep) {
    const lang = state.language;
    const copy = UI_COPY[lang] || UI_COPY.en;
    const card = document.createElement("div");
    card.className = "well stack-sm";
    const head = document.createElement("div");
    head.className = "meta-strip";
    head.appendChild(
      elText("strong", `${copy.samplePrefix} ${rep.fields.sample_id || copy.unset}`, "sample-hero tabular")
    );
    head.appendChild(
      elText("span", copy.states?.[rep.state] || rep.state, `badge badge--${rep.state}`)
    );
    card.appendChild(head);

    const dl = document.createElement("dl");
    dl.className = "summary-dl";
    const ev = rep.latest_event;
    const rows = [
      [copy.fields?.source_id || "Water source", sourceLabel(state.sources, rep.fields.source_id, lang)],
      ["Updated at", formatIstTimestamp(rep.updated_at)],
      ["Latest actor", ev ? ev.actor_name : rep.owner_id],
    ];
    if (ev?.reason) {
      rows.push(["Outstanding request", ev.reason]);
    }
    for (const [k, v] of rows) {
      dl.appendChild(elText("dt", k));
      dl.appendChild(elText("dd", v, "tabular"));
    }
    card.appendChild(dl);

    const details = document.createElement("details");
    details.className = "tech-details";
    details.appendChild(elText("summary", copy.techDetails));
    details.appendChild(
      elText("p", `Report ${rep.report_id} · Version ${rep.version} · Round ${rep.submission_round}`, "muted-note tabular")
    );
    card.appendChild(details);
    return card;
  }

  function renderResult(result) {
    replyEl.textContent = result.transcript
      ? `Heard: "${result.transcript}". ${result.reply.display_text}`
      : result.reply.display_text;
    clearChildren(matchesEl);
    if (result.kind === "none") {
      matchesEl.appendChild(
        elText("p", "No matching record found in your visible workspace.", "muted-note")
      );
      return;
    }
    if (result.kind === "one") {
      matchesEl.appendChild(renderSingleMatch(result.matches[0]));
      return;
    }
    const hint = elText(
      "p",
      "Multiple reports match. Select a report to inspect its recorded details:",
      "muted-note"
    );
    matchesEl.appendChild(hint);
    for (const rep of result.matches) {
      const wrap = document.createElement("div");
      wrap.className = "stack-sm";
      const copy = UI_COPY[state.language] || UI_COPY.en;
      const stateTxt = copy.states?.[rep.state] || rep.state;
      const btn = elText(
        "button",
        `${copy.samplePrefix} ${rep.fields.sample_id || copy.unset} · ${stateTxt} · ${formatIstTimestamp(rep.updated_at)} (${rep.report_id})`,
        "btn btn--secondary queue-item-btn tabular"
      );
      btn.type = "button";
      btn.addEventListener("click", () => {
        clearChildren(matchesEl);
        matchesEl.appendChild(renderSingleMatch(rep));
      });
      wrap.appendChild(btn);
      matchesEl.appendChild(wrap);
    }
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    errEl.textContent = "";
    const sampleId = sampleInput.value.trim();
    const reportId = reportInput.value.trim();
    if (!sampleId && !reportId) {
      errEl.textContent = "Enter either a Sample ID or a Report ID.";
      sampleInput.focus();
      return;
    }
    try {
      const res = await api.lookupTyped({
        sample_id: sampleId || null,
        report_id: reportId || null,
        source_id: sourceSelect.value || null,
        collected_date: dateInput.value || null,
        language: state.language,
        request_id: newRequestId(),
      });
      renderResult(res.data);
      announce(res.data.reply.display_text);
    } catch (err) {
      errEl.textContent = err.message;
      announce(err.message, true);
    }
  });

  btnVoice.addEventListener("click", async () => {
    errEl.textContent = "";
    try {
      await recorder.start();
      btnVoice.hidden = true;
      btnStop.hidden = false;
    } catch (err) {
      errEl.textContent = err.message;
    }
  });

  btnStop.addEventListener("click", async () => {
    const rec = await recorder.stop();
    btnStop.hidden = true;
    btnVoice.hidden = false;
    if (!rec) return;
    const fd = new FormData();
    const isWav = rec.blob?.type?.includes("wav") || rec.mimeType?.includes("wav");
    fd.append("audio", rec.blob, isWav ? "lookup.wav" : "lookup.webm");
    fd.append("language", state.language);
    fd.append("request_id", newRequestId());
    try {
      const res = await api.lookupVoice(fd);
      renderResult(res.data);
      announce(res.data.reply.display_text);
    } catch (err) {
      errEl.textContent = err.message;
    }
  });

  function updateVoiceCapability() {
    btnVoice.disabled = !(state.capabilities?.transcription || state.capabilities?.stt);
  }

  return { renderSources, updateVoiceCapability };
}
