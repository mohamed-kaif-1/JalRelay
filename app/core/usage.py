"""Voice concurrency, persistent quotas, and provider error boundaries."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from threading import Lock
from typing import TypeVar
from zoneinfo import ZoneInfo

import httpx

from app.api.errors import ApiError
from app.contracts import ErrorCode, Usage
from app.core.security import SessionActor
from app.settings import Settings
from app.storage.database import Database

Output = TypeVar("Output")
LOGGER = logging.getLogger("uvicorn.error.jalrelay.providers")


class VoiceLimits:
    def __init__(self, settings: Settings, database: Database, timezone: ZoneInfo) -> None:
        self.settings = settings
        self.database = database
        self.timezone = timezone
        self.pending: set[str] = set()
        self.lock = Lock()
        LOGGER.setLevel(settings.log_level)

    @contextmanager
    def one_turn(self, actor: SessionActor) -> Iterator[None]:
        with self.lock:
            if actor.token_hash in self.pending:
                raise ApiError(
                    ErrorCode.USAGE_LIMIT, "Wait for the active voice request.", retryable=True
                )
            self.pending.add(actor.token_hash)
        try:
            yield
        finally:
            with self.lock:
                self.pending.remove(actor.token_hash)

    def spend(self, actor: SessionActor, provider: str) -> None:
        today = datetime.now(self.timezone).date().isoformat()
        limits = (
            ("session", actor.token_hash, self.settings.max_provider_calls_per_session),
            ("provider_day", f"{provider}:{today}", self.settings.max_provider_calls_per_day),
        )
        with self.database.transaction(write=True) as connection:
            for kind, key, limit in limits:
                spent = connection.execute(
                    """
                    INSERT INTO usage_counters (kind, counter_key, call_count)
                    VALUES (?, ?, 1)
                    ON CONFLICT (kind, counter_key) DO UPDATE SET call_count = call_count + 1
                    WHERE call_count < ?
                    """,
                    (kind, key, limit),
                )
                if spent.rowcount != 1:
                    raise ApiError(ErrorCode.USAGE_LIMIT, "The voice usage limit has been reached.")

    async def invoke(
        self,
        actor: SessionActor,
        provider: str,
        operation: str,
        call: Callable[[], Awaitable[Output]],
    ) -> Output:
        self.spend(actor, provider)
        start = asyncio.get_running_loop().time()
        outcome = "ok"
        usage = None
        try:
            async with asyncio.timeout(self.settings.provider_timeout_seconds):
                result = await call()
            measurements = getattr(result, "usage", None)
            if isinstance(measurements, Usage):
                usage = measurements
            return result
        except (TimeoutError, httpx.TimeoutException) as error:
            outcome = ErrorCode.PROVIDER_TIMEOUT
            raise ApiError(outcome, "The voice provider timed out.", retryable=True) from error
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 429:
                outcome = ErrorCode.USAGE_LIMIT
                raise ApiError(
                    outcome, "The voice provider usage limit has been reached."
                ) from error
            outcome = ErrorCode.PROVIDER_UNAVAILABLE
            raise ApiError(outcome, "The voice provider is unavailable.", retryable=True) from error
        except ApiError as error:
            outcome = error.detail.code
            message = {
                ErrorCode.KEY_NOT_SET: "Voice is unavailable. Use the typed form.",
                ErrorCode.USAGE_LIMIT: "The voice provider usage limit has been reached.",
                ErrorCode.PROVIDER_TIMEOUT: "The voice provider timed out.",
            }.get(outcome)
            if message is None:
                outcome = ErrorCode.PROVIDER_UNAVAILABLE
                message = "The voice provider is unavailable."
            retryable = outcome in {ErrorCode.PROVIDER_UNAVAILABLE, ErrorCode.PROVIDER_TIMEOUT}
            raise ApiError(outcome, message, retryable=retryable) from error
        except Exception as error:
            outcome = ErrorCode.PROVIDER_UNAVAILABLE
            raise ApiError(outcome, "The voice provider is unavailable.", retryable=True) from error
        finally:
            elapsed_ms = round((asyncio.get_running_loop().time() - start) * 1000)
            LOGGER.info(
                "provider=%s operation=%s result=%s elapsed_ms=%s audio_seconds=%s "
                "synthesis_characters=%s input_tokens=%s output_tokens=%s",
                provider,
                operation,
                outcome,
                elapsed_ms,
                usage.input_audio_seconds if usage is not None else None,
                usage.synthesis_characters if usage is not None else None,
                usage.input_tokens if usage is not None else None,
                usage.output_tokens if usage is not None else None,
            )
