"""Request models for the shared HTTP API."""

from typing import Annotated, Literal

from fastapi import UploadFile
from pydantic import Field, model_validator

from app.contracts import (
    Appearance,
    ContractModel,
    Language,
    LookupFields,
    ReviewAction,
    SampleId,
    TestType,
    UtcTimestamp,
    UUIDString,
    Version,
)

AUDIO_UPLOAD_MIME = "audio/wav"
WavUpload = Annotated[
    UploadFile,
    Field(
        description="PCM WAV audio, at most 25 seconds and 5 MiB with default limits.",
        json_schema_extra={"contentMediaType": AUDIO_UPLOAD_MIME},
    ),
]


class SessionRequest(ContractModel):
    request_id: UUIDString


class SwitchActorRequest(SessionRequest):
    actor_id: str


class CreateReportRequest(SessionRequest):
    language: Language


class VersionedRequest(SessionRequest):
    expected_version: Version


class PatchFields(ContractModel):
    source_id: str | None = None
    sample_id: SampleId | None = None
    test_type: TestType = "h2s_observation"
    collected_at: UtcTimestamp | None = None
    observed_at: UtcTimestamp | None = None
    appearance: Appearance | None = None


class PatchReportRequest(VersionedRequest):
    fields: PatchFields


class ConfirmationRequest(VersionedRequest):
    language: Language


class ButtonSubmitRequest(VersionedRequest):
    token: str
    confirmation_method: Literal["button"]


class VoiceSubmitRequest(VersionedRequest):
    token: str
    confirmation_method: Literal["voice"]
    language: Language
    audio: WavUpload


class ReviewRequest(VersionedRequest):
    action: ReviewAction
    reason: str | None = None


class LookupRequest(LookupFields, SessionRequest):
    language: Language

    @model_validator(mode="after")
    def require_selector(self) -> "LookupRequest":
        if self.report_id is None and self.sample_id is None:
            raise ValueError("Provide a report_id or sample_id.")
        return self


class ReportTurnRequest(VersionedRequest):
    audio: WavUpload
    language: Language


class LookupTurnRequest(SessionRequest):
    audio: WavUpload
    language: Language
