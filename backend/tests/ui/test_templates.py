"""Tests for multilingual presenter templates (D2-2 TDD)."""

from __future__ import annotations

import pytest

from app.presentation.messages import JalRelayPresenter


@pytest.mark.parametrize("language", ["en", "ta", "tanglish"])
def test_confirmation_summary_preserves_leading_zero_and_canonical_dates(language: str) -> None:
    presenter = JalRelayPresenter()
    reply = presenter.render_reply(
        "confirmation_summary",
        {
            "sample_id": "0072",
            "source_name": "School Entrance Tap",
            "collected_at": "2026-11-27T01:30:00Z",
            "observed_at": "2026-11-28T02:30:00Z",
            "appearance": "blackened",
        },
        language,  # type: ignore[arg-type]
    )
    assert "0072" in reply.display_text
    assert "0072" in reply.speech_text
    assert "2026-11-27 07:00 IST" in reply.display_text
    assert "2026-11-27 07:00 IST" in reply.speech_text
    assert "2026-11-28 08:00 IST" in reply.display_text
    assert "2026-11-28 08:00 IST" in reply.speech_text
    assert reply.speech_status == "not_requested"


def test_tanglish_display_is_romanized_and_speech_uses_native_tamil_script() -> None:
    presenter = JalRelayPresenter()
    reply = presenter.render_reply(
        "submitted",
        {"report_id": "rep-0072", "sample_id": "0072", "submission_round": 1},
        "tanglish",
    )
    assert reply.display_text.isascii()
    assert "0072" in reply.display_text
    assert any("\u0b80" <= ch <= "\u0bff" for ch in reply.speech_text)
    assert "0072" in reply.speech_text


def test_tamil_uses_native_tamil_script_in_both_display_and_speech() -> None:
    presenter = JalRelayPresenter()
    reply = presenter.render_reply(
        "needs_information",
        {"report_id": "rep-0041", "sample_id": "0041", "reason": "Verify daylight color"},
        "ta",
    )
    assert any("\u0b80" <= ch <= "\u0bff" for ch in reply.display_text)
    assert any("\u0b80" <= ch <= "\u0bff" for ch in reply.speech_text)
    assert "0041" in reply.display_text and "0041" in reply.speech_text


def test_missing_fields_clarification_and_lookup_none_render_cleanly() -> None:
    presenter = JalRelayPresenter()
    missing = presenter.render_reply(
        "missing_fields", {"missing": ["source_id", "observed_at"]}, "en"
    )
    assert "source" in missing.display_text.lower()
    clarify = presenter.render_reply(
        "clarify_source",
        {"candidates": ["School Kitchen Tap", "School Entrance Tap"]},
        "en",
    )
    assert "School Kitchen Tap" in clarify.display_text
    assert "School Entrance Tap" in clarify.display_text
    none_reply = presenter.render_reply("lookup_none", {"query": "0099"}, "en")
    assert "0099" in none_reply.display_text
    assert "no matching" in none_reply.display_text.lower()
