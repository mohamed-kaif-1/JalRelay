from datetime import timedelta
from uuid import uuid4

import pytest

from app.api.errors import ApiError
from app.contract_requests import PatchFields
from app.contracts import ErrorCode
from app.core.confirmation import create_confirmation, submit_report
from app.core.lookup import lookup_reply, outstanding_request
from app.core.reports import list_reports, patch_report, report_detail, review_report


def test_lookup_visibility_respects_roles_and_workspaces(database, actors, report_factory):
    report = report_factory()
    second = report_factory(actor="second_volunteer")
    foreign = report_factory(actor="foreign_volunteer")
    with database.transaction() as connection:
        assert list_reports(connection, actors["volunteer"]) == [report]
        assert list_reports(connection, actors["second_volunteer"]) == [second]
        assert list_reports(connection, actors["coordinator"]) == []
        assert list_reports(connection, actors["foreign_volunteer"]) == [foreign]
        for role in ("second_volunteer", "coordinator", "foreign_volunteer", "foreign_coordinator"):
            with pytest.raises(ApiError) as invisible:
                report_detail(connection, actors[role], report.report_id)
            assert invisible.value.detail.code == ErrorCode.NOT_FOUND


def test_review_correction_and_new_round_keep_report_and_history(
    database, actors, report_factory, presenter, now
):
    report = report_factory()
    volunteer = actors["volunteer"]
    coordinator = actors["coordinator"]

    def confirm_and_submit(connection, draft, clock):
        approval = create_confirmation(
            connection,
            volunteer,
            draft.report_id,
            draft.version,
            "en",
            presenter,
            clock,
            request_id=str(uuid4()),
            session_secret="synthetic-session",
        )
        return submit_report(
            connection,
            volunteer,
            draft.report_id,
            draft.version,
            approval.token,
            str(uuid4()),
            clock,
        )

    with database.transaction(write=True) as connection:
        first = confirm_and_submit(connection, report, now)
        previous = report_detail(connection, coordinator, report.report_id).report
        with pytest.raises(ApiError) as forbidden:
            review_report(
                connection, volunteer, report.report_id, previous.version, "accept", None, now
            )
        assert forbidden.value.detail.code == ErrorCode.ROLE_FORBIDDEN
        with pytest.raises(ApiError) as no_reason:
            review_report(
                connection,
                coordinator,
                report.report_id,
                previous.version,
                "request_information",
                "  ",
                now,
            )
        assert no_reason.value.detail.code == ErrorCode.VALIDATION_ERROR
        needs_info = review_report(
            connection,
            coordinator,
            report.report_id,
            previous.version,
            "request_information",
            " Check the time. ",
            now + timedelta(seconds=1),
        )
        corrected = patch_report(
            connection,
            volunteer,
            report.report_id,
            needs_info.version,
            PatchFields(observed_at="2026-11-28T07:00:00Z"),
            now + timedelta(seconds=2),
        )
        pending = outstanding_request(connection, volunteer, corrected)
        assert corrected.latest_event.action == "updated"
        assert pending == needs_info.latest_event
        lookup_reply([corrected], "en", presenter, outstanding=pending)
        assert presenter.calls[-1][1]["outstanding"].reason == "Check the time."
        second = confirm_and_submit(connection, corrected, now + timedelta(seconds=3))
        accepted = review_report(
            connection,
            coordinator,
            report.report_id,
            corrected.version + 1,
            "accept",
            None,
            now + timedelta(seconds=4),
        )
        again = review_report(
            connection,
            coordinator,
            report.report_id,
            accepted.version,
            "accept",
            None,
            now + timedelta(seconds=5),
        )
        with pytest.raises(ApiError) as immutable:
            patch_report(
                connection,
                volunteer,
                accepted.report_id,
                accepted.version,
                PatchFields(sample_id="0000"),
                now,
            )
        assert immutable.value.detail.code == ErrorCode.INVALID_STATE

    assert first.report_id == second.report_id == accepted.report_id
    assert second.submission_round == first.submission_round + 1
    assert accepted == again
    with database.transaction() as connection:
        detail = report_detail(connection, volunteer, report.report_id)
        assert detail.report == accepted
        assert [event.action for event in detail.events] == [
            "created",
            "updated",
            "submitted",
            "request_information",
            "updated",
            "submitted",
            "accept",
        ]
        assert detail.events[3].reason == "Check the time."
        assert detail.events[-1].actor_name == coordinator.actor.display_name
        assert [event.occurred_at for event in detail.events] == sorted(
            event.occurred_at for event in detail.events
        )


def test_report_and_event_stay_atomic_after_rollback(database, actors, report_factory, now):
    report = report_factory()
    actor = actors["volunteer"]
    with (
        pytest.raises(RuntimeError, match="failed downstream"),
        database.transaction(write=True) as connection,
    ):
        patch_report(
            connection, actor, report.report_id, report.version, PatchFields(sample_id="0073"), now
        )
        raise RuntimeError("failed downstream")

    with database.transaction() as connection:
        detail = report_detail(connection, actor, report.report_id)
        assert detail.report == report
        assert len(detail.events) == 2
