import asyncio
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.contracts import AudioOutput, Extraction, LookupFields, ProposedFields, Transcript, Usage
from app.main import create_app
from app.settings import Settings

ORIGIN = "http://localhost:3000"
TRANSCRIPT = "Sample number zero zero seven two."
COMPLETE_FIELDS = {
    "source_id": "school-tap-east",
    "sample_id": "0072",
    "collected_at": "2026-01-01T12:00:00Z",
    "observed_at": "2026-01-01T13:00:00Z",
    "appearance": "unclear",
}


class FakeGateway:
    def __init__(self):
        self.transcript = TRANSCRIPT
        self.proposal = Extraction(
            intent="update", proposed_fields=ProposedFields(sample_id="0072")
        )
        self.usage = Usage(provider="offline-fake", elapsed_ms=1)
        self.calls = []
        self.timeout_once = False
        self.fail_synthesis = False
        self.pause_extraction = False
        self.extract_entered = Event()
        self.release_extraction = Event()

    async def transcribe(self, audio, language):
        self.calls.append("transcribe")
        assert audio.mime == "audio/wav"
        if self.timeout_once:
            self.timeout_once = False
            raise TimeoutError("private provider error")
        return Transcript(text=self.transcript, usage=self.usage)

    async def extract(self, transcript, context):
        self.calls.append("extract")
        assert transcript == self.transcript
        assert context.language == "en"
        if self.pause_extraction:
            self.extract_entered.set()
            if not await asyncio.to_thread(self.release_extraction.wait, 5):
                raise RuntimeError("Test did not release extraction")
        return self.proposal

    async def synthesize(self, speech_text, language):
        self.calls.append("synthesize")
        assert speech_text
        if self.fail_synthesis:
            raise RuntimeError("private provider error")
        return AudioOutput(content=b"offline-fake-audio", mime="audio/mpeg", usage=self.usage)


def wav_bytes(frames=16):
    output = BytesIO()
    with wave.open(output, "wb") as recording:
        recording.setparams((1, 2, 8_000, 0, "NONE", "not compressed"))
        recording.writeframes(b"\x00\x00" * frames)
    return output.getvalue()


def mutate(client, path, csrf=None, *, method="POST", **payload):
    headers = {"Origin": ORIGIN}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    return client.request(
        method, f"/api/v1{path}", headers=headers, json={"request_id": str(uuid4()), **payload}
    )


def audio_request(client, path, csrf, *, recording=None, request_id=None, **fields):
    return client.post(
        f"/api/v1{path}",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        data={"request_id": request_id or str(uuid4()), "language": "en", **fields},
        files={"audio": ("clip.wav", wav_bytes() if recording is None else recording, "audio/wav")},
    )


def data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code


@contextmanager
def opened(tmp_path, gateway=None, **limits):
    app = create_app(
        Settings(database_path=str(tmp_path / "voice.sqlite3"), **limits), voice_gateway=gateway
    )
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, data(mutate(client, "/sessions"))["csrf_token"]


def draft(client, csrf, *, complete=False):
    report = data(mutate(client, "/reports", csrf, language="en"))
    path = f"/reports/{report['report_id']}"
    if complete:
        report = data(
            mutate(
                client,
                path,
                csrf,
                method="PATCH",
                expected_version=report["version"],
                fields=COMPLETE_FIELDS,
            )
        )
    return path, report["version"]


@pytest.mark.parametrize("recording", [b"not a WAV", wav_bytes()[:-1]])
def test_malformed_wave_is_rejected_before_provider_use(tmp_path, recording):
    gateway = FakeGateway()
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf)
        response = audio_request(
            client, f"{path}/turns", csrf, recording=recording, expected_version=version
        )
        error(response, 422, "VALIDATION_ERROR")
        assert gateway.calls == []


def test_unexpected_multipart_fields_are_rejected(tmp_path):
    gateway = FakeGateway()
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf)
        response = audio_request(
            client, f"{path}/turns", csrf, expected_version=version, actor_id="coordinator"
        )
        error(response, 422, "VALIDATION_ERROR")
        assert gateway.calls == []


