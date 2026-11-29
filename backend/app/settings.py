"""Settings shared by the server, providers, and container entry point."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from os import environ


@dataclass(frozen=True, slots=True)
class Settings:
    database_path: str = "/data/jalrelay.sqlite3"
    origin: str = "http://localhost:3000"
    timezone: str = "Asia/Kolkata"
    sarvam_api_key: str = field(default="", repr=False)
    gemini_api_key: str = field(default="", repr=False)
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_voice: str = "ishita"
    gemini_model: str = "gemini-2.5-flash-lite"
    provider_timeout_seconds: int = 30
    max_audio_bytes: int = 5 * 1024 * 1024
    max_audio_seconds: int = 25
    max_provider_calls_per_session: int = 100
    max_provider_calls_per_day: int = 300
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = environ) -> "Settings":
        defaults = cls()
        return cls(
            database_path=env.get("JALRELAY_DATABASE_PATH", defaults.database_path),
            origin=env.get("JALRELAY_ORIGIN", defaults.origin),
            timezone=env.get("JALRELAY_TIMEZONE", defaults.timezone),
            sarvam_api_key=env.get("SARVAM_API_KEY", "").strip(),
            gemini_api_key=env.get("GEMINI_API_KEY", "").strip(),
            sarvam_stt_model=env.get("SARVAM_STT_MODEL", defaults.sarvam_stt_model),
            sarvam_tts_model=env.get("SARVAM_TTS_MODEL", defaults.sarvam_tts_model),
            sarvam_tts_voice=env.get("SARVAM_TTS_VOICE", defaults.sarvam_tts_voice),
            gemini_model=env.get("GEMINI_MODEL", defaults.gemini_model),
            provider_timeout_seconds=_positive_int(
                env, "PROVIDER_TIMEOUT_SECONDS", defaults.provider_timeout_seconds
            ),
            max_audio_bytes=_positive_int(env, "MAX_AUDIO_BYTES", defaults.max_audio_bytes),
            max_audio_seconds=_positive_int(env, "MAX_AUDIO_SECONDS", defaults.max_audio_seconds),
            max_provider_calls_per_session=_positive_int(
                env, "MAX_PROVIDER_CALLS_PER_SESSION", defaults.max_provider_calls_per_session
            ),
            max_provider_calls_per_day=_positive_int(
                env, "MAX_PROVIDER_CALLS_PER_DAY", defaults.max_provider_calls_per_day
            ),
            log_level=env.get("LOG_LEVEL", defaults.log_level).upper(),
        )


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    try:
        value = int(env.get(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be a positive integer") from None
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value
