import { clearChildren } from "./state.js";

function extractDraftToken(reportId) {
  return String(reportId || "").replace(/^rep-/, "");
}

export function buildShortDraftLabels(visible, copy) {
  const sampleCounts = new Map();
  for (const rep of visible) {
    const sid = rep.fields?.sample_id || "";
    if (sid) sampleCounts.set(sid, (sampleCounts.get(sid) || 0) + 1);
  }
  const labels = new Map();
  const needsToken = [];
  for (const rep of visible) {
    const sid = rep.fields?.sample_id || "";
    if (sid && (sampleCounts.get(sid) || 0) === 1) {
      labels.set(rep.report_id, `${copy.samplePrefix} ${sid}`);
    } else {
      needsToken.push(rep);
    }
  }
  let len = 4;
  let remaining = needsToken;
  while (remaining.length > 0 && len <= 24) {
    const buckets = new Map();
    for (const rep of remaining) {
      const sid = rep.fields?.sample_id || "";
      const prefix = sid ? `${copy.samplePrefix} ${sid}` : (copy.states?.draft || "Draft");
      const token = extractDraftToken(rep.report_id).slice(0, len);
      const candidate = `${prefix} · ${token}`;
      if (!buckets.has(candidate)) buckets.set(candidate, []);
      buckets.get(candidate).push(rep);
    }
    const nextRemaining = [];
    for (const [candidate, group] of buckets.entries()) {
      if (group.length === 1) labels.set(group[0].report_id, candidate);
      else nextRemaining.push(...group);
    }
    remaining = nextRemaining;
    len += 2;
  }
  for (const rep of remaining) {
    const sid = rep.fields?.sample_id || "";
    const prefix = sid ? `${copy.samplePrefix} ${sid}` : (copy.states?.draft || "Draft");
    labels.set(rep.report_id, `${prefix} · ${extractDraftToken(rep.report_id)}`);
  }
  return labels;
}

export function syncDraftDisplay(draftSelect, shortLabels) {
  const shortEl = document.getElementById("draft-short-label");
  if (!shortEl || !draftSelect) return;
  const selectedOpt = draftSelect.options[draftSelect.selectedIndex];
  const shortText =
    shortLabels?.get(draftSelect.value) ||
    selectedOpt?.dataset?.shortLabel ||
    selectedOpt?.textContent ||
    "Draft";
  shortEl.textContent = shortText;
  draftSelect.setAttribute("aria-label", `Active draft: ${selectedOpt?.textContent || shortText}`);
}

export function renderDraftOptions(draftSelect, visible, currentReport, copy, addOption) {
  clearChildren(draftSelect);
  if (visible.length === 0) {
    addOption(draftSelect, "", "No reports available");
    syncDraftDisplay(draftSelect, null);
    return;
  }
  const shortLabels = buildShortDraftLabels(visible, copy);
  for (const rep of visible) {
    const sid = rep.fields?.sample_id ? `${copy.samplePrefix} ${rep.fields.sample_id}` : copy.unset;
    const opt = document.createElement("option");
    opt.value = rep.report_id;
    opt.textContent = `${sid} — ${copy.states?.[rep.state] || rep.state} (${rep.report_id})`;
    opt.dataset.shortLabel = shortLabels.get(rep.report_id) || sid;
    draftSelect.appendChild(opt);
  }
  if (currentReport) draftSelect.value = currentReport.report_id;
  syncDraftDisplay(draftSelect, shortLabels);
}
