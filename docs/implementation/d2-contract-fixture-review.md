# JalRelay Contract & Fixture Review (Pre-Baseline D2)

**Contract Reviewed:** `shared-contracts.md` (`1.0.0`), `refined-prd.md` (`0.2`), `threat-model.md`, `developer-1-plan.md`, `developer-2-plan.md`
**Status:** Pre-baseline review complete; awaiting D1-0 baseline SHA (`app/contracts.py`, `contracts/openapi.json`, canonical fixtures) for formal D2 acknowledgement.

---

## 1. Verified Upstream Provider Compatibility Findings

Checked official documentation on 2026-11-28 (no live API keys present yet; live account smoke tests remain required in D2-1):

1. **Sarvam TTS Default Format vs Contract (`audio/mpeg`):**
   - `shared-contracts.md` specifies `Reply.audio_mime` as `nullable (audio/mpeg)`.
   - Official Sarvam `/text-to-speech` REST docs default to **WAV** when `output_audio_codec` is omitted.
   - **D2-1 Action:** `app/voice/sarvam.py` MUST explicitly send `"output_audio_codec": "mp3"` in the JSON request body to `POST https://api.sarvam.ai/text-to-speech` (with `model="bulbul:v3"`, `speaker="ishita"` lowercase, and `language_code="ta-IN"` or `"en-IN"`), and decode `audios[0]` from base64 while returning `audio_mime="audio/mpeg"`.
2. **Sarvam STT (`saaras:v4`) Mode Mapping & Domain Biasing:**
   - Official Sarvam `/speech-to-text` REST docs support `model="saaras:v4"` (up to 30s; app enforces 25s / 5 MiB) and modes `transcribe`, `translate`, `verbatim`, `translit`, `codemix`.
   - `en` -> `mode="transcribe"`, `language_code="en-IN"`.
   - `ta` -> `mode="transcribe"`, `language_code="ta-IN"` (retains Tamil script + English technical terms per PRD).
   - `tanglish` -> verify `mode="translit"` vs `mode="codemix"` during D2-1 live probe (`translit` guarantees Romanized output for Tanglish display, whereas `codemix` may mix scripts). Pass `keyterms` (Saaras v4 supported) for seeded source names and `H2S`, `vial`, `blackened`, `unchanged`, `unclear`.
   - Note: Synchronous Sarvam REST STT returns `request_id`, `transcript`, `language_code`, `language_probability` — it does **not** guarantee `audio_duration` in REST responses (unlike WS streaming). Per `shared-contracts.md` ("do not invent unavailable counters"), D2 will measure local/container audio duration only if safely parsed or leave provider-unavailable counters `None`, never fabricating tokens/duration.
3. **Gemini Structured Output (`gemini-2.5-flash-lite`):**
   - Official Gemini API deprecation docs confirm `gemini-2.5-flash-lite` has **no shutdown date announced**, though 2.5 access can be restricted on newer free accounts that never used 2.5 models (`GEMINI_MODEL` remains configurable per contract; fallback candidate e.g. `gemini-3.1-flash-lite` or `gemini-3.5-flash-lite` only via joint config/contract check if probe fails).
   - Official REST `POST /v1beta/models/{model}:generateContent` uses `generationConfig.responseMimeType = "application/json"` and `generationConfig.responseJsonSchema` (modern standard JSON Schema field) with `temperature = 0` and bounded `maxOutputTokens`.
   - `app/voice/gemini.py` must validate the JSON candidate locally with Pydantic (`Extraction`) and reject/handle malformed JSON, blocked `finishReason`, or extra unexpected keys (`T08` defense-in-depth).

---

## 2. Potential Contract Edge Cases to Confirm with Developer 1 at D1-0 Freeze

These items do not block D2 planning and should be verified directly against D1-0 `app/contracts.py` & `contracts/openapi.json` (or raised via `forms/CONTRACT-CHANGE.md` if needed):

1. **Voice Confirmation Endpoint vs Voice Turn Endpoint (`POST /reports/{id}/submit` vs `POST /reports/{id}/turns`):**
   - `shared-contracts.md` states: *"Voice submit is multipart with confirmation_method=voice, audio, and language in addition to the common fields. The server transcribes voice; client-provided transcript alone can never authorize submission."*
   - **Check in D1-0 OpenAPI:** Verify exact multipart form field names on `POST /api/v1/reports/{id}/submit` when `confirmation_method=voice` (`token`, `expected_version`, `request_id`, `confirmation_method`, `language`, `audio`) vs JSON body when `confirmation_method=button` (`token`, `expected_version`, `request_id`, `confirmation_method`), AND verify what status/code returns when spoken audio is NOT an exact affirmation (e.g. `409 CONFIRMATION_INVALID` or `422 VALIDATION_ERROR` with transcript/reply so UI keeps the draft intact and guides user!).
