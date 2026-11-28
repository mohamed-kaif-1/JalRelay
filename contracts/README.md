# Shared API contract

Version `1.0.0` is a review candidate until the Docker checks pass and both developers acknowledge the same commit.

- All API routes use `/api/v1` and return the shared success or error envelope. Health is available at `/healthz`.
- Report detail returns `data.report` and chronological `data.events`. Voice lookup adds `data.transcript` to the typed lookup response.
- Session capabilities are `transcription`, `extraction`, and `synthesis`. Source display names are keyed by `ta`, `en`, and `tanglish`. The session cookie is `jalrelay_session` and browser writes use `X-CSRF-Token` after bootstrap.
- JSON and multipart requests reject unknown fields. Each entry in `error.field_errors` holds a list of messages. Typed and voice submission return the same receipt shape, including successful replay.
- Voice turns and voice submission use an `audio/wav` multipart part containing PCM WAV. The default limits are 25 seconds and 5 MiB of audio.

The [OpenAPI document](openapi.json) defines request and response fields. The [fixtures](fixtures/) provide representative response bodies. Regenerate OpenAPI with `python -m contracts.export_openapi` and run `python -m pytest tests/contracts` after an agreed change.
