"""Composed VoiceGateway implementation for JalRelay (Developer 2)."""

from __future__ import annotations

from app.voice.contracts_compat import (
    AudioInput,
    AudioOutput,
    Extraction,
    Language,
    Transcript,
    TurnContext,
)
from app.voice.gemini import GeminiExtractor
from app.voice.sarvam import SarvamClient


class JalRelayVoiceGateway:
    """Implements D1's VoiceGateway protocol with Sarvam and Gemini adapters."""

    def __init__(
        self,
        *,
        sarvam: SarvamClient | None = None,
        gemini: GeminiExtractor | None = None,
    ) -> None:
        self._sarvam = sarvam or SarvamClient()
        self._gemini = gemini or GeminiExtractor()

    def capabilities(self) -> dict[str, bool]:
        return {
            "stt": self._sarvam.is_configured,
            "extraction": self._gemini.is_configured,
            "tts": self._sarvam.is_configured,
        }

    async def transcribe(self, audio: AudioInput, language: Language) -> Transcript:
        return await self._sarvam.transcribe(audio, language)

    async def extract(self, transcript: str, context: TurnContext) -> Extraction:
        extraction, _usage = await self._gemini.extract_with_usage(transcript, context)
        return extraction

    async def synthesize(self, speech_text: str, language: Language) -> AudioOutput:
        return await self._sarvam.synthesize(speech_text, language)