2. **Typed Lookup vs Voice Lookup Request Shape (`POST /lookup` vs `POST /lookup/turns`):**
   - `shared-contracts.md` lists `POST /lookup` with optional `sample_id`, `report_id`, `source_id`, `collected_date`, `language`, `request_id` (requiring at least one report/sample selector) and `POST /lookup/turns` with multipart `audio`, `language`, `request_id`.
   - **Check in D1-0 OpenAPI:** Verify whether `collected_date` expects `YYYY-MM-DD` (Asia/Kolkata date) and whether `LookupResult` includes `transcript` directly on `/lookup/turns` or uses a separate wrapper DTO.
3. **`POST /reports/{id}/turns` Rejection vs Partial Retention:**
   - Contract says: *"TurnResult; independently valid voice fields can be retained"* and *"Invalid proposed values cannot replace valid existing ones."*
   - **Check in D1-0 OpenAPI:** Confirm `TurnResult.issues` structure (`field`, `code`, `message`) so D2 UI highlights exact offending fields without wiping retained fields.
4. **Tanglish TTS `speech_text` Script & Language:**
   - Contract + D2 plan specify: display text for `tanglish` uses Romanized Tamil-English, while Sarvam Bulbul `v3` `speech_text` requires native Tamil script (with English domain terms) under `ta-IN`.
   - **Check in D1-0 DTOs:** Confirm `Reply` carries separate `display_text` and `speech_text` fields (already documented in `shared-contracts.md` line 45!), and confirm `Confirmation.summary` uses `Reply` so both typed/spoken read-back render `display_text` cleanly while synthesis speaks `speech_text`.
5. **`GET /reports` Visibility Scope per Role & Seeded IDs:**
   - Confirm exact seeded `actor_id` and `source_id` strings, plus exact `sources` fields (display names for `en`, `ta`, `tanglish` or single `display_name` + `aliases`) in D1-0 fixtures so UI source `<select>` renders localized/clear labels and deterministic test selectors.
6. **Upload MIME & Container Support:**
   - Browser `MediaRecorder` in Chrome/Edge on Windows/Linux produces `audio/webm;codecs=opus` (or `audio/mp4` / `audio/ogg;codecs=opus`). Confirm D1's upload MIME allowlist in `api/voice.py` accepts `audio/webm`, `audio/ogg`, `audio/mp4`, `audio/mpeg`, `audio/wav` (stripping `;codecs=...` parameters when validating MIME).

---

## 3. D1-0 Canonical Fixture Checklist (Required for D2-0 Verification)

When D1-0 baseline SHA is pushed, Developer 2 will verify `contracts/openapi.json` and canonical fixtures cover every case needed by `tests/support/mock_app.py`:

- [ ] `GET /healthz`: `{ "status": "ok" }` (no auth, no provider calls).
- [ ] `POST /sessions` & `POST /sessions/actor`: 2 fictional volunteers + 1 fictional coordinator, `csrf_token`, `provider_capabilities` (`stt`, `extraction`, `tts` booleans — both all-`false` no-key and all-`true` configured variants).
- [ ] `GET /sources`: 5 fictional water sources including 2 distinct school taps sharing an ambiguous `"school tap"` alias.
- [ ] Draft report with nullable fields (`missing_fields` populated) & complete report ready for confirmation (`sample_id: "0072"`, `test_type: "h2s_observation"`).
- [ ] All 4 lifecycle states (`draft`, `submitted`, `needs_information`, `accepted`) with `version >= 1`, `submission_round >= 0`, and chronological `events` (including `reason` on `needs_information`).
- [ ] `POST /reports/{id}/turns` fixtures: partial valid capture, ambiguous source (`issues`), ambiguous time period (`period=null`), spoken correction (`"0027"` -> `"0072"`), and `200` with `speech_status: "unavailable"` (TTS failure after save).
- [ ] `POST /reports/{id}/confirmation` and `POST /reports/{id}/submit`: valid `Confirmation`, `Receipt` (including idempotent replay returning identical receipt), and `409 STALE_VERSION` / `CONFIRMATION_INVALID` / `REQUEST_ID_REUSED`.
- [ ] `POST /lookup` & `POST /lookup/turns`: `kind: "none"`, `kind: "one"`, `kind: "multiple"`.
- [ ] Error envelopes (`1.0.0`): `403 ROLE_FORBIDDEN`, `403 CSRF_INVALID`, `404 NOT_FOUND`, `413 AUDIO_TOO_LARGE`, `422 VALIDATION_ERROR` (with `field_errors`), `429 USAGE_LIMIT`, `503 KEY_NOT_SET`, `504 PROVIDER_TIMEOUT`.
