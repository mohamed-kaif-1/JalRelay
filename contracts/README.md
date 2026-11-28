# Shared API contract

Version `1.0.0` was acknowledged by both developers and verified at `8d699819842f6455a0d01d242f2005b2022aaf58`.

- All API routes use `/api/v1` and return the shared success or error envelope. Health is available at `/healthz`.
- Report detail returns `data.report` and chronological `data.events`. Voice lookup adds `data.transcript` to the typed lookup response.
- Session capabilities are `transcription`, `extraction`, and `synthesis`. Source display names are keyed by `ta`, `en`, and `tanglish`. The session cookie is `jalrelay_session` and browser writes use `X-CSRF-Token` after bootstrap.
- JSON and multipart requests reject unknown fields. Each entry in `error.field_errors` holds a list of messages. Typed and voice submission return the same receipt shape, including successful replay.
- Voice turns and voice submission use an `audio/wav` multipart part containing PCM WAV. The default limits are 25 seconds and 5 MiB of audio.

The [OpenAPI document](openapi.json) defines request and response fields. The [fixtures](fixtures/) provide representative response bodies. Regenerate OpenAPI with `python -m contracts.export_openapi` and run `python -m pytest tests/contracts` after an agreed change.

## Presenter integration

- `confirmation_summary` receives the report, localized source name, supported voice affirmations, and local timezone.
- `lookup_none`, `lookup_one`, and `lookup_multiple` receive matches, a single report when available, and its outstanding coordinator message when applicable.
- `turn_applied`, `turn_clarify`, and `turn_cancelled` receive the current report, validation issues, and fields that need clarification.
