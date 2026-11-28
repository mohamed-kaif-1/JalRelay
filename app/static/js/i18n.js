export const UI_COPY = {
  en: {
    reportTitle: "Volunteer H2S observation",
    lookupTitle: "Status lookup",
    reviewTitle: "Coordinator review queue",
    saveDraft: "Save draft",
    reviewConfirm: "Review and confirm",
    confirmSubmit: "Confirm and submit",
    record: "Record",
    stop: "Stop",
    cancel: "Cancel",
    noKeyVoice: "Voice keys are not configured. Typed entry and confirmation work normally.",
    micDenied: "Microphone access was denied or unavailable. Use typed fields below.",
    affirmations: "Supported voice affirmations: 'yes submit' or 'submit report'.",
    states: {
      draft: "Draft",
      submitted: "Submitted",
      needs_information: "Needs information",
      accepted: "Accepted",
    },
  },
  ta: {
    reportTitle: "தன்னார்வலர் H2S சோதனை பதிவு",
    lookupTitle: "அறிக்கை நிலை தேடல்",
    reviewTitle: "ஒருங்கிணைப்பாளர் மதிப்பாய்வு",
    saveDraft: "வரைவைச் சேமி",
    reviewConfirm: "சரிபார்த்து உறுதிப்படுத்து",
    confirmSubmit: "உறுதிப்படுத்தி சமர்ப்பி",
    record: "பதிவு செய்",
    stop: "நிறுத்து",
    cancel: "ரத்து",
    noKeyVoice: "குரல் சேவை விசை இல்லை. தட்டச்சு மூலம் முழுமையாகச் சமர்ப்பிக்கலாம்.",
    micDenied: "மைக்ரோஃபோன் அனுமதி இல்லை. கீழே தட்டச்சு செய்து பதிவு செய்யவும்.",
    affirmations: "குரல் உறுதிப்படுத்தல்: 'ஆம் சமர்ப்பிக்கவும்' அல்லது 'சமர்ப்பிக்கவும்'.",
    states: {
      draft: "வரைவு",
      submitted: "சமர்ப்பிக்கப்பட்டது",
      needs_information: "விவரம் தேவை",
      accepted: "ஏற்றுக்கொள்ளப்பட்டது",
    },
  },
  tanglish: {
    reportTitle: "Volunteer H2S observation",
    lookupTitle: "Status lookup",
    reviewTitle: "Coordinator review queue",
    saveDraft: "Draft save pannunga",
    reviewConfirm: "Review and confirm",
    confirmSubmit: "Confirm panni submit pannu",
    record: "Record",
    stop: "Stop",
    cancel: "Cancel",
    noKeyVoice: "Voice provider key illa. Typed form moolama complete pannalam.",
    micDenied: "Microphone permission kidaikkala. Keezha typed fields use pannunga.",
    affirmations: "Voice confirmation: 'aama submit pannu' illa 'submit pannunga'.",
    states: {
      draft: "Draft",
      submitted: "Submitted",
      needs_information: "Needs information",
      accepted: "Accepted",
    },
  },
};

export function formatIstTimestamp(isoUtc) {
  if (!isoUtc) return "Not set";
  const date = new Date(isoUtc);
  if (Number.isNaN(date.getTime())) return String(isoUtc);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date);
  const get = (type) => parts.find((p) => p.type === type)?.value || "";
  return `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")} IST`;
}

export function isoToIstDateAndTime(isoUtc) {
  if (!isoUtc) return { date: "", time: "" };
  const d = new Date(isoUtc);
  if (Number.isNaN(d.getTime())) return { date: "", time: "" };
  const ist = new Date(d.getTime() + 330 * 60 * 1000);
  const iso = ist.toISOString();
  return { date: iso.slice(0, 10), time: iso.slice(11, 16) };
}

export function istDateAndTimeToIso(dateStr, timeStr) {
  if (!dateStr || !timeStr) return null;
  const d = new Date(`${dateStr}T${timeStr}:00+05:30`);
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString().replace(".000Z", "Z");
}

export function sourceLabel(sources, sourceId, language) {
  if (!sourceId) return "Not set";
  const found = sources.find((s) => s.source_id === sourceId);
  if (!found) return sourceId;
  return found.display_names?.[language] || found.display_name || sourceId;
}
