"""Key-free server text for confirmation, status, and injected voice tests."""

from typing import Any

from app.contracts import Language, Reply, Report

TEXT = {
    "en": {
        "confirmation_summary": (
            "Source: {source}. Sample ID: {sample}. Test: H₂S observation. "
            "Collected: {collected}. Observed: {observed}. Appearance: {appearance}. "
            "To submit by voice, say {affirmation}."
        ),
        "lookup_none": "No visible report matches.",
        "lookup_multiple": "{count} reports match. Choose a report ID.",
        "lookup_one": "Sample {sample}. Current state: {state}.",
        "event": "Last updated by {actor} at {time}.",
        "reason": "Correction requested: {reason}",
        "turn_applied": "The reported details were saved.",
        "turn_clarify": "Please clarify: {fields}.",
        "turn_cancelled": "No draft changes were made.",
    },
    "ta": {
        "confirmation_summary": (
            "நீர் மூலம்: {source}. மாதிரி எண்: {sample}. சோதனை: H₂S கண்காணிப்பு. "
            "சேகரித்த நேரம்: {collected}. பார்த்த நேரம்: {observed}. தோற்றம்: {appearance}. "
            "குரலில் சமர்ப்பிக்க, {affirmation} என்று சொல்லுங்கள்."
        ),
        "lookup_none": "பொருந்தும் அறிக்கை இல்லை.",
        "lookup_multiple": "{count} அறிக்கைகள் பொருந்துகின்றன. ஓர் அறிக்கை எண்ணைத் தேர்ந்தெடுங்கள்.",
        "lookup_one": "மாதிரி {sample}. தற்போதைய நிலை: {state}.",
        "event": "கடைசியாக {actor}, {time} அன்று புதுப்பித்தார்.",
        "reason": "கோரப்பட்ட திருத்தம்: {reason}",
        "turn_applied": "அறிக்கையின் விவரங்கள் சேமிக்கப்பட்டன.",
        "turn_clarify": "இந்த விவரங்களைத் தெளிவுபடுத்துங்கள்: {fields}.",
        "turn_cancelled": "வரைவில் மாற்றம் செய்யப்படவில்லை.",
    },
    "tanglish": {
        "confirmation_summary": (
            "Source: {source}. Sample ID: {sample}. Test: H₂S observation. "
            "Edutha neram: {collected}. Paartha neram: {observed}. Appearance: {appearance}. "
            "Voice-la submit panna, {affirmation} sollunga."
        ),
        "lookup_none": "Porundhara report edhuvum illai.",
        "lookup_multiple": "{count} reports match aagudhu. Oru report ID-ai select pannunga.",
        "lookup_one": "Sample {sample}. Ippo irukkura nilai: {state}.",
        "event": "Kadaisiya {actor}, {time} nerathula update panninaanga.",
        "reason": "Ketta thirutham: {reason}",
        "turn_applied": "Report details save aayiduchu.",
        "turn_clarify": "Indha details-ai theliva sollunga: {fields}.",
        "turn_cancelled": "Draft-la endha maatramum seyyala.",
    },
}

STATES = {
    "en": {
        "draft": "draft",
        "submitted": "submitted",
        "needs_information": "correction requested",
        "accepted": "accepted for review",
    },
    "ta": {
        "draft": "வரைவு",
        "submitted": "சமர்ப்பிக்கப்பட்டது",
        "needs_information": "திருத்தம் கோரப்பட்டது",
        "accepted": "மதிப்பாய்வுக்கு ஏற்கப்பட்டது",
    },
    "tanglish": {
        "draft": "draft",
        "submitted": "submit aayiduchu",
        "needs_information": "thirutham kettirukkaanga",
        "accepted": "review-ku aethirukkaanga",
    },
}

APPEARANCES = {
    "en": {"blackened": "blackened", "unchanged": "unchanged", "unclear": "unclear"},
    "ta": {"blackened": "கருமையானது", "unchanged": "மாறவில்லை", "unclear": "தெளிவில்லை"},
    "tanglish": {
        "blackened": "karuppaayiduchu",
        "unchanged": "maathram illai",
        "unclear": "theliva illai",
    },
}


class LocalPresenter:
    def render_reply(self, message_key: str, values: dict[str, Any], language: Language) -> Reply:
        messages = TEXT[language]
        text = messages[message_key]
        if message_key == "confirmation_summary":
            report: Report = values["report"]
            fields = report.fields
            timezone = values["local_timezone"]
            text = text.format(
                source=values["source_name"],
                sample=fields.sample_id,
                collected=fields.collected_at.astimezone(timezone).isoformat(timespec="minutes"),
                observed=fields.observed_at.astimezone(timezone).isoformat(timespec="minutes"),
                appearance=APPEARANCES[language][fields.appearance],
                affirmation=values["affirmations"][0],
            )
        elif message_key == "lookup_one":
            report = values["report"]
            text = text.format(
                sample=report.fields.sample_id or report.report_id,
                state=STATES[language][report.state],
            )
            event = report.latest_event
            if event is not None:
                text += " " + messages["event"].format(
                    actor=event.actor_name, time=event.occurred_at.isoformat(timespec="minutes")
                )
            outstanding = values.get("outstanding")
            if outstanding is not None and outstanding.reason:
                text += " " + messages["reason"].format(reason=outstanding.reason)
        elif message_key == "lookup_multiple":
            text = text.format(count=len(values["reports"]))
        elif message_key == "turn_clarify":
            text = text.format(fields=", ".join(values["fields"]))
        return Reply(
            message_key=message_key,
            display_text=text,
            speech_text=text,
            language=language,
            audio_base64=None,
            audio_mime=None,
            speech_status="not_requested",
        )
