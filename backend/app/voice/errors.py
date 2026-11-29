"""Sanitized provider error definitions for Developer 2 voice adapters."""

from __future__ import annotations

import re

_SECRET_PATTERN = re.compile(r"(key|token|secret|bearer)\s*[:=]\s*\S+", re.IGNORECASE)


def sanitize_error_text(raw: str, secret: str = "") -> str:
    text = raw or "Provider request failed."
    if secret:
        text = text.replace(secret, "[REDACTED]")
    return _SECRET_PATTERN.sub("[REDACTED]", text)[:240]


class VoiceGatewayError(RuntimeError):
    """Contract-mapped error raised by Sarvam or Gemini adapters."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 503,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
