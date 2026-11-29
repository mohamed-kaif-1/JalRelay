from datetime import date

from app.contracts import LookupFields
from app.core.lookup import find_reports, lookup_kind, lookup_reply


def test_lookup_counts_local_dates_and_stored_presenter_values(
    database, actors, report_factory, presenter, now
):
    first = report_factory(source_id="school-tap-east")
    second = report_factory(source_id="school-tap-west")
    report_factory(actor="second_volunteer")
    report_factory(actor="foreign_volunteer")
    actor = actors["volunteer"]
    timezone = now.tzinfo

    with database.transaction() as connection:
        none = find_reports(connection, actor, LookupFields(sample_id="72"), timezone)
        multiple = find_reports(connection, actor, LookupFields(sample_id="0072"), timezone)
        one = find_reports(
            connection,
            actor,
            LookupFields(
                sample_id="0072",
                source_id="school-tap-west",
                collected_date=date(2026, 11, 28),
            ),
            timezone,
        )
        previous_date = find_reports(
            connection,
            actor,
            LookupFields(
                report_id=second.report_id,
                collected_date=date(2026, 11, 27),
            ),
            timezone,
        )

    assert {report.report_id for report in multiple} == {first.report_id, second.report_id}
    assert one == [second]
    assert previous_date == []
    assert [lookup_kind(result) for result in (none, one, multiple)] == ["none", "one", "multiple"]
    assert lookup_reply(one, "en", presenter).message_key == "lookup_one"
    assert presenter.calls[0][1]["report"].latest_event == second.latest_event
