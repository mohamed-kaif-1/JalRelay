"""Validate typed changes atomically and keep independent safe voice proposals."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from unicodedata import normalize

from pydantic import TypeAdapter, ValidationError

from app.contract_requests import PatchFields
from app.contracts import DateMention, Extraction, FieldIssue, ReportFields, SampleId, Source

FIELD_NAMES = ("source_id", "sample_id", "collected_at", "observed_at", "appearance")
DATE_FIELDS = ("collected_at", "observed_at")
APPEARANCES = {"blackened", "unchanged", "unclear"}
SAMPLE_ID = TypeAdapter(SampleId)


@dataclass(frozen=True)
class PatchResult:
    fields: ReportFields
    issues: list[FieldIssue]


def missing_fields(fields: ReportFields) -> list[str]:
    return [field for field in FIELD_NAMES if getattr(fields, field) is None]


def validate_patch(
    current: ReportFields,
    proposed: PatchFields,
    local_now: datetime,
    sources: list[Source],
) -> PatchResult:
    changes = proposed.model_dump(exclude_unset=True)
    issues = []
    if changes.get("source_id") is not None and not any(
        source.source_id == changes["source_id"] for source in sources
    ):
        issues.append(_issue("source_id", "UNKNOWN_SOURCE", "Choose a source from the directory."))

    for field in DATE_FIELDS:
        value = changes.get(field)
        if value is not None and value > local_now:
            issues.append(_issue(field, "FUTURE_DATE", "This time cannot be in the future."))

    candidate = ReportFields.model_validate(current.model_dump() | changes)
    if _reversed_times(candidate.collected_at, candidate.observed_at):
        field = "observed_at" if "observed_at" in changes else "collected_at"
        issues.append(_ordering_issue(field))
    return PatchResult(current if issues else candidate, issues)


def validate_voice_patch(
    current: ReportFields,
    extraction: Extraction,
    local_now: datetime,
    sources: list[Source],
) -> PatchResult:
    if extraction.intent != "update":
        return PatchResult(current, [])
    proposal = extraction.proposed_fields
    ambiguous = {
        "source_id" if field == "source_alias" else field for field in extraction.ambiguous_fields
    }
    issues = [
        _issue(field, "AMBIGUOUS_VALUE", "Please clarify this field.")
        for field in FIELD_NAMES
        if field in ambiguous
    ]
    changes = {}
    if "source_id" not in ambiguous and (proposal.source_id or proposal.source_alias):
        source_id, source_issue = _resolve_source(
            proposal.source_id, proposal.source_alias, sources
        )
        if source_issue is not None:
            issues.append(source_issue)
        else:
            changes["source_id"] = source_id

    if proposal.sample_id is not None and "sample_id" not in ambiguous:
        try:
            changes["sample_id"] = SAMPLE_ID.validate_python(proposal.sample_id)
        except ValidationError:
            issues.append(_issue("sample_id", "INVALID_SAMPLE_ID", "Use 1 to 40 characters."))

    if proposal.appearance is not None and "appearance" not in ambiguous:
        appearance = _normalized(proposal.appearance)
        if appearance in APPEARANCES:
            changes["appearance"] = appearance
        else:
            issues.append(_issue("appearance", "INVALID_APPEARANCE", "Clarify the appearance."))

    for field in DATE_FIELDS:
        mention = getattr(proposal, field)
        if mention is None or field in ambiguous:
            continue
        value = resolve_date(mention, local_now)
        if value is None:
            issues.append(_issue(field, "AMBIGUOUS_DATE", "Clarify the date and time."))
        elif value > local_now:
            issues.append(_issue(field, "FUTURE_DATE", "This time cannot be in the future."))
        else:
            changes[field] = value

    issues.extend(_prune_inconsistent_times(current, changes))
    return PatchResult(ReportFields.model_validate(current.model_dump() | changes), issues)


def resolve_date(mention: DateMention, local_now: datetime) -> datetime | None:
    local_date = mention.absolute_date
    if mention.relative_day is not None:
        day_offset = 1 if mention.relative_day == "yesterday" else 0
        relative_date = local_now.date() - timedelta(days=day_offset)
        if local_date is not None and local_date != relative_date:
            return None
        local_date = relative_date

    hour = mention.hour
    minute = mention.minute if mention.minute is not None else 0
    if local_date is None or hour is None or not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    if mention.period in {"am", "pm"}:
        if not 1 <= hour <= 12:
            return None
        hour = (hour % 12) + (12 if mention.period == "pm" else 0)
    elif mention.period is None and hour < 13:
        return None
    return datetime.combine(local_date, time(hour, minute), tzinfo=local_now.tzinfo)


def _normalized(text: str) -> str:
    return " ".join(normalize("NFC", text).casefold().split())


def _resolve_source(
    offered_id: str | None, alias: str | None, sources: list[Source]
) -> tuple[str | None, FieldIssue | None]:
    known = {source.source_id for source in sources}
    if alias:
        alias_key = _normalized(alias)
        matches = {
            source.source_id
            for source in sources
            if alias_key
            in {
                _normalized(value)
                for value in (
                    source.source_id,
                    *source.aliases,
                    *source.display_names.model_dump().values(),
                )
            }
        }
        if len(matches) > 1 or (offered_id and matches and offered_id not in matches):
            return None, _issue("source_id", "AMBIGUOUS_SOURCE", "Choose the exact source.")
        return (next(iter(matches)), None) if matches else _unknown_source()
    return (offered_id, None) if offered_id in known else _unknown_source()


def _unknown_source() -> tuple[None, FieldIssue]:
    return None, _issue("source_id", "UNKNOWN_SOURCE", "Choose a source from the directory.")


def _reversed_times(collected: datetime | None, observed: datetime | None) -> bool:
    return collected is not None and observed is not None and observed < collected


def _prune_inconsistent_times(current: ReportFields, changes: dict) -> list[FieldIssue]:
    collected = changes.get("collected_at", current.collected_at)
    observed = changes.get("observed_at", current.observed_at)
    if not _reversed_times(collected, observed):
        return []
    proposed = set(DATE_FIELDS) & changes.keys()
    # Keep the independent proposal if only one is consistent with the previously saved pair.
    conflicts = {
        field
        for field, invalid in (
            ("collected_at", _reversed_times(collected, current.observed_at)),
            ("observed_at", _reversed_times(current.collected_at, observed)),
        )
        if invalid and field in proposed
    }
    rejected = conflicts or proposed
    for field in rejected:
        del changes[field]
    return [_ordering_issue(field) for field in DATE_FIELDS if field in rejected]


def _ordering_issue(field: str) -> FieldIssue:
    return _issue(field, "INVALID_DATE_ORDER", "Observation cannot precede collection.")


def _issue(field: str, code: str, message: str) -> FieldIssue:
    return FieldIssue(field=field, code=code, message=message)
