"""Mocked HTTPX tests for Sarvam STT (saaras:v4) and TTS (bulbul:v3/ishita)."""

from __future__ import annotations

import asyncio
import base64
import json

import httpx
import pytest

from app.voice.errors import VoiceGatewayError
from app.voice.sarvam import SarvamClient
from tests.support.provisional_contracts import AudioInput


def _make_client(handler, *, api_key: str = "secret-sarvam-key-do-not-leak") -> SarvamClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    return SarvamClient(api_key=api_key, http_client=http_client)


def test_missing_api_key_raises_key_not_set() -> None:
    client = _make_client(lambda req: httpx.Response(200), api_key="")
    with pytest.raises(VoiceGatewayError) as exc:
        asyncio.run(client.transcribe(AudioInput(content=b"abc", mime_type="audio/webm"), "en"))
    assert exc.value.code == "KEY_NOT_SET"
    assert exc.value.status_code == 503

    with pytest.raises(VoiceGatewayError) as exc_tts:
        asyncio.run(client.synthesize("Hello", "en"))
    assert exc_tts.value.code == "KEY_NOT_SET"


def test_transcribe_success_and_tanglish_mode_mapping() -> None:
    captured: list[tuple[str, str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            (str(request.url), request.headers.get("api-subscription-key", ""), request.content)
        )
        return httpx.Response(
            200,
            json={
                "request_id": "req-sarvam-1",
                "transcript": "Sample 0072 blackened",
                "language_code": "ta-IN",
            },
        )

    client = _make_client(handler)
    res = asyncio.run(
        client.transcribe(
            AudioInput(
                content=b"RIFFfake", mime_type="audio/webm;codecs=opus", filename="clip.webm"
            ),
            "tanglish",
        )
    )
    assert res.text == "Sample 0072 blackened"
    assert res.usage.provider == "sarvam"
    assert captured[0][0].endswith("/speech-to-text")
    assert captured[0][1] == "secret-sarvam-key-do-not-leak"
    assert b"saaras:v4" in captured[0][2]
    assert b"translit" in captured[0][2] or b"codemix" in captured[0][2]


def test_transcribe_rejects_oversized_and_empty_audio_before_http() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    client = _make_client(handler)
    with pytest.raises(VoiceGatewayError) as big:
        asyncio.run(
            client.transcribe(
                AudioInput(content=b"x" * (5 * 1024 * 1024 + 1), mime_type="audio/webm"), "en"
            )
        )
    assert big.value.code == "AUDIO_TOO_LARGE"
    assert big.value.status_code == 413
    assert not called

    with pytest.raises(VoiceGatewayError) as empty:
        asyncio.run(client.transcribe(AudioInput(content=b"", mime_type="audio/webm"), "en"))
    assert empty.value.code == "VALIDATION_ERROR"
    assert empty.value.status_code == 422
    assert not called


def test_transcribe_timeout_quota_malformed_and_no_secret_leak() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out with secret-sarvam-key-do-not-leak")

    c_timeout = _make_client(timeout_handler)
    with pytest.raises(VoiceGatewayError) as exc_to:
        asyncio.run(c_timeout.transcribe(AudioInput(content=b"abc", mime_type="audio/webm"), "en"))
    assert exc_to.value.code == "PROVIDER_TIMEOUT"
    assert exc_to.value.status_code == 504
    assert "secret-sarvam-key-do-not-leak" not in str(exc_to.value)

    c_quota = _make_client(lambda req: httpx.Response(429, json={"error": "rate limit"}))
    with pytest.raises(VoiceGatewayError) as exc_q:
        asyncio.run(c_quota.transcribe(AudioInput(content=b"abc", mime_type="audio/webm"), "en"))
    assert exc_q.value.code == "USAGE_LIMIT"
    assert exc_q.value.status_code == 429

    c_bad = _make_client(lambda req: httpx.Response(200, json={"unexpected": 1}))
    with pytest.raises(VoiceGatewayError) as exc_bad:
        asyncio.run(c_bad.transcribe(AudioInput(content=b"abc", mime_type="audio/webm"), "en"))
    assert exc_bad.value.code == "PROVIDER_UNAVAILABLE"


def test_synthesize_requests_mp3_bulbul_v3_ishita() -> None:
    seen_body: dict = {}
    audio_bytes = b"ID3fake-mp3-data"

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_body
        seen_body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"request_id": "tts-1", "audios": [base64.b64encode(audio_bytes).decode("ascii")]},
        )

    client = _make_client(handler)
    out = asyncio.run(client.synthesize("Sample 0072 updated.", "tanglish"))
    assert seen_body["model"] == "bulbul:v3"
    assert seen_body["speaker"] == "ishita"
    assert seen_body["output_audio_codec"] == "mp3"
    assert seen_body["language_code"] == "ta-IN"
    assert out.content == audio_bytes
    assert out.mime_type == "audio/mpeg"
    assert out.usage.synthesis_characters == len("Sample 0072 updated.")
