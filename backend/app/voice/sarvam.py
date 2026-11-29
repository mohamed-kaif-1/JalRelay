"""Direct HTTPX adapter for Sarvam STT (saaras:v4) and TTS (bulbul:v3 / ishita)."""

from __future__ import annotations

import base64
import json
import os
import time
from typing import Any

import httpx

from app.voice.contracts_compat import AudioInput, AudioOutput, Language, Transcript, Usage
from app.voice.errors import VoiceGatewayError, sanitize_error_text

MAX_AUDIO_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30.0
ALLOWED_MIME_PREFIXES = (
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/mp3",
    "audio/wav",
    "audio/x-wav",
    "audio/flac",
)


def _normalize_mime(mime: str) -> str:
    return (mime or "").split(";", 1)[0].strip().lower()


class SarvamClient:
    """Bounded async HTTPX client for Sarvam AI speech-to-text and text-to-speech."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        stt_model: str | None = None,
        tts_model: str | None = None,
        tts_voice: str | None = None,
        base_url: str = "https://api.sarvam.ai",
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = (
            api_key if api_key is not None else os.getenv("SARVAM_API_KEY", "")
        ).strip()
        self._stt_model = stt_model or os.getenv("SARVAM_STT_MODEL", "saaras:v4")
        self._tts_model = tts_model or os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
        self._tts_voice = (tts_voice or os.getenv("SARVAM_TTS_VOICE", "ishita")).lower()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def transcribe(
        self, audio: AudioInput, language: Language, keyterms: list[str] | None = None
    ) -> Transcript:
        if not self._api_key:
            raise VoiceGatewayError("KEY_NOT_SET", "SARVAM_API_KEY is not configured.", 503)
        if not audio.content:
            raise VoiceGatewayError("VALIDATION_ERROR", "Audio recording is empty.", 422)
        if len(audio.content) > MAX_AUDIO_BYTES:
            raise VoiceGatewayError("AUDIO_TOO_LARGE", "Audio exceeds 5 MiB limit.", 413)
        audio_mime = getattr(audio, "mime", getattr(audio, "mime_type", ""))
        base_mime = _normalize_mime(audio_mime)
        if base_mime and base_mime not in ALLOWED_MIME_PREFIXES:
            raise VoiceGatewayError(
                "VALIDATION_ERROR", f"Unsupported audio format: {base_mime}.", 422
            )

        mode, lang_code = self._stt_params(language)
        data: dict[str, str] = {
            "model": self._stt_model,
            "mode": mode,
            "language_code": lang_code,
        }
        if keyterms:
            data["keyterms"] = json.dumps(keyterms[:50], ensure_ascii=False)

        started = time.monotonic()
        resp = await self._post(
            "/speech-to-text",
            data=data,
            files={
                "file": (audio.filename or "clip.webm", audio.content, base_mime or "audio/webm")
            },
        )
        elapsed_ms = int((time.monotonic() - started) * 1000)

        payload = self._parse_json(resp)
        transcript = payload.get("transcript")
        if not isinstance(transcript, str):
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Sarvam STT returned malformed response.", 503
            )
        return Transcript(
            text=transcript.strip(),
            usage=Usage(provider="sarvam", elapsed_ms=max(0, elapsed_ms)),
        )

    async def synthesize(self, speech_text: str, language: Language) -> AudioOutput:
        if not self._api_key:
            raise VoiceGatewayError("KEY_NOT_SET", "SARVAM_API_KEY is not configured.", 503)
        text = speech_text.strip()
        if not text:
            raise VoiceGatewayError("VALIDATION_ERROR", "Synthesis text cannot be empty.", 422)

        lang_code = "en-IN" if language == "en" else "ta-IN"
        body: dict[str, Any] = {
            "text": text[:1500],
            "language_code": lang_code,
            "model": self._tts_model,
            "speaker": self._tts_voice,
            "output_audio_codec": "mp3",
            "speech_sample_rate": 22050,
            "pace": 1.0,
        }
        started = time.monotonic()
        resp = await self._post("/text-to-speech", json_body=body)
        elapsed_ms = int((time.monotonic() - started) * 1000)

        payload = self._parse_json(resp)
        audios = payload.get("audios")
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Sarvam TTS returned malformed response.", 503
            )
        try:
            audio_bytes = base64.b64decode(audios[0], validate=True)
        except ValueError as exc:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Sarvam TTS returned invalid base64 audio.", 503
            ) from exc

        return AudioOutput(
            content=audio_bytes,
            mime="audio/mpeg",
            usage=Usage(
                provider="sarvam",
                elapsed_ms=max(0, elapsed_ms),
                synthesis_characters=len(text),
            ),
        )

    @staticmethod
    def _stt_params(language: Language) -> tuple[str, str]:
        if language == "en":
            return "transcribe", "en-IN"
        if language == "ta":
            return "transcribe", "ta-IN"
        return "translit", "ta-IN"

    async def _post(
        self,
        path: str,
        *,
        data: dict[str, str] | None = None,
        files: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        headers = {"api-subscription-key": self._api_key}
        url = f"{self._base_url}{path}"
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    url,
                    headers=headers,
                    data=data,
                    files=files,
                    json=json_body,
                    timeout=self._timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(
                        url, headers=headers, data=data, files=files, json=json_body
                    )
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

        if resp.status_code == 429:
            raise VoiceGatewayError(
                "USAGE_LIMIT", "Sarvam provider rate or quota limit reached.", 429
            )
        if resp.status_code in (401, 403):
            raise VoiceGatewayError("PROVIDER_UNAVAILABLE", "Sarvam authentication failed.", 503)
        if resp.status_code >= 400:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE",
                f"Sarvam request failed with HTTP {resp.status_code}.",
                503,
            )
        return resp

    def _parse_json(self, resp: httpx.Response) -> dict[str, Any]:
        try:
            data = resp.json()
        except ValueError as exc:
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Sarvam returned non-JSON response.", 503
            ) from exc
        if not isinstance(data, dict):
            raise VoiceGatewayError(
                "PROVIDER_UNAVAILABLE", "Sarvam returned unexpected JSON type.", 503
            )
        return data