def test_turn_saves_before_failed_synthesis_and_redacts_cached_transcript(tmp_path):
    gateway = FakeGateway()
    gateway.fail_synthesis = True
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf)
        request_id = str(uuid4())
        response = data(
            audio_request(
                client, f"{path}/turns", csrf, request_id=request_id, expected_version=str(version)
            )
        )
        assert response["transcript"] == TRANSCRIPT
        assert response["reply"]["speech_status"] == "unavailable"
        assert response["reply"]["display_text"]
        assert response["report"]["fields"]["sample_id"] == "0072"
        assert response["report"]["version"] == version + 1
        assert data(client.get(f"/api/v1{path}"))["report"] == response["report"]
        replay = data(
            audio_request(
                client, f"{path}/turns", csrf, request_id=request_id, expected_version=str(version)
            )
        )
        assert replay["report"] == response["report"]
        assert replay["transcript"] == ""
        conflict = audio_request(
            client,
            f"{path}/turns",
            csrf,
            request_id=request_id,
            expected_version=str(version),
            recording=wav_bytes(17),
        )
        error(conflict, 409, "REQUEST_ID_REUSED")
        assert gateway.calls == ["transcribe", "extract", "synthesize"]
        with client.app.state.database.transaction() as connection:
            cached = connection.execute(
                "SELECT response_json FROM request_operations WHERE request_id = ?", (request_id,)
            ).fetchone()[0]
            assert TRANSCRIPT not in cached


@pytest.mark.parametrize("change", ["version", "actor"])
def test_late_extraction_cannot_overwrite_changes_and_concurrent_turn_is_blocked(tmp_path, change):
    gateway = FakeGateway()
    gateway.pause_extraction = True
    with opened(tmp_path, gateway) as (client, csrf), ThreadPoolExecutor(max_workers=1) as workers:
        path, version = draft(client, csrf)
        pending = workers.submit(
            audio_request, client, f"{path}/turns", csrf, expected_version=str(version)
        )
        try:
            assert gateway.extract_entered.wait(4)
            concurrent = audio_request(client, f"{path}/turns", csrf, expected_version=str(version))
            error(concurrent, 429, "USAGE_LIMIT")
            if change == "version":
                expected = data(
                    mutate(
                        client,
                        path,
                        csrf,
                        method="PATCH",
                        expected_version=version,
                        fields={"sample_id": "0999"},
                    )
                )
            else:
                expected = data(client.get(f"/api/v1{path}"))["report"]
                data(mutate(client, "/sessions/actor", csrf, actor_id="coordinator"))
                data(mutate(client, "/sessions/actor", csrf, actor_id="volunteer-1"))
        finally:
            gateway.release_extraction.set()

        error(pending.result(timeout=5), 409, "STALE_VERSION")
        assert data(client.get(f"/api/v1{path}"))["report"] == expected
        assert gateway.calls == ["transcribe", "extract"]


def test_voice_submit_requires_exact_affirmation_and_replays_without_provider(tmp_path):
    gateway = FakeGateway()
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf, complete=True)
        confirmation = data(
            mutate(client, f"{path}/confirmation", csrf, language="en", expected_version=version)
        )
        payload = {
            "token": confirmation["token"],
            "expected_version": str(version),
            "confirmation_method": "voice",
        }
        gateway.transcript = "Yes submit, change the sample first."
        mixed = audio_request(client, f"{path}/submit", csrf, **payload)
        error(mixed, 409, "CONFIRMATION_INVALID")
        assert data(client.get(f"/api/v1{path}"))["report"]["state"] == "draft"
        gateway.transcript = "YES   SUBMIT!"
        request_id = str(uuid4())
        first = data(
            audio_request(client, f"{path}/submit", csrf, request_id=request_id, **payload)
        )
        assert first["submission_round"] == 1
        assert first["state"] == "submitted"
        calls = list(gateway.calls)
        assert (
            data(audio_request(client, f"{path}/submit", csrf, request_id=request_id, **payload))
            == first
        )
        conflict = audio_request(
            client,
            f"{path}/submit",
            csrf,
            request_id=request_id,
            recording=wav_bytes(17),
            **payload,
        )
        error(conflict, 409, "REQUEST_ID_REUSED")
        assert gateway.calls == calls
        detail = data(client.get(f"/api/v1{path}"))
        assert [event["action"] for event in detail["events"]].count("submitted") == 1


