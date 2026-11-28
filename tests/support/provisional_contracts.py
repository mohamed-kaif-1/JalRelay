"""Provisional shared-contract DTOs & protocols (v1.0.0) pre-D1-0.

Marked PROVISIONAL_PRE_D1_0: once Developer 1 merges app/contracts.py,
Developer 2 reconciles and switches imports to app.contracts.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = "1.0.0"

Language = Literal["ta", "en", "tanglish"]
Role = Literal["volunteer", "coordinator"]
ReportState = Literal["draft", "submitted", "needs_information", "accepted"]
Appearance = Literal["blackened", "unchanged", "unclear"]
SpeechStatus = Literal["ready", "unavailable", "not_requested"]
LookupKind = Literal["none", "one", "multiple"]
ExtractionIntent = Literal["update", "lookup", "cancel", "unknown"]
ConfirmationMethod = Literal["button", "voice"]
ReviewAction = Literal["accept", "request_information"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Actor(StrictModel):
    actor_id: str
    role: Role
    display_name: str


class SourceInfo(StrictModel):
    source_id: str
    display_name: str
    display_names: dict[Language, str] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)


class ReportFields(StrictModel):
    source_id: str | None = None
    sample_id: str | None = None
    test_type: Literal["h2s_observation"] = "h2s_observation"
    collected_at: str | None = None
    observed_at: str | None = None
    appearance: Appearance | None = None


class Event(StrictModel):
    event_id: str
    actor_id: str
    actor_name: str
    action: str
    occurred_at: str
    previous_state: ReportState | None = None
    new_state: ReportState
    reason: str | None = None
    submission_round: int = Field(ge=0)


class Report(StrictModel):
    report_id: str
    owner_id: str
    coordinator_id: str | None = None
    version: int = Field(ge=1)
    state: ReportState
    fields: ReportFields
    missing_fields: list[str]
    submission_round: int = Field(ge=0)
    created_at: str
    updated_at: str
    latest_event: Event | None = None


class Reply(StrictModel):
    message_key: str
    display_text: str
    speech_text: str
    language: Language
    audio_base64: str | None = None
    audio_mime: Literal["audio/mpeg"] | None = None
    speech_status: SpeechStatus


class TurnIssue(StrictModel):
    field: str
    code: str
    message: str


class TurnResult(StrictModel):
    transcript: str
    report: Report
    issues: list[TurnIssue] = Field(default_factory=list)
    reply: Reply


class Confirmation(StrictModel):
    token: str
    report_version: int = Field(ge=1)
    expires_at: str
    summary: Reply


class Receipt(StrictModel):
    report_id: str
    submission_round: int = Field(ge=1)
    submitted_at: str
    state: ReportState


class LookupResult(StrictModel):
    kind: LookupKind
    matches: list[Report]
    reply: Reply
    transcript: str | None = None


class ProviderCapabilities(StrictModel):
    stt: bool
    extraction: bool
    tts: bool


class SessionResult(StrictModel):
    actors: list[Actor]
    active_actor: Actor
    csrf_token: str
    provider_capabilities: ProviderCapabilities


class AudioInput(StrictModel):
    content: bytes
    mime_type: str
    filename: str = "recording.webm"


class Usage(StrictModel):
    provider: str
    elapsed_ms: int = Field(ge=0)
    input_audio_seconds: float | None = None
    synthesis_characters: int | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None


class Transcript(StrictModel):
    text: str
    usage: Usage


class AudioOutput(StrictModel):
    content: bytes
    mime_type: Literal["audio/mpeg"] = "audio/mpeg"
    usage: Usage


class DateMention(StrictModel):
    absolute_date: str | None = None
    relative_day: Literal["today", "yesterday"] | None = None
    hour: int | None = Field(default=None, ge=0, le=23)
    minute: int | None = Field(default=None, ge=0, le=59)
    period: Literal["am", "pm", "24h"] | None = None


class TurnContext(StrictModel):
    mode: Literal["report", "lookup"] = "report"
    current_fields: ReportFields | None = None
    sources: list[SourceInfo] = Field(default_factory=list)
    local_date: str
    current_question: str | None = None


class Extraction(StrictModel):
    intent: ExtractionIntent
    proposed_fields: dict[str, Any] = Field(default_factory=dict)
    date_mentions: dict[str, DateMention] = Field(default_factory=dict)
    ambiguous_fields: list[str] = Field(default_factory=list)
    evidence_spans: dict[str, str] = Field(default_factory=dict)


class VoiceGateway(Protocol):
    async def transcribe(self, audio: AudioInput, language: Language) -> Transcript: ...
    async def extract(self, transcript: str, context: TurnContext) -> Extraction: ...
    async def synthesize(self, speech_text: str, language: Language) -> AudioOutput: ...


class Presenter(Protocol):
    def render_reply(
        self, message_key: str, values: dict[str, Any], language: Language
    ) -> Reply: ...
