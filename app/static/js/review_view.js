import { newRequestId } from "./api.js";
import { UI_COPY, formatIstTimestamp, sourceLabel } from "./i18n.js";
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
      const label = `${rep.report_id}, Sample ${rep.fields.sample_id || "unset"}, Round ${rep.submission_round}`;
      btn.appendChild(elText("span", label, "tabular"));
      btn.appendChild(
        elText(
          "span",
          UI_COPY[state.language]?.states?.[rep.state] || rep.state,
          `badge badge--${rep.state}`
        )
      );
      btn.addEventListener("click", () => selectReport(rep.report_id));
      li.appendChild(btn);
      listEl.appendChild(li);
    }
  }

  async function selectReport(reportId) {
    state.selectedReviewId = reportId;
    banner.hidden = true;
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
    emptyEl.hidden = true;
    detailEl.hidden = false;
    clearChildren(dlEl);
    const rows = [
      ["Report ID", `${rep.report_id} (v${rep.version})`],
      ["State", UI_COPY[state.language]?.states?.[rep.state] || rep.state],
      ["Submission round", String(rep.submission_round)],
      ["Sample ID", rep.fields.sample_id || ""],
      ["Source", sourceLabel(state.sources, rep.fields.source_id, state.language)],
      ["Collected at", formatIstTimestamp(rep.fields.collected_at)],
      ["Observed at", formatIstTimestamp(rep.fields.observed_at)],
      ["Appearance", rep.fields.appearance || ""],
    ];
    for (const [k, v] of rows) {
      dlEl.appendChild(elText("dt", k));
      dlEl.appendChild(elText("dd", v, "tabular"));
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
        li.textContent = `${formatIstTimestamp(ev.occurred_at)} · ${ev.actor_name} · ${ev.action} (${ev.previous_state || "none"} to ${ev.new_state}, round ${ev.submission_round})${reasonTxt}`;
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
      banner.className = "banner banner--ok";
      banner.textContent = `Updated report ${res.data.report_id} to state: ${res.data.state}.`;
      banner.hidden = false;
      await onUpdated();
      await selectReport(rep.report_id);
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
