"""Regression tests for voice capability mapping, WAV encoding, and prompt building."""

import datetime
import io
import wave
import pytest
from app.contracts import ProviderCapabilities, ReportFields, SessionResult, Source, SourceNames, TurnContext
from app.api.audio import canonical_wav
from app.settings import Settings
from app.voice.gemini import GeminiExtractor


def test_provider_capabilities_contract_fields():
    """Verify ProviderCapabilities contract has transcription, extraction, synthesis."""
    caps = ProviderCapabilities(transcription=True, extraction=True, synthesis=True)
    assert caps.transcription is True
    assert caps.extraction is True
    assert caps.synthesis is True
    data = caps.model_dump()
    assert "transcription" in data
    assert "synthesis" in data


def test_wav_encoding_matches_python_wave_specification():
    """Verify that canonical 16-bit PCM WAV generated with the exact header format passes canonical_wav."""
    sample_rate = 16000
    num_samples = 8000  # 0.5 seconds
    data_size = num_samples * 2
    
    # Pack header matching wav.js
    header = bytearray(44)
    header[0:4] = b"RIFF"
    header[4:8] = (36 + data_size).to_bytes(4, "little")
    header[8:12] = b"WAVE"
    header[12:16] = b"fmt "
    header[16:20] = (16).to_bytes(4, "little")
    header[20:22] = (1).to_bytes(2, "little")  # PCM
    header[22:24] = (1).to_bytes(2, "little")  # Mono
    header[24:28] = sample_rate.to_bytes(4, "little")
    header[28:32] = (sample_rate * 2).to_bytes(4, "little")  # byte rate
    header[32:34] = (2).to_bytes(2, "little")  # block align
    header[34:36] = (16).to_bytes(2, "little")  # bit depth
    header[36:40] = b"data"
    header[40:44] = data_size.to_bytes(4, "little")
    
    samples = bytes(num_samples * 2)  # silence
    raw_wav = bytes(header) + samples
    
    # Must be accepted by wave module and canonical_wav validator
    settings = Settings()
    verified_wav = canonical_wav(raw_wav, settings)
    assert len(verified_wav) == len(raw_wav)
    with wave.open(io.BytesIO(verified_wav), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == sample_rate
        assert w.getnframes() == num_samples


def test_gemini_prompt_builder_handles_canonical_source_names():
    """Verify GeminiExtractor._build_prompt supports Source with localized SourceNames."""
    sources = [
        Source(
            source_id="community-tap",
            display_names=SourceNames(en="Community Tap", ta="ஊர் குழாய்", tanglish="oor kulai"),
            aliases=["community tap", "village tap"],
        )
    ]
    fields = ReportFields(
        source_id="community-tap",
        sample_id="0072",
        test_type="h2s_observation",
        collected_at=None,
        observed_at=None,
        appearance="blackened",
    )
    ctx = TurnContext(
        language="en",
        local_date=datetime.date(2026, 11, 29),
        sources=sources,
        current_fields=fields,
    )
    prompt = GeminiExtractor._build_prompt("Community tap sample 0072 blackened.", ctx)
    assert "community-tap" in prompt
    assert "Community Tap" in prompt
    assert "0072" in prompt
