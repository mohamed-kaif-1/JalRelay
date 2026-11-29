from datetime import date, datetime

import pytest

from app.api.errors import ApiError
from app.contract_requests import PatchFields
from app.contracts import DateMention, ErrorCode, Extraction, ProposedFields
from app.core.reports import apply_voice_patch, patch_report, report_detail
from app.core.validation import resolve_date


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"relative_day": "yesterday", "hour": 7, "period": "am"}, "2026-11-27T07:00:00+05:30"),
        ({"relative_day": "today", "hour": 12, "period": "am"}, "2026-11-28T00:00:00+05:30"),
        ({"relative_day": "today", "hour": 12, "period": "pm"}, "2026-11-28T12:00:00+05:30"),
        ({"relative_day": "today", "hour": 14, "minute": 15}, "2026-11-28T14:15:00+05:30"),
        ({"relative_day": "today", "hour": 7}, None),
        ({"relative_day": "today", "hour": 14, "period": "am"}, None),
        ({"relative_day": "today", "hour": 7, "minute": 60, "period": "am"}, None),
        ({"absolute_date": date(2026, 11, 27), "relative_day": "today", "hour": 14}, None),
    ],
)
def test_date_resolution_uses_local_day_and_requires_clear_period(now, values, expected):
    result = resolve_date(DateMention(**values), now)
    assert result == (datetime.fromisoformat(expected) if expected else None)


def test_invalid_typed_dates_do_not_save_other_fields(database, actors, report_factory, now):
    report = report_factory()
    actor = actors["volunteer"]
    fields = PatchFields(sample_id=" 0008 ", observed_at="2026-11-27T22:30:00Z")

    with pytest.raises(ApiError) as invalid, database.transaction(write=True) as connection:
        patch_report(connection, actor, report.report_id, report.version, fields, now)

    assert invalid.value.detail.code == ErrorCode.VALIDATION_ERROR
    assert "fields.observed_at" in invalid.value.detail.field_errors
    with database.transaction() as connection:
        assert report_detail(connection, actor, report.report_id).report == report


def test_voice_keeps_valid_fields_without_overwriting_ambiguous_values(
    database, actors, report_factory, now
):
    report = report_factory()
    extraction = Extraction(
        intent="update",
        proposed_fields=ProposedFields(
            source_alias="  SCHOOL   TAP ",
            sample_id=" 0008 ",
            appearance="bad-value",
            observed_at=DateMention(relative_day="today", hour=23, period="24h"),
        ),
    )
    with database.transaction(write=True) as connection:
        updated, issues = apply_voice_patch(
            connection, actors["volunteer"], report.report_id, report.version, extraction, now
        )

    assert updated.version == report.version + 1
    assert updated.fields.sample_id == "0008"
    assert updated.fields.source_id == report.fields.source_id
    assert updated.fields.appearance == report.fields.appearance
    assert updated.fields.observed_at == report.fields.observed_at
    assert {issue.code for issue in issues} == {
        "AMBIGUOUS_SOURCE",
        "INVALID_APPEARANCE",
        "FUTURE_DATE",
    }


def test_voice_accepts_unambiguous_alias_and_preserves_valid_date(
    database, actors, report_factory, now
):
    report = report_factory()
    extraction = Extraction(
        intent="update",
        proposed_fields=ProposedFields(
            source_alias="west school tap",
            collected_at=DateMention(relative_day="today", hour=17),
            observed_at=DateMention(relative_day="today", hour=14),
        ),
    )
    with database.transaction(write=True) as connection:
        updated, issues = apply_voice_patch(
            connection, actors["volunteer"], report.report_id, report.version, extraction, now
        )

    assert updated.fields.source_id == "school-tap-west"
    assert updated.fields.collected_at == report.fields.collected_at
    assert updated.fields.observed_at == datetime.fromisoformat("2026-11-28T08:30:00Z")
    assert [(issue.field, issue.code) for issue in issues] == [
        ("collected_at", "INVALID_DATE_ORDER")
    ]
