"""Settings shared by the server, providers, and container entry point."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from os import environ
from pathlib import Path


def _load_env_file() -> dict[str, str]:
    loaded = {}
    for candidate in (Path(".env"), Path(__file__).resolve().parent.parent / ".env"):
        if candidate.is_file():
            try:
                for line in candidate.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("'\"")
                        if k:
                            loaded[k] = v
            except OSError:
                return loaded
            break
    return loaded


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
    gemini_model: str = "gemini-3.5-flash-lite"
    provider_timeout_seconds: int = 30
    max_audio_bytes: int = 5 * 1024 * 1024
    max_audio_seconds: int = 25
    max_provider_calls_per_session: int = 100
    max_provider_calls_per_day: int = 300
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        file_env = _load_env_file()
        current_env = environ if env is None else env
        merged = {**file_env, **current_env}
        defaults = cls()
        return cls(
            database_path=_non_empty(merged, "JALRELAY_DATABASE_PATH", defaults.database_path),
            origin=_non_empty(merged, "JALRELAY_ORIGIN", defaults.origin),
            timezone=_non_empty(merged, "JALRELAY_TIMEZONE", defaults.timezone),
            sarvam_api_key=merged.get("SARVAM_API_KEY", "").strip(),
            gemini_api_key=merged.get("GEMINI_API_KEY", "").strip(),
            sarvam_stt_model=_non_empty(merged, "SARVAM_STT_MODEL", defaults.sarvam_stt_model),
            sarvam_tts_model=_non_empty(merged, "SARVAM_TTS_MODEL", defaults.sarvam_tts_model),
            sarvam_tts_voice=_non_empty(merged, "SARVAM_TTS_VOICE", defaults.sarvam_tts_voice),
            gemini_model=_non_empty(merged, "GEMINI_MODEL", defaults.gemini_model),
            provider_timeout_seconds=_positive_int(
                merged, "PROVIDER_TIMEOUT_SECONDS", defaults.provider_timeout_seconds
            ),
            max_audio_bytes=_positive_int(merged, "MAX_AUDIO_BYTES", defaults.max_audio_bytes),
            max_audio_seconds=_positive_int(
                merged, "MAX_AUDIO_SECONDS", defaults.max_audio_seconds
            ),
            max_provider_calls_per_session=_positive_int(
                merged, "MAX_PROVIDER_CALLS_PER_SESSION", defaults.max_provider_calls_per_session
            ),
            max_provider_calls_per_day=_positive_int(
                merged, "MAX_PROVIDER_CALLS_PER_DAY", defaults.max_provider_calls_per_day
            ),
            log_level=_non_empty(merged, "LOG_LEVEL", defaults.log_level).upper(),
        )


def _non_empty(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name, "").strip()
    return value if value else default


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer") from None
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value
