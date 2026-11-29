"""Canonical HTTP payloads and provider interfaces for JalRelay's shared contract."""

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated, Any, Generic, Literal, Protocol, TypeVar

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)

CONTRACT_VERSION: Literal["1.0.0"] = "1.0.0"
Language = Literal["ta", "en", "tanglish"]
Role = Literal["volunteer", "coordinator"]
ReportState = Literal["draft", "submitted", "needs_information", "accepted"]
Appearance = Literal["blackened", "unchanged", "unclear"]
TestType = Literal["h2s_observation"]
ReviewAction = Literal["accept", "request_information"]
ReportFieldName = Literal["source_id", "sample_id", "collected_at", "observed_at", "appearance"]
Version = Annotated[int, Field(ge=1)]
SampleId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
UUIDString = Annotated[
    str,
    StringConstraints(
        pattern=(
            r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
        )
    ),
]


def _parse_timestamp(value: object) -> object:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Use an ISO-8601 timestamp with a timezone.")
    return datetime.fromisoformat(value)


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


UtcTimestamp = Annotated[AwareDatetime, BeforeValidator(_parse_timestamp), AfterValidator(_to_utc)]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Actor(ContractModel):
    actor_id: str
    role: Role
    display_name: str


class SourceNames(ContractModel):
    ta: str
    en: str
    tanglish: str


class Source(ContractModel):
    source_id: str
    display_names: SourceNames
    aliases: list[str]


class ReportFields(ContractModel):
    source_id: str | None
    sample_id: SampleId | None
    test_type: TestType
    collected_at: UtcTimestamp | None
    observed_at: UtcTimestamp | None
    appearance: Appearance | None


class Event(ContractModel):
    event_id: UUIDString
    actor_id: str
    actor_name: str
    action: str
    occurred_at: UtcTimestamp
    previous_state: ReportState | None
    new_state: ReportState
    reason: str | None
    submission_round: Annotated[int, Field(ge=0)]


class Report(ContractModel):
    report_id: UUIDString
    owner_id: str
    coordinator_id: str | None
    version: Version
    state: ReportState
    fields: ReportFields
    missing_fields: list[ReportFieldName]
    submission_round: Annotated[int, Field(ge=0)]
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    latest_event: Event | None


class ReportDetail(ContractModel):
    report: Report
    events: list[Event]


class Reply(ContractModel):
    message_key: str
    display_text: str
    speech_text: str
    language: Language
    audio_base64: str | None
    audio_mime: Literal["audio/mpeg"] | None
    speech_status: Literal["ready", "unavailable", "not_requested"]


class Confirmation(ContractModel):
    token: str
    report_version: Version
    expires_at: UtcTimestamp
    summary: Reply


class Receipt(ContractModel):
    report_id: UUIDString
    submission_round: Annotated[int, Field(ge=1)]
    submitted_at: UtcTimestamp
    state: Literal["submitted"]


class LookupFields(ContractModel):
    sample_id: SampleId | None = None
    report_id: UUIDString | None = None
    source_id: str | None = None
    collected_date: date | None = None


class LookupResult(ContractModel):
    kind: Literal["none", "one", "multiple"]
    matches: list[Report]
    reply: Reply


class LookupTurnResult(LookupResult):
    transcript: str


class FieldIssue(ContractModel):
    field: str
    code: str
    message: str


class TurnResult(ContractModel):
    transcript: str
    report: Report
    issues: list[FieldIssue]
    reply: Reply


class ProviderCapabilities(ContractModel):
    transcription: bool
    extraction: bool
    synthesis: bool


class SessionResult(ContractModel):
    actors: list[Actor]
    active_actor: Actor
    csrf_token: str
    provider_capabilities: ProviderCapabilities


class Health(ContractModel):
    status: Literal["ok"]


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    STALE_VERSION = "STALE_VERSION"
    INVALID_STATE = "INVALID_STATE"
    REQUEST_ID_REUSED = "REQUEST_ID_REUSED"
    CONFIRMATION_INVALID = "CONFIRMATION_INVALID"
    ROLE_FORBIDDEN = "ROLE_FORBIDDEN"
    CSRF_INVALID = "CSRF_INVALID"
    ORIGIN_FORBIDDEN = "ORIGIN_FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    AUDIO_TOO_LARGE = "AUDIO_TOO_LARGE"
    USAGE_LIMIT = "USAGE_LIMIT"
    KEY_NOT_SET = "KEY_NOT_SET"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"


