"""Contract compatibility bridge for voice adapters.

Uses Developer 1's app.contracts when available and falls back to
PROVISIONAL_PRE_D1_0 contracts until D1-0 baseline is merged.
"""

from __future__ import annotations

try:
    from app.contracts import (  # type: ignore[import-not-found]
        AudioInput,
        AudioOutput,
        DateMention,
        Extraction,
        Language,
        Transcript,
        TurnContext,
        Usage,
        VoiceGateway,
    )
except ImportError:
    from tests.support.provisional_contracts import (
        AudioInput,
        AudioOutput,
        DateMention,
        Extraction,
        Language,
        Transcript,
        TurnContext,
        Usage,
        VoiceGateway,
    )

__all__ = [
    "AudioInput",
    "AudioOutput",
    "DateMention",
    "Extraction",
    "Language",
    "Transcript",
    "TurnContext",
    "Usage",
    "VoiceGateway",
]
