"""Live provider smoke and 30-utterance corpus tests (requires live API keys).

Excluded from offline runs via `-m "not live"`.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from app.voice.pipeline import JalRelayVoiceGateway
from tests.support.provisional_contracts import SourceInfo, TurnContext

pytestmark = pytest.mark.live


def _require_live_keys() -> None:
    if not os.getenv("SARVAM_API_KEY") or not os.getenv("GEMINI_API_KEY"):
        pytest.skip("SARVAM_API_KEY and GEMINI_API_KEY are required for live provider tests.")


def test_live_provider_smoke_extraction_and_tts() -> None:
    _require_live_keys()
    gw = JalRelayVoiceGateway()
    ctx = TurnContext(
        mode="report",
        local_date="2026-11-28",
        sources=[
            SourceInfo(
                source_id="src_school_kitchen",
                display_name="School Kitchen Tap",
                aliases=["school tap"],
            ),
            SourceInfo(
                source_id="src_school_entrance",
                display_name="School Entrance Tap",
                aliases=["school tap"],
            ),
        ],
    )

    async def _run() -> None:
        ex = await gw.extract(
            "School entrance tap sample 0072 yesterday 7 am observed today 8 am blackened.", ctx
        )
        sample_id = getattr(ex.proposed_fields, "sample_id", None) or (
            ex.proposed_fields.get("sample_id") if isinstance(ex.proposed_fields, dict) else None
        )
        assert sample_id == "0072"
        au = await gw.synthesize("Sample 0072 confirmed.", "en")
        assert len(au.content) > 100
        assert au.mime_type == "audio/mpeg"

    asyncio.run(_run())


def test_live_30_utterance_extraction_corpus() -> None:
    _require_live_keys()
    fixtures_dir = Path(__file__).resolve().parent / "fixtures"
    corpus = json.loads((fixtures_dir / "corpus_utterances.json").read_text(encoding="utf-8"))
    sources = [
        SourceInfo(
            source_id="src_school_kitchen",
            display_name="School Kitchen Tap",
            aliases=["school tap", "பள்ளிக்கூட குழாய்"],
        ),
        SourceInfo(
            source_id="src_school_entrance",
            display_name="School Entrance Tap",
            aliases=["school tap", "பள்ளிக்கூட குழாய்"],
        ),
        SourceInfo(
            source_id="src_panchayat_well",
            display_name="Panchayat Open Well",
            aliases=["panchayat well", "open well", "பஞ்சாயத்து திறந்த கிணறு"],
        ),
        SourceInfo(
            source_id="src_temple_bore",
            display_name="Temple Road Borewell",
            aliases=["temple borewell", "கோவில் தெரு போர்வெல்"],
        ),
        SourceInfo(
            source_id="src_east_tank",
            display_name="East Street Overhead Tank",
            aliases=["overhead tank", "கிழக்கு தெரு மேல்நிலை தொட்டி"],
        ),
    ]
    ctx = TurnContext(mode="report", local_date="2026-11-28", sources=sources)
    gw = JalRelayVoiceGateway()

    async def _run() -> dict[str, int]:
        scores = {"en": 0, "ta": 0, "tanglish": 0}
        for case in corpus["utterances"]:
            ex = await gw.extract(case["utterance"], ctx)
            exp = case["expected"]
            ok = ex.intent == exp["intent"]
            if "sample_id" in exp:
                sid = getattr(ex.proposed_fields, "sample_id", None) or (
                    ex.proposed_fields.get("sample_id")
                    if isinstance(ex.proposed_fields, dict)
                    else None
                )
                ok = ok and sid == exp["sample_id"]
            if "appearance" in exp:
                app_val = getattr(ex.proposed_fields, "appearance", None) or (
                    ex.proposed_fields.get("appearance")
                    if isinstance(ex.proposed_fields, dict)
                    else None
                )
                ok = ok and app_val == exp["appearance"]
            if ok:
                scores[case["language"]] += 1
        return scores

    scores = asyncio.run(_run())
    for lang, passed in scores.items():
        assert passed >= 9, f"{lang} corpus scored {passed}/10 (< 9/10 gate)"