ERROR_STATUS = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.STALE_VERSION: 409,
    ErrorCode.INVALID_STATE: 409,
    ErrorCode.REQUEST_ID_REUSED: 409,
    ErrorCode.CONFIRMATION_INVALID: 409,
    ErrorCode.ROLE_FORBIDDEN: 403,
    ErrorCode.CSRF_INVALID: 403,
    ErrorCode.ORIGIN_FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.AUDIO_TOO_LARGE: 413,
    ErrorCode.USAGE_LIMIT: 429,
    ErrorCode.KEY_NOT_SET: 503,
    ErrorCode.PROVIDER_UNAVAILABLE: 503,
    ErrorCode.PROVIDER_TIMEOUT: 504,
}


class ErrorDetail(ContractModel):
    code: ErrorCode
    message: str
    field_errors: dict[str, list[str]]
    retryable: bool


class ErrorEnvelope(ContractModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    error: ErrorDetail
    request_id: UUIDString
    contract_version: Literal["1.0.0"] = CONTRACT_VERSION


Data = TypeVar("Data")


# Keep the envelope importable by the Python 3.11 host verification environment.
class SuccessEnvelope(ContractModel, Generic[Data]):  # noqa: UP046
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    data: Data
    request_id: UUIDString
    contract_version: Literal["1.0.0"] = CONTRACT_VERSION


class AudioInput(ContractModel):
    content: bytes
    mime: str
    filename: str


class Usage(ContractModel):
    provider: str
    elapsed_ms: Annotated[int, Field(ge=0)]
    input_audio_seconds: Annotated[float, Field(ge=0)] = 0
    synthesis_characters: Annotated[int, Field(ge=0)] = 0
    input_tokens: Annotated[int, Field(ge=0)] | None = None
    output_tokens: Annotated[int, Field(ge=0)] | None = None

    @property
    def prompt_tokens(self) -> int | None:
        return self.input_tokens


class Transcript(ContractModel):
    text: str
    usage: Usage


class AudioOutput(ContractModel):
    content: bytes
    mime: Literal["audio/mpeg"]
    usage: Usage

    @property
    def mime_type(self) -> str:
        return self.mime


class DateMention(ContractModel):
    absolute_date: date | None = None
    relative_day: Literal["today", "yesterday"] | None = None
    hour: int | None = None
    minute: int | None = None
    period: Literal["am", "pm", "24h"] | None = None


class ProposedFields(ContractModel):
    source_id: str | None = None
    source_alias: str | None = None
    sample_id: str | None = None
    collected_at: DateMention | None = None
    observed_at: DateMention | None = None
    appearance: str | None = None

    def __getitem__(self, item: str) -> Any:
        val = getattr(self, item, None)
        if val is None:
            raise KeyError(item)
        return val

    def __contains__(self, item: object) -> bool:
        return isinstance(item, str) and getattr(self, item, None) is not None


class EvidenceSpan(ContractModel):
    field: str
    text: str


class Extraction(ContractModel):
    intent: Literal["update", "lookup", "cancel", "unknown"]
    proposed_fields: ProposedFields = Field(default_factory=ProposedFields)
    lookup: LookupFields | None = None
    ambiguous_fields: list[str] = Field(default_factory=list)
    evidence_spans: list[EvidenceSpan] = Field(default_factory=list)

    @property
    def date_mentions(self) -> dict[str, DateMention]:
        mentions: dict[str, DateMention] = {}
        if self.proposed_fields.collected_at is not None:
            mentions["collected_at"] = self.proposed_fields.collected_at
        if self.proposed_fields.observed_at is not None:
            mentions["observed_at"] = self.proposed_fields.observed_at
        return mentions


class TurnContext(ContractModel):
    language: Language
    local_date: date
    sources: list[Source]
    current_fields: ReportFields | None = None
    lookup: LookupFields | None = None
    current_question: str | None = None


class VoiceGateway(Protocol):
    async def transcribe(self, audio: AudioInput, language: Language) -> Transcript: ...

    async def extract(self, transcript: str, context: TurnContext) -> Extraction: ...

    async def synthesize(self, speech_text: str, language: Language) -> AudioOutput: ...


class Presenter(Protocol):
    def render_reply(self, message_key: str, values: dict, language: Language) -> Reply: ...
