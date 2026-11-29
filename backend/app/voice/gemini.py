"""Direct HTTPX adapter for Gemini structured extraction (gemini-3.5-flash-lite)."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.voice.contracts_compat import Extraction, TurnContext, Usage
from app.voice.errors import VoiceGatewayError, sanitize_error_text

DEFAULT_TIMEOUT_SECONDS = 30.0
ALLOWED_PROPOSED_FIELDS = {
    "source_id",
    "source_alias",
    "sample_id",
    "collected_at",
    "observed_at",
    "appearance",
}
FORBIDDEN_KEYS = {"state", "actor_id", "coordinator_id", "owner_id", "role", "submit", "version"}

EXTRACTION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["update", "lookup", "cancel", "unknown"]},
        "proposed_fields": {
            "type": "object",
            "properties": {
                "source_id": {"type": ["string", "null"]},
                "sample_id": {"type": ["string", "null"]},
                "appearance": {
                    "type": ["string", "null"],
                    "enum": ["blackened", "unchanged", "unclear", None],
                },
            },
            "additionalProperties": False,
        },
        "date_mentions": {
            "type": "object",
            "properties": {
                "collected_at": {"$ref": "#/$defs/dateMention"},
                "observed_at": {"$ref": "#/$defs/dateMention"},
            },
            "additionalProperties": False,
        },
        "ambiguous_fields": {"type": "array", "items": {"type": "string"}},
        "evidence_spans": {"type": "object", "additionalProperties": {"type": "string"}},
    },
    "required": [
        "intent",
        "proposed_fields",
        "date_mentions",
        "ambiguous_fields",
        "evidence_spans",
    ],
    "additionalProperties": False,
    "$defs": {
        "dateMention": {
            "type": ["object", "null"],
            "properties": {
                "absolute_date": {"type": ["string", "null"]},
                "relative_day": {"type": ["string", "null"], "enum": ["today", "yesterday", None]},
                "hour": {"type": ["integer", "null"]},
                "minute": {"type": ["integer", "null"]},
                "period": {"type": ["string", "null"], "enum": ["am", "pm", "24h", None]},
            },
            "additionalProperties": False,
        }
    },
}


class GeminiExtractor:
    """Bounded async HTTPX client for Gemini structured field extraction."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = "https://generativelanguage.googleapis.com",
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
        ).strip()
        self._model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def extract(
        self, transcript: str, context: TurnContext
    ) -> tuple[Extraction, Usage] | Extraction:
        extraction, _usage = await self.extract_with_usage(transcript, context)
        return extraction

    async def extract_with_usage(
        self, transcript: str, context: TurnContext
    ) -> tuple[Extraction, Usage]:
        if not self._api_key:
            raise VoiceGatewayError("KEY_NOT_SET", "GEMINI_API_KEY is not configured.", 503)
        clean_transcript = transcript.strip()
        if not clean_transcript:
            raise VoiceGatewayError("VALIDATION_ERROR", "Transcript cannot be empty.", 422)

        generation_config: dict[str, Any] = {
            "temperature": 0,
            "maxOutputTokens": 2048,
            "responseMimeType": "application/json",
            "responseJsonSchema": EXTRACTION_JSON_SCHEMA,
        }
        if self._model.startswith("gemini-2.5"):
            generation_config["thinkingConfig"] = {"thinkingBudget": 0}
        prompt = self._build_prompt(clean_transcript, context)
        body = {
            "systemInstruction": {
                "parts": [
                    {
                        "text": (
                            "Extract H2S water-testing report fields or lookup intents only. "
                            "Never emit actor, role, submission, or lifecycle state instructions. "
                            "Preserve sample_id leading zeros as strings. If AM/PM period is not explicit "
                            "and hour <= 12, set period=null and add the field to ambiguous_fields. "
                            "If multiple water sources match an alias, set source_id=null and mark source_id ambiguous."
                        )
                    }
                ]
            },
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        url = f"{self._base_url}/v1beta/models/{self._model}:generateContent"
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

        started = time.monotonic()
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    url, headers=headers, json=body, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise VoiceGatewayError(
                "PROVIDER_TIMEOUT",
                sanitize_error_text(str(exc), self._api_key),
                504,
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE",
                sanitize_error_text(str(exc), self._api_key),
                503,
                retryable=True,
            ) from exc
        elapsed_ms = int((time.monotonic() - started) * 1000)

        if resp.status_code == 429:
            raise VoiceGatewayError("USAGE_LIMIT", "Gemini usage limit reached.", 429)
        if resp.status_code in (401, 403):
            raise VoiceGatewayError("PROVIDER_UNAVAILABLE", "Gemini authentication failed.", 503)
        if resp.status_code >= 400:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", f"Gemini failed with HTTP {resp.status_code}.", 503
            )

        extraction, usage_meta = self._parse_candidate(resp, elapsed_ms)
        return extraction, usage_meta

    @staticmethod
    def _build_prompt(transcript: str, context: TurnContext) -> str:
        sources = []
        for s in context.sources[:15]:
            display_name = getattr(s, "display_name", None)
            if not display_name and hasattr(s, "display_names"):
                dn = s.display_names
                lang = getattr(context, "language", "en")
                display_name = (
                    getattr(dn, lang, None)
                    or getattr(dn, "en", None)
                    or (dn.get(lang) if isinstance(dn, dict) else None)
                    or s.source_id
                )
            sources.append(
                {
                    "source_id": s.source_id,
                    "display_name": display_name or s.source_id,
                    "aliases": getattr(s, "aliases", []),
                }
            )
        ctx_obj = {
            "mode": getattr(context, "mode", "report"),
            "local_date": str(context.local_date) if context.local_date else None,
            "current_question": getattr(context, "current_question", None),
            "sources": sources,
        }
        return json.dumps({"context": ctx_obj, "transcript": transcript[:2000]}, ensure_ascii=False)

    @staticmethod
    def _parse_candidate(resp: httpx.Response, elapsed_ms: int) -> tuple[Extraction, Usage]:
        try:
            root = resp.json()
            text = root["candidates"][0]["content"]["parts"][0]["text"]
            raw = json.loads(text)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Gemini returned malformed structured output.", 503
            ) from exc
        if not isinstance(raw, dict):
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Gemini structured output is not an object.", 503
            )

        proposed_in = raw.get("proposed_fields")
        sanitized_fields: dict[str, Any] = {}
        if isinstance(proposed_in, dict):
            for k, v in proposed_in.items():
                if k in FORBIDDEN_KEYS or k not in ALLOWED_PROPOSED_FIELDS:
                    continue
                sanitized_fields[k] = v

        date_mentions = raw.pop("date_mentions", None)
        if isinstance(date_mentions, dict):
            for k in ("collected_at", "observed_at"):
                if (
                    k in date_mentions
                    and date_mentions[k] is not None
                    and sanitized_fields.get(k) is None
                ):
                    sanitized_fields[k] = date_mentions[k]

        raw["proposed_fields"] = sanitized_fields

        evidence = raw.get("evidence_spans")
        if isinstance(evidence, dict):
            raw["evidence_spans"] = [{"field": str(f), "text": str(t)} for f, t in evidence.items()]
        elif not isinstance(evidence, list):
            raw["evidence_spans"] = []

        if raw.get("intent") not in ("update", "lookup", "cancel", "unknown"):
            raw["intent"] = "update" if raw.get("intent") == "new" else "unknown"

        try:
            extraction = Extraction.model_validate(raw)
        except ValidationError as exc:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Gemini output failed local schema validation.", 503
            ) from exc

        usage_raw = root.get("usageMetadata") or {}
        usage = Usage(
            provider="gemini",
            elapsed_ms=max(0, elapsed_ms),
            input_tokens=usage_raw.get("promptTokenCount"),
            output_tokens=usage_raw.get("candidatesTokenCount"),
        )
        return extraction, usage