def test_voice_lookup_returns_transcript_and_authoritative_match(tmp_path):
    gateway = FakeGateway()
    gateway.proposal = Extraction(intent="lookup", lookup=LookupFields(sample_id="0072"))
    with opened(tmp_path, gateway) as (client, csrf):
        path, _ = draft(client, csrf, complete=True)
        expected = data(client.get(f"/api/v1{path}"))["report"]
        looked_up = data(audio_request(client, "/lookup/turns", csrf))
        assert looked_up["matches"] == [expected]
        assert looked_up["kind"] == "one"
        assert looked_up["transcript"] == TRANSCRIPT
        assert looked_up["reply"]["speech_status"] == "ready"


def test_malformed_extraction_fails_closed_without_provider_details(tmp_path):
    gateway = FakeGateway()
    gateway.proposal = {
        "intent": "update",
        "proposed_fields": {"sample_id": "0072"},
        "actor_id": "synthetic-untrusted-provider-field",
    }
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf)
        refused = audio_request(client, f"{path}/turns", csrf, expected_version=str(version))
        error(refused, 503, "PROVIDER_UNAVAILABLE")
        assert "synthetic-untrusted-provider-field" not in refused.text
        report = data(client.get(f"/api/v1{path}"))["report"]
        assert report["version"] == version
        assert report["fields"]["sample_id"] is None
        assert gateway.calls == ["transcribe", "extract"]


@pytest.mark.parametrize(
    ("limits", "frames"), [({"max_audio_bytes": 60}, 16), ({"max_audio_seconds": 1}, 8_001)]
)
def test_audio_limits_fail_before_any_provider_call(tmp_path, limits, frames):
    gateway = FakeGateway()
    with opened(tmp_path, gateway, **limits) as (client, csrf):
        path, version = draft(client, csrf)
        rejected = audio_request(
            client,
            f"{path}/turns",
            csrf,
            recording=wav_bytes(frames),
            expected_version=str(version),
        )
        error(rejected, 413, "AUDIO_TOO_LARGE")
        assert gateway.calls == []


def test_session_quota_blocks_further_calls_and_fails_closed(tmp_path):
    gateway = FakeGateway()
    with opened(tmp_path, gateway, max_provider_calls_per_session=1) as (client, csrf):
        path, version = draft(client, csrf)
        for _ in range(2):
            blocked = audio_request(client, f"{path}/turns", csrf, expected_version=str(version))
            error(blocked, 429, "USAGE_LIMIT")
        assert gateway.calls == ["transcribe"]
        assert data(client.get(f"/api/v1{path}"))["report"]["version"] == version


def test_timeout_releases_lock_keeps_payload_reserved_and_hides_provider_error(tmp_path):
    gateway = FakeGateway()
    gateway.timeout_once = True
    with opened(tmp_path, gateway) as (client, csrf):
        path, version = draft(client, csrf)
        request = {"request_id": str(uuid4()), "expected_version": str(version)}
        timeout = audio_request(client, f"{path}/turns", csrf, **request)
        error(timeout, 504, "PROVIDER_TIMEOUT")
        assert "private provider error" not in timeout.text
        assert data(client.get(f"/api/v1{path}"))["report"]["version"] == version
        conflict = audio_request(client, f"{path}/turns", csrf, recording=wav_bytes(17), **request)
        error(conflict, 409, "REQUEST_ID_REUSED")
        retried = data(audio_request(client, f"{path}/turns", csrf, **request))
        assert retried["report"]["fields"]["sample_id"] == "0072"


def test_missing_gateway_keeps_typed_route_usable(tmp_path):
    with opened(tmp_path) as (client, csrf):
        path, version = draft(client, csrf)
        missing = audio_request(client, f"{path}/turns", csrf, expected_version=str(version))
        error(missing, 503, "KEY_NOT_SET")
        result = data(
            mutate(
                client,
                path,
                csrf,
                method="PATCH",
                expected_version=version,
                fields={"sample_id": "0072"},
            )
        )
        assert result["fields"]["sample_id"] == "0072"
