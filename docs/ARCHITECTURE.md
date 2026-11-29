# JalRelay Architecture

JalRelay is structured around one core invariant: **spoken AI outputs are proposals with zero write authority; a deterministic FastAPI and SQLite core validates, hashes, and persists every report transition.**

---

## System Overview

```mermaid
flowchart TB
  subgraph Client["Browser Client (Same-Origin ES Modules)"]
    UI["Report · Lookup · Review Views"]
    Audio["AudioRecorder (PCM WAV 16-bit) & Waveform"]
    State["Client State + CSRF Header (X-CSRF-Token)"]
  end

  subgraph Server["FastAPI Monolith (backend/app/main.py)"]
    Boundary["BrowserBoundary Origin & CSRF Middleware"]
    Routes["REST & Multipart API (/api/v1/*, /healthz)"]
    Core["Deterministic Core (validation, reports, confirmation, lookup, operations)"]
    Presenter["LocalPresenter (en, ta, tanglish)"]
    Limits["VoiceLimits (concurrency lock, session & daily caps)"]
  end

  subgraph Voice["Stateless Voice Adapters (backend/app/voice/)"]
    Gateway["JalRelayVoiceGateway"]
    Sarvam["SarvamClient (STT saaras:v4, TTS bulbul:v3)"]
    Gemini["GeminiExtractor (Structured extraction)"]
  end

  DB[("SQLite WAL Storage\n/data/jalrelay.sqlite3")]

  UI --> Audio
  Audio --> State
  State -->|"Cookie + X-CSRF-Token"| Boundary
  Boundary --> Routes
  Routes --> Core
  Routes --> Limits
  Core --> Presenter
  Core --> DB
  Limits --> DB
  Limits --> Gateway
  Gateway --> Sarvam
  Gateway --> Gemini
```

---

## 1. Zero-Authority Voice Proposal Boundary

External AI providers never mutate persisted report records directly:

1. **Audio validation (`backend/app/api/audio.py`)**: Incoming `POST /api/v1/reports/{id}/turns`, `POST /api/v1/lookup/turns`, and voice `POST /api/v1/reports/{id}/submit` uploads must be uncompressed PCM `audio/wav` within `MAX_AUDIO_BYTES` (`5 MiB`) and `MAX_AUDIO_SECONDS` (`25s`).
2. **Stateless transcription & extraction (`backend/app/voice/`)**:
   - `SarvamClient` transcribes audio (`saaras:v4`) and optionally synthesizes readbacks (`bulbul:v3`, `ishita`).
   - `GeminiExtractor` maps the transcript + seeded source catalog (`TurnContext`) into a structured `Extraction` proposal (`gemini-3.5-flash-lite` default).
3. **Deterministic validation (`backend/app/core/reports.py`, `backend/app/core/validation.py`)**:
   - The core normalizes strings, preserves leading zeros on `sample_id` (e.g., `0072`), resolves `source_id` without guessing ambiguous aliases, checks `expected_version` for optimistic concurrency, and rejects missing or malformed timestamps in `Asia/Kolkata` (`JALRELAY_TIMEZONE`).
   - Ambiguous or unparsed fields return `FieldIssue` entries and localized clarification prompts from `LocalPresenter`, leaving typed editing ready to complete any remaining fields.
4. **No-key fallback (`backend/app/main.py`)**: When `SARVAM_API_KEY` and `GEMINI_API_KEY` are blank, `voice_gateway` stays `None`. `POST /api/v1/sessions` advertises `capabilities = {transcription: false, extraction: false, synthesis: false}`, voice endpoints return clean `KEY_NOT_SET` envelopes, and typed capture, confirmation, review, and lookup operate without restriction.

---

## 2. Deterministic Report Lifecycle & Confirmation

```mermaid
stateDiagram-v2
  [*] --> draft: Create draft report
  draft --> draft: Typed PATCH or voice turn (version increments)
  draft --> submitted: Version-bound confirmation token + explicit submit
  submitted --> accepted: Coordinator accepts
  submitted --> needs_information: Coordinator requests info (reason required)
  needs_information --> submitted: Volunteer revises + fresh confirmation + resubmits
```

### Version-Bound Confirmation (`backend/app/core/confirmation.py`)

Submission is intentionally a **two-step explicit commit**:

1. **`POST /api/v1/reports/{id}/confirmation`**:
   - Verifies all required fields (`source_id`, `sample_id`, `collected_at`, `observed_at`, `appearance`) and `expected_version`.
   - Mints a confirmation token HMAC-bound to the caller's session cookie, report ID, and `request_id`, stores its SHA-256 `token_hash` alongside `report_version` and a 5-minute `expires_at` window in `confirmations`, and builds a localized `confirmation_summary` (plus optional Sarvam TTS audio).
   - Any subsequent edit via `PATCH /api/v1/reports/{id}` or `POST /api/v1/reports/{id}/turns` increments `reports.version`, automatically invalidating tokens issued for older versions (`STALE_VERSION`).
