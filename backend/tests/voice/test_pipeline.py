"""Pipeline tests for JalRelayVoiceGateway and corpus fixture validation."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path

import httpx

from app.voice.gemini import GeminiExtractor
from app.voice.pipeline import JalRelayVoiceGateway
from app.voice.sarvam import SarvamClient
from tests.support.provisional_contracts import AudioInput, SourceInfo, TurnContext


def test_gateway_implements_contract_and_reports_capabilities() -> None:
    sarvam_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json=(
                {"request_id": "1", "transcript": "Sample 0072 blackened"}
                if str(req.url).endswith("/speech-to-text")
                else {"request_id": "2", "audios": [base64.b64encode(b"mp3").decode("ascii")]}
            ),
        )
    )
    gemini_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "intent": "update",
                                            "proposed_fields": {
                                                "sample_id": "0072",
                                                "appearance": "blackened",
                                            },
                                            "date_mentions": {},
                                            "ambiguous_fields": [],
                                            "evidence_spans": {"sample_id": "0072"},
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 20},
            },
        )
    )

    async def _run() -> None:
        gw = JalRelayVoiceGateway(
            sarvam=SarvamClient(
                api_key="k1", http_client=httpx.AsyncClient(transport=sarvam_transport)
            ),
            gemini=GeminiExtractor(
                api_key="k2", http_client=httpx.AsyncClient(transport=gemini_transport)
            ),
        )
        assert gw.capabilities() == {"stt": True, "extraction": True, "tts": True}
        tr = await gw.transcribe(AudioInput(content=b"abc", mime_type="audio/webm"), "en")
        ex = await gw.extract(
            tr.text,
            TurnContext(
                local_date="2026-11-28",
                sources=[SourceInfo(source_id="s1", display_name="Well")],
            ),
        )
        au = await gw.synthesize("Confirmed 0072.", "en")
        assert tr.text == "Sample 0072 blackened"
        assert ex.proposed_fields["sample_id"] == "0072"
        assert au.mime_type == "audio/mpeg"

    asyncio.run(_run())


def test_synthetic_corpus_fixtures_cover_30_utterances_6_journeys_10_corrections() -> None:
    fixtures_dir = Path(__file__).resolve().parent / "fixtures"
    utt = json.loads((fixtures_dir / "corpus_utterances.json").read_text(encoding="utf-8"))
    jc = json.loads(
        (fixtures_dir / "corpus_journeys_and_corrections.json").read_text(encoding="utf-8")
    )
    assert len(utt["utterances"]) == 30
    for lang in ("en", "ta", "tanglish"):
        items = [u for u in utt["utterances"] if u["language"] == lang]
        assert len(items) == 10
        assert {u["speaker_id"] for u in items} == {"spk_a", "spk_b"}
    assert len(jc["journeys"]) == 6
    assert len(jc["corrections"]) == 10
