from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest

from app.api.errors import ApiError
from app.contract_requests import PatchFields
from app.contracts import ErrorCode
from app.core.confirmation import (
    create_confirmation,
    existing_receipt,
    is_affirmation,
    submit_report,
)
from app.core.operations import save_operation
from app.core.reports import create_report, patch_report, report_detail
from app.core.security import token_hash

SESSION_SECRET = "synthetic-session-secret"


def _confirm(connection, actor, report, presenter, now, request_id=None):
    return create_confirmation(
        connection,
        actor,
        report.report_id,
        report.version,
        "en",
        presenter,
        now,
        request_id=request_id or str(uuid4()),
        session_secret=SESSION_SECRET,
    )


def test_confirmation_hash_only_replay_current_version_and_five_minute_expiry(
    database, actors, report_factory, presenter, now
):
    report = report_factory()
    actor = actors["volunteer"]
    request_id = str(uuid4())
    with database.transaction(write=True) as connection:
        confirmation = _confirm(connection, actor, report, presenter, now, request_id)
        replay = _confirm(
            connection, actor, report, presenter, now + timedelta(minutes=1), request_id
        )
        stored = connection.execute(
            "SELECT token_hash, report_version FROM confirmations"
        ).fetchone()
        operation = connection.execute(
            "SELECT payload_hash, response_json FROM request_operations"
        ).fetchone()

    assert confirmation == replay
    assert confirmation.expires_at == now + timedelta(minutes=5)
    assert tuple(stored) == (token_hash(confirmation.token), report.version)
    assert confirmation.token not in operation["response_json"]
    _, values, _ = presenter.calls[0]
    assert values["source_name"] == "East school tap"
    assert values["report"].fields.sample_id == "0072"
    assert values["report"].fields.appearance == "unclear"
    with pytest.raises(ApiError) as error, database.transaction(write=True) as connection:
        submit_report(
            connection,
            actor,
            report.report_id,
            report.version,
            confirmation.token,
            str(uuid4()),
            confirmation.expires_at,
        )
    assert error.value.detail.code == ErrorCode.CONFIRMATION_INVALID


def test_missing_fields_and_stale_confirmation_block_submission(
    database, actors, report_factory, presenter, now
):
    actor = actors["volunteer"]
    with database.transaction(write=True) as connection:
        blank = create_report(connection, actor, now)
        with pytest.raises(ApiError) as invalid:
            _confirm(connection, actor, blank, presenter, now)
        assert invalid.value.detail.code == ErrorCode.VALIDATION_ERROR
        assert "fields.sample_id" in invalid.value.detail.field_errors

    report = report_factory()
    with database.transaction(write=True) as connection:
        approval = _confirm(connection, actor, report, presenter, now)
        changed = patch_report(
            connection, actor, report.report_id, report.version, PatchFields(sample_id="0073"), now
        )
        with pytest.raises(ApiError) as stale:
            submit_report(
                connection,
                actor,
                report.report_id,
                report.version,
                approval.token,
                str(uuid4()),
                now,
            )
        assert stale.value.detail.code == ErrorCode.STALE_VERSION
        with pytest.raises(ApiError) as wrong_version:
            submit_report(
                connection,
                actor,
                report.report_id,
                changed.version,
                approval.token,
                str(uuid4()),
                now,
            )
        assert wrong_version.value.detail.code == ErrorCode.CONFIRMATION_INVALID


def test_twenty_concurrent_retries_return_one_receipt(
    database, actors, report_factory, presenter, now
):
    actor = actors["volunteer"]
    report = report_factory()
    with database.transaction(write=True) as connection:
        approvals = [_confirm(connection, actor, report, presenter, now) for _ in range(2)]

    def submit(index):
        with database.transaction(write=True) as connection:
            return submit_report(
                connection,
                actor,
                report.report_id,
                report.version,
                approvals[index % 2].token,
                str(uuid4()),
                now,
            )

    with ThreadPoolExecutor(max_workers=4) as workers:
        receipts = list(workers.map(submit, range(20)))

    assert all(receipt == receipts[0] for receipt in receipts)
    with database.transaction() as connection:
        history = report_detail(connection, actor, report.report_id).events
        assert [event.action for event in history].count("submitted") == 1
        assert connection.execute("SELECT count(*) FROM submissions").fetchone()[0] == 1


def test_aborted_submission_keeps_confirmation_report_and_history_consistent(
    database, actors, report_factory, presenter, now
):
    actor = actors["volunteer"]
    report = report_factory()
    with database.transaction(write=True) as connection:
        approval = _confirm(connection, actor, report, presenter, now)

    request_id = str(uuid4())
    with (
        pytest.raises(RuntimeError, match="rollback"),
        database.transaction(write=True) as connection,
    ):
        submit_report(
            connection, actor, report.report_id, report.version, approval.token, request_id, now
        )
        raise RuntimeError("rollback")

    with database.transaction() as connection:
        assert report_detail(connection, actor, report.report_id).report == report
        assert connection.execute("SELECT count(*) FROM submissions").fetchone()[0] == 0
        assert connection.execute("SELECT consumed_round FROM confirmations").fetchone()[0] is None

    with database.transaction(write=True) as connection:
        receipt = submit_report(
            connection, actor, report.report_id, report.version, approval.token, request_id, now
        )
        assert receipt.submission_round == 1


def test_voice_preflight_is_read_only_and_replays_before_stale(
    database, actors, report_factory, presenter, now
):
    report = report_factory()
    actor = actors["volunteer"]
    request_id = str(uuid4())
    with database.transaction(write=True) as connection:
        approval = _confirm(connection, actor, report, presenter, now)
        save_operation(connection, actor, request_id, "submit_report", "audio-a")

    with database.transaction() as connection:
        assert (
            existing_receipt(
                connection,
                actor,
                report.report_id,
                report.version,
                approval.token,
                request_id,
                now,
                payload_hash="audio-a",
            )
            is None
        )
    with database.transaction(write=True) as connection:
        receipt = submit_report(
            connection,
            actor,
            report.report_id,
            report.version,
            approval.token,
            request_id,
            now,
            payload_hash="audio-a",
        )
    with database.transaction() as connection:
        assert (
            existing_receipt(
                connection,
                actor,
                report.report_id,
                report.version,
                approval.token,
                request_id,
                now + timedelta(minutes=10),
                payload_hash="audio-a",
            )
            == receipt
        )
        with pytest.raises(ApiError) as conflict:
            existing_receipt(
                connection,
                actor,
                report.report_id,
                report.version,
                approval.token,
                request_id,
                now,
                payload_hash="audio-b",
            )
        assert conflict.value.detail.code == ErrorCode.REQUEST_ID_REUSED


@pytest.mark.parametrize(
    ("text", "language", "valid"),
    [
        (" YES   SUBMIT! ", "en", True),
        ("ஆம் சமர்ப்பிக்கவும்.", "ta", True),
        ("aama submit pannu", "tanglish", True),
        ("yes submit, change sample first", "en", False),
        ("don't submit report", "en", False),
        ("yes submit", "ta", False),
    ],
)
def test_affirmation_must_match_the_selected_language_exactly(text, language, valid):
    assert is_affirmation(text, language) == valid