2. **`POST /api/v1/reports/{id}/submit`**:
   - Accepts either JSON (`ButtonSubmitRequest`) or multipart PCM WAV (`VoiceSubmitRequest`, checked against normalized `AFFIRMATIONS` in `en`, `ta`, or `tanglish`).
   - Atomically transitions the report to `submitted`, increments `submission_round`, records an immutable `submissions` row, sets `confirmations.consumed_round`, and appends an `events` audit entry.

---

## 3. SQLite Schema & Idempotency

Database initialization (`backend/app/storage/database.py` and `backend/app/storage/migrations/001_initial.sql`) configures SQLite with Write-Ahead Logging (WAL) and foreign-key enforcement.

| Table | Responsibility |
| :--- | :--- |
| `workspaces` | Isolated synthetic demo workspace containers |
| `actors` | Seeded volunteer (`Arun`, `Kavya`) and unique coordinator (`Meena`) roles per workspace |
| `sessions` | Hashed opaque session tokens, derived `csrf_hash`, and `actor_epoch` |
| `sources` | Multilingual water-source catalog (`en`, `ta`, `tanglish`) and disambiguation aliases |
| `reports` | Current report fields, `version`, `state`, `submission_round`, and timestamps |
| `events` | Chronological audit trail enforcing `UNIQUE (workspace_id, report_id, report_version)` |
| `submissions` | Round-by-round submission ledger bound to `(workspace_id, report_id, report_version)` |
| `confirmations` | Version-bound single-use confirmation token hashes with expiry |
| `request_operations` | Payload-fingerprinted idempotency cache keyed by `(workspace_id, actor_id, request_id)` |
| `usage_counters` | Persistent per-session (`session`) and daily per-provider (`provider_day`) quota enforcement |

### Request Idempotency (`backend/app/core/operations.py`)

Every write operation carries a client `request_id` and is hashed via `fingerprint(...)`. Replaying the same `request_id` with an identical payload returns the cached response (e.g., identical submission receipt without duplicate rows); reusing a `request_id` with a different payload raises an error rather than mutating state twice.

---

## 4. Security & Browser Boundary (`backend/app/core/security.py`)

- **Same-origin enforcement**: `BrowserBoundary` ASGI middleware validates browser requests against the configured `JALRELAY_ORIGIN` (`http://localhost:3000` by default).
- **Cookie + CSRF double verification**: `jalrelay_session` stores a random opaque token whose HMAC digest (`jalrelay-csrf-v1`) is returned on session creation and verified via constant-time `hmac.compare_digest` against the `X-CSRF-Token` header on state-changing requests.
- **Role enforcement**: Volunteer endpoints verify report ownership (`owned_report`), while `POST /api/v1/reports/{id}/review` enforces the coordinator role and requires a non-empty `reason` for `needs_information`.

---

## 5. Voice Concurrency & Quota Guardrails (`backend/app/core/usage.py`)

`VoiceLimits` protects external provider calls before any network call starts:

- `one_turn(actor)` serializes active voice requests per session (`USAGE_LIMIT` if concurrent).
- `spend(actor, provider)` atomically increments `usage_counters` in SQLite against `MAX_PROVIDER_CALLS_PER_SESSION` (default `100`) and `MAX_PROVIDER_CALLS_PER_DAY` (default `300`).
- `invoke(...)` wraps async provider calls with `PROVIDER_TIMEOUT_SECONDS` (default `30s`) and normalizes upstream failures to structured API error codes so UI state stays responsive.

---

## 6. Same-Origin Frontend & Packaging

- **Frontend (`backend/app/static/`)**: Framework-free ES modules (`main.js`, `report_view.js`, `confirm_view.js`, `review_view.js`, `lookup_view.js`, `recorder.js`, `wav.js`, `waveform.js`, `i18n.js`, `api.js`, `state.js`) and modular CSS (`tokens.css`, `base.css`, `layout.css`, `header-nav.css`, `components.css`, `voice-orb.css`) with bundled WOFF2 fonts (`Instrument Sans`, `Noto Sans Tamil`).
- **Docker Multi-Stage Image (`backend/Dockerfile`, `backend/compose.yaml`)**:
  - `runtime` target (`app` service): minimal `python:3.13.18-slim-bookworm` image, non-root `jalrelay` user (UID/GID `10001`), persistent `/data` volume (`jalrelay-data`), container `HEALTHCHECK` (`python -m app.healthcheck`), listening on `127.0.0.1:3000`.
  - `dev` target (`dev` profile): mounts `backend/` at `/work` with `requirements-dev.lock` and Chromium for offline unit, contract, Ruff, and Playwright E2E checks.
