"""Multilingual reply presenter using canonical identifiers and Asia/Kolkata dates."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:
    from app.contracts import Language, Reply  # type: ignore[import-not-found]
except ImportError:
    from tests.support.provisional_contracts import Language, Reply

IST_ZONE = ZoneInfo("Asia/Kolkata")
LOCALES_DIR = Path(__file__).resolve().parent / "locales"

_FIELD_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "source_id": "water source",
        "sample_id": "sample ID",
        "collected_at": "collection time",
        "observed_at": "observation time",
        "appearance": "vial appearance",
    },
    "ta": {
        "source_id": "குடிநீர் இடம்",
        "sample_id": "sample எண்",
        "collected_at": "எடுத்த நேரம்",
        "observed_at": "பார்த்த நேரம்",
        "appearance": "நிறத் தோற்றம்",
    },
    "tanglish": {
        "source_id": "water source",
        "sample_id": "sample ID",
        "collected_at": "collection time",
        "observed_at": "observation time",
        "appearance": "vial appearance",
    },
}


def format_ist(iso_ts: str | None) -> str:
    if not iso_ts:
        return "not set"
    try:
        dt = datetime.fromisoformat(str(iso_ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return str(iso_ts)
        return dt.astimezone(IST_ZONE).strftime("%Y-%m-%d %H:%M IST")
    except ValueError:
        return str(iso_ts)


def _safe_str(val: Any, fallback: str = "not set") -> str:
    if val is None or val == "":
        return fallback
    return str(val)


class JalRelayPresenter:
    """Authored multilingual message renderer matching D1 Presenter protocol."""

    def __init__(self, locales_dir: Path | None = None) -> None:
        base = locales_dir or LOCALES_DIR
        self._catalog: dict[str, dict[str, dict[str, str]]] = {}
        for lang in ("en", "ta", "tanglish"):
            path = base / f"{lang}.json"
            self._catalog[lang] = json.loads(path.read_text(encoding="utf-8"))

    def render_reply(
        self, message_key: str, values: dict[str, Any], language: Language
    ) -> Reply:
        lang: Language = language if language in self._catalog else "en"
        templates = self._catalog[lang]
        entry = templates.get(message_key) or self._catalog["en"].get(
            message_key, {"display": "{reason}", "speech": "{reason}"}
        )
        ctx = self._normalize_values(values, lang)
        display_text = entry["display"].format_map(_SafeDict(ctx))
        speech_text = entry["speech"].format_map(_SafeDict(ctx))
        return Reply(
            message_key=message_key,
            display_text=display_text,
            speech_text=speech_text,
            language=lang,
            audio_base64=None,
            audio_mime=None,
            speech_status="not_requested",
        )

    @staticmethod
    def _normalize_values(values: dict[str, Any], lang: Language) -> dict[str, str]:
        labels = _FIELD_LABELS[lang]
        missing = values.get("missing") or []
        missing_list = ", ".join(labels.get(str(m), str(m)) for m in missing) or "none"
        candidates = values.get("candidates") or []
        candidates_list = ", ".join(str(c) for c in candidates) or "none"
        raw_field = str(values.get("field") or "")
        return {
            "report_id": _safe_str(values.get("report_id"), "unknown"),
            "sample_id": _safe_str(values.get("sample_id"), "unset"),
            "source_name": _safe_str(values.get("source_name"), "unset source"),
            "collected_at": format_ist(values.get("collected_at")),
            "observed_at": format_ist(values.get("observed_at")),
            "updated_at": format_ist(values.get("updated_at")),
            "occurred_at": format_ist(values.get("occurred_at")),
            "appearance": _safe_str(values.get("appearance"), "unset"),
            "state": _safe_str(values.get("state"), "unknown"),
            "actor_name": _safe_str(values.get("actor_name"), "coordinator"),
            "submission_round": _safe_str(values.get("submission_round"), "0"),
            "reason": _safe_str(values.get("reason"), "none provided"),
            "query": _safe_str(values.get("query"), ""),
            "count": _safe_str(values.get("count"), "0"),
            "missing_list": missing_list,
            "candidates_list": candidates_list,
            "field_label": _safe_str(values.get("field_label") or labels.get(raw_field), raw_field),
            "new_value": _safe_str(values.get("new_value"), ""),
        }


class _SafeDict(dict[str, str]):
    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"
