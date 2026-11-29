import json
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contract_requests import ButtonSubmitRequest, LookupRequest, PatchReportRequest
from app.contracts import (
    CONTRACT_VERSION,
    ERROR_STATUS,
    Confirmation,
    ErrorEnvelope,
    Extraction,
    LookupResult,
    LookupTurnResult,
    Receipt,
    Report,
    ReportDetail,
    SessionResult,
    Source,
    SuccessEnvelope,
    TurnResult,
)
from contracts.export_openapi import build_openapi

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
FIXTURES = CONTRACTS / "fixtures"
REQUEST_ID = "00000000-0000-4000-8000-000000000001"

SUCCESS_FIXTURES = {
    "session-no-keys": SessionResult,
    "sources": list[Source],
    "incomplete-draft": Report,
    "submitted": Report,
    "needs-information": Report,
    "report-history": ReportDetail,
    "confirmation": Confirmation,
    "receipt": Receipt,
    "receipt-replay": Receipt,
    "resubmission": Receipt,
    "lookup-none": LookupResult,
    "lookup-one": LookupResult,
    "lookup-multiple": LookupResult,
    "lookup-turn": LookupTurnResult,
    "tts-unavailable": TurnResult,
}
ERROR_FIXTURES = {
    "stale-version": 409,
    "confirmation-invalid": 409,
    "request-id-reused": 409,
    "validation-error": 422,
    "key-not-set": 503,
    "usage-limit": 429,
}


def read_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("name", "payload"), SUCCESS_FIXTURES.items())
def test_canonical_success_fixture_round_trips(name, payload):
    fixture = read_fixture(name)
    response = SuccessEnvelope[payload].model_validate(fixture)

    assert response.model_dump(mode="json") == fixture
    assert response.contract_version == CONTRACT_VERSION


@pytest.mark.parametrize(("name", "status"), ERROR_FIXTURES.items())
def test_canonical_error_fixture_round_trips(name, status):
    fixture = read_fixture(name)
    response = ErrorEnvelope.model_validate(fixture)

    assert response.model_dump(mode="json") == fixture
    assert ERROR_STATUS[response.error.code] == status


def test_fixtures_cover_all_states_chronological_history_and_nullable_draft():
    draft = SuccessEnvelope[Report].model_validate(read_fixture("incomplete-draft")).data
    submitted = SuccessEnvelope[Report].model_validate(read_fixture("submitted")).data
    needs = SuccessEnvelope[Report].model_validate(read_fixture("needs-information")).data
    detail = SuccessEnvelope[ReportDetail].model_validate(read_fixture("report-history")).data

    assert [draft.state, submitted.state, needs.state, detail.report.state] == [
        "draft",
        "submitted",
        "needs_information",
        "accepted",
    ]
    assert all(getattr(draft.fields, field) is None for field in draft.missing_fields)
    assert detail.report.fields.sample_id == "0072"
    assert detail.report.fields.appearance == "unclear"
    assert [e.occurred_at for e in detail.events] == sorted(e.occurred_at for e in detail.events)
    assert detail.events[-1] == detail.report.latest_event


def test_confirmation_summary_has_distinct_shape_and_replay_preserves_receipt():
    summary = SuccessEnvelope[Confirmation].model_validate(read_fixture("confirmation")).data
    receipt = SuccessEnvelope[Receipt].model_validate(read_fixture("receipt")).data
    replay = SuccessEnvelope[Receipt].model_validate(read_fixture("receipt-replay")).data
    later = SuccessEnvelope[Receipt].model_validate(read_fixture("resubmission")).data

    assert "0072" in summary.summary.display_text
    assert "yes submit" in summary.summary.speech_text
    assert receipt == replay
    assert receipt.report_id == later.report_id
    assert later.submission_round == receipt.submission_round + 1


@pytest.mark.parametrize(("kind", "count"), [("none", 0), ("one", 1), ("multiple", 2)])
def test_lookup_fixture_match_count(kind, count):
    result = SuccessEnvelope[LookupResult].model_validate(read_fixture(f"lookup-{kind}")).data

    assert result.kind == kind
    assert len(result.matches) == count


def test_no_keys_and_tts_failure_have_distinct_responses():
    session = SuccessEnvelope[SessionResult].model_validate(read_fixture("session-no-keys")).data
    turn = SuccessEnvelope[TurnResult].model_validate(read_fixture("tts-unavailable")).data

    assert not any(session.provider_capabilities.model_dump().values())
    assert turn.report.fields.sample_id == "0072"
    assert turn.reply.display_text
    assert turn.reply.audio_base64 is None
    assert turn.reply.speech_status == "unavailable"


def test_patch_preserves_explicit_null_and_normalizes_aware_timestamp():
    patch = PatchReportRequest.model_validate(
        {
            "request_id": REQUEST_ID,
            "expected_version": 2,
            "fields": {"sample_id": None, "collected_at": "2026-11-28T07:30:00+05:30"},
        }
    )

    assert patch.fields.model_dump(exclude_unset=True, mode="json") == {
        "sample_id": None,
        "collected_at": "2026-11-28T02:00:00Z",
    }
    assert patch.fields.collected_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "fields",
    [
        {"sample_id": 72},
        {"observed_at": "2026-11-28T07:30:00"},
        {"state": "accepted"},
    ],
)
def test_patch_rejects_non_text_ids_naive_times_and_authoritative_fields(fields):
    with pytest.raises(ValidationError):
        PatchReportRequest.model_validate(
            {"request_id": REQUEST_ID, "expected_version": 1, "fields": fields}
        )


def test_untrusted_transcript_cannot_supply_typed_submission():
    with pytest.raises(ValidationError):
        ButtonSubmitRequest.model_validate(
            {
                "request_id": REQUEST_ID,
                "expected_version": 1,
                "token": "example",
                "confirmation_method": "button",
                "transcript": "yes submit",
            }
        )


def test_provider_proposals_reject_authority_fields_and_lookup_needs_selector():
    with pytest.raises(ValidationError):
        Extraction.model_validate({"intent": "update", "actor_id": "coordinator"})
    with pytest.raises(ValidationError):
        LookupRequest.model_validate({"request_id": REQUEST_ID, "language": "en"})


def test_canonical_openapi_matches_export_and_declares_both_submission_encodings():
    document = json.loads((CONTRACTS / "openapi.json").read_text(encoding="utf-8"))
    assert document == build_openapi()
    submit = document["paths"]["/api/v1/reports/{id}/submit"]["post"]
    assert "X-CSRF-Token" in [item["name"] for item in submit["parameters"]]
    assert set(submit["requestBody"]["content"]) == {"application/json", "multipart/form-data"}
    upload = submit["requestBody"]["content"]["multipart/form-data"]
    assert upload["encoding"]["audio"]["contentType"] == "audio/wav"
    assert (
        document["components"]["schemas"]["VoiceSubmitRequest"]["properties"]["audio"][
            "contentMediaType"
        ]
        == "audio/wav"
    )
