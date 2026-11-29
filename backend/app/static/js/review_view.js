import { newRequestId } from "./api.js";
import { UI_COPY, actionLabel, appearanceLabel, formatIstTimestamp, sourceLabel } from "./i18n.js";
import { announce, clearChildren, elText, state } from "./state.js";

export function createReviewView(api, { onUpdated }) {
  const gate = document.getElementById("review-role-gate");
  const grid = document.getElementById("review-grid");
  const listEl = document.getElementById("review-list");
  const emptyEl = document.getElementById("review-empty");
  const detailEl = document.getElementById("review-detail");
  const dlEl = document.getElementById("review-dl");
  const reasonEl = document.getElementById("review-reason");
  const reasonErr = document.getElementById("review-reason-error");
  const btnAccept = document.getElementById("btn-accept-report");
  const btnRequest = document.getElementById("btn-request-info");
  const banner = document.getElementById("review-status-banner");
  const eventsEl = document.getElementById("review-events");

  let selectedData = null;

  function renderQueue() {
    const isCoord = state.activeActor?.role === "coordinator";
    gate.hidden = isCoord;
    grid.hidden = !isCoord;
    if (!isCoord) return;

    clearChildren(listEl);
    const items = state.reports.filter((r) => r.state !== "draft");
    if (items.length === 0) {
      listEl.appendChild(elText("li", "No submitted reports in workspace.", "muted-note"));
      return;
    }
    for (const rep of items) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn--secondary queue-item-btn";
      btn.setAttribute("aria-pressed", String(state.selectedReviewId === rep.report_id));
      const lang = state.language;
      const copy = UI_COPY[lang] || UI_COPY.en;
      const left = document.createElement("span");
      left.className = "stack-sm";
      left.appendChild(
        elText(
          "strong",
          `${copy.samplePrefix} ${rep.fields.sample_id || copy.unset} · ${sourceLabel(state.sources, rep.fields.source_id, lang)}`,
          "tabular"
        )
      );
      left.appendChild(
        elText("span", `${rep.report_id} · Round ${rep.submission_round}`, "muted-note tabular")
      );
      btn.appendChild(left);
      btn.appendChild(
        elText("span", copy.states?.[rep.state] || rep.state, `badge badge--${rep.state}`)
      );
      btn.addEventListener("click", () => selectReport(rep.report_id));
      li.appendChild(btn);
      listEl.appendChild(li);
    }
  }

  async function selectReport(reportId, keepBanner = false) {
    state.selectedReviewId = reportId;
    if (!keepBanner) {
      banner.hidden = true;
    }
    reasonErr.textContent = "";
    reasonEl.removeAttribute("aria-invalid");
    const res = await api.getReport(reportId);
    selectedData = res.data;
    renderQueue();
    renderDetail();
  }

  function renderDetail() {
    if (!selectedData) {
      emptyEl.hidden = false;
      detailEl.hidden = true;
      return;
    }
    const rep = selectedData.report;
    const events = selectedData.events || [];
    const lang = state.language;
    const copy = UI_COPY[lang] || UI_COPY.en;
    emptyEl.hidden = true;
    detailEl.hidden = false;
    clearChildren(dlEl);
    const rows = [
      [copy.fields?.sample_id || "Sample ID", rep.fields.sample_id || copy.unset],
      ["Status", copy.states?.[rep.state] || rep.state],
      [copy.fields?.source_id || "Water source", sourceLabel(state.sources, rep.fields.source_id, lang)],
      [copy.fields?.collected_at || "Collected at", formatIstTimestamp(rep.fields.collected_at)],
      [copy.fields?.observed_at || "Observed at", formatIstTimestamp(rep.fields.observed_at)],
      [copy.fields?.appearance || "Vial appearance", appearanceLabel(rep.fields.appearance, lang)],
    ];
    for (const [k, v] of rows) {
      dlEl.appendChild(elText("dt", k));
      dlEl.appendChild(elText("dd", v, "tabular"));
    }
    const techEl = document.getElementById("review-tech-text");
    if (techEl) {
      techEl.textContent = `Report ${rep.report_id} · Version ${rep.version} · Round ${rep.submission_round}`;
    }

    const canReview = rep.state === "submitted";
    btnAccept.disabled = !canReview;
    btnRequest.disabled = !canReview;
    reasonEl.disabled = !canReview;

    clearChildren(eventsEl);
    if (events.length === 0) {
      eventsEl.appendChild(elText("li", "No review events recorded yet.", "muted-note"));
    } else {
      for (const ev of events) {
        const li = document.createElement("li");
        li.className = "timeline-item";
        const reasonTxt = ev.reason ? ` — Reason: ${ev.reason}` : "";
        const actTxt = actionLabel(ev.action, lang);
        const stateTxt = copy.states?.[ev.new_state] || ev.new_state;
        li.textContent = `${formatIstTimestamp(ev.occurred_at)} · ${ev.actor_name} · ${actTxt} → ${stateTxt} (round ${ev.submission_round})${reasonTxt}`;
        eventsEl.appendChild(li);
      }
    }
  }

  async function submitReview(action) {
    if (!selectedData) return;
    const rep = selectedData.report;
    const reason = reasonEl.value.trim();
    reasonErr.textContent = "";
    reasonEl.removeAttribute("aria-invalid");
    if (action === "request_information" && !reason) {
      reasonErr.textContent = "Enter a reason before requesting information.";
      reasonEl.setAttribute("aria-invalid", "true");
      reasonEl.focus();
      return;
    }
    try {
      const res = await api.reviewReport(
        rep.report_id,
        action,
        action === "request_information" ? reason : null,
        rep.version,
        newRequestId()
      );
      reasonEl.value = "";
      const stateLabel = UI_COPY[state.language]?.states?.[res.data.state] || res.data.state;
      const sid = res.data.fields?.sample_id || res.data.report_id;
      banner.className = "banner banner--ok";
      banner.textContent = `Updated sample ${sid}: ${stateLabel}.`;
      banner.hidden = false;
      await onUpdated();
      await selectReport(rep.report_id, true);
      announce(`Report ${rep.report_id} marked ${res.data.state}`);
    } catch (err) {
      banner.className = "banner banner--error";
      banner.textContent = err.message;
      banner.hidden = false;
      announce(err.message, true);
    }
  }

  btnAccept.addEventListener("click", () => submitReview("accept"));
  btnRequest.addEventListener("click", () => submitReview("request_information"));

  return { renderQueue, renderDetail, clearSelection: () => { selectedData = null; renderDetail(); } };
}
