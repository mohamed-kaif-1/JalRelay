"""Stateful provisional mock store for D2 mock_app (PRE-D1-0).

Simulates server-owned validation, versioning, confirmations, idempotency,
and seeded synthetic fixtures without replacing D1's authoritative SQLite domain.
"""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from tests.support.fixtures import (
    MOCK_CSRF_TOKEN,
    SEED_ACTORS,
    SEED_SOURCES,
    initial_reports,
)

VOICE_AFFIRMATIONS = {
    "yes submit",
    "submit report",
    "ஆம் சமர்ப்பிக்கவும்",
    "சமர்ப்பிக்கவும்",
    "aama submit pannu",
    "submit pannunga",
}


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_affirmation(text: str) -> str:
    cleaned = " ".join(text.strip().lower().split())
    return re.sub(r"[.!?,।]+$", "", cleaned).strip()


def compute_missing_fields(fields: dict[str, Any]) -> list[str]:
    required = ("source_id", "sample_id", "collected_at", "observed_at", "appearance")
    return [k for k in required if not fields.get(k)]


def payload_digest(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def build_reply(
    key: str,
    language: str,
    display_text: str,
    speech_text: str | None = None,
    tts_fail: bool = False,
) -> dict[str, Any]:
    if tts_fail:
        return {
            "message_key": key,
            "display_text": display_text,
            "speech_text": speech_text or display_text,
            "language": language,
            "audio_base64": None,
            "audio_mime": None,
            "speech_status": "unavailable",
        }
    return {
        "message_key": key,
        "display_text": display_text,
        "speech_text": speech_text or display_text,
        "language": language,
        "audio_base64": "SUQzAwAAAAAA",
        "audio_mime": "audio/mpeg",
        "speech_status": "ready",
    }


class MockStore:
    def __init__(self, *, no_key: bool = False) -> None:
        self.reset(no_key=no_key)

    def reset(self, *, no_key: bool = False) -> None:
        self.no_key = no_key
        self.actors = deepcopy(SEED_ACTORS)
        self.active_actor_id = "vol_ananya"
        self.csrf_token = MOCK_CSRF_TOKEN
        self.sources = deepcopy(SEED_SOURCES)
        self.reports: dict[str, dict[str, Any]] = initial_reports()
        self.confirmations: dict[str, dict[str, Any]] = {}
        self.receipts: dict[tuple[str, int], dict[str, Any]] = {}
        self.idempotency: dict[tuple[str, str, str], tuple[str, int, dict[str, Any]]] = {}

    def active_actor(self) -> dict[str, Any]:
        for actor in self.actors:
            if actor["actor_id"] == self.active_actor_id:
                return actor
        return self.actors[0]

    def session_payload(self) -> dict[str, Any]:
        caps = not self.no_key
        return {
            "actors": self.actors,
            "active_actor": self.active_actor(),
            "csrf_token": self.csrf_token,
            "provider_capabilities": {"stt": caps, "extraction": caps, "tts": caps},
        }

    def visible_reports(self, state_filter: str | None = None) -> list[dict[str, Any]]:
        actor = self.active_actor()
        items: list[dict[str, Any]] = []
        for rep in self.reports.values():
            if actor["role"] == "volunteer" and rep["owner_id"] != actor["actor_id"]:
                continue
            if actor["role"] == "coordinator" and rep["state"] == "draft":
                continue
            if state_filter and rep["state"] != state_filter:
                continue
            items.append(self.public_report(rep))
        return sorted(items, key=lambda r: r["updated_at"], reverse=True)

    @staticmethod
    def public_report(rep: dict[str, Any]) -> dict[str, Any]:
        copy = deepcopy(rep)
        copy.pop("events", None)
        return copy

    def can_access(self, rep: dict[str, Any]) -> bool:
        actor = self.active_actor()
        if actor["role"] == "volunteer":
            return rep["owner_id"] == actor["actor_id"]
        return rep["state"] != "draft"

    def issue_confirmation(
        self, rep: dict[str, Any], language: str, tts_fail: bool
    ) -> dict[str, Any]:
        token = f"tok-{uuid4().hex[:12]}"
        expires = (datetime.now(UTC) + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.confirmations[token] = {
            "token": token,
            "actor_id": self.active_actor_id,
            "report_id": rep["report_id"],
            "report_version": rep["version"],
            "expires_at": expires,
        }
        src_name = rep["fields"]["source_id"] or "unknown"
        for src in self.sources:
            if src["source_id"] == rep["fields"]["source_id"]:
                src_name = src["display_names"].get(language, src["display_name"])
        f = rep["fields"]
        summary = (
            f"Sample {f['sample_id']} at {src_name}, collected {f['collected_at']}, "
            f"observed {f['observed_at']}, appearance {f['appearance']}."
        )
        return {
            "token": token,
            "report_version": rep["version"],
            "expires_at": expires,
            "summary": build_reply("confirmation_summary", language, summary, tts_fail=tts_fail),
        }

    def check_idempotency(
        self, operation: str, request_id: str, payload: Any
    ) -> tuple[int, dict[str, Any]] | None:
        key = (operation, self.active_actor_id, request_id)
        digest = payload_digest(payload)
        if key in self.idempotency:
            saved_digest, status, body = self.idempotency[key]
            if saved_digest != digest:
                return 409, {
                    "code": "REQUEST_ID_REUSED",
                    "message": "Request ID was reused with a different payload.",
                }
            return status, body
        return None

    def save_idempotency(
        self, operation: str, request_id: str, payload: Any, status: int, body: dict[str, Any]
    ) -> None:
        key = (operation, self.active_actor_id, request_id)
        self.idempotency[key] = (payload_digest(payload), status, deepcopy(body))
