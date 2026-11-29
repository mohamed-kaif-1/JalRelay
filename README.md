# JalRelay

JalRelay is a synthetic water-test handoff demo. One FastAPI service owns report validation, confirmation tokens, and SQLite state, and serves the static web application on the same origin. SQLite data persists in the named `jalrelay-data` Docker volume.

## Start

**Startup directory:** `backend/`
**App URL:** `http://localhost:3000` (health check: `http://localhost:3000/healthz`, API docs: `http://localhost:3000/docs`)

```powershell
Set-Location backend
docker compose up --build --wait app
curl.exe --fail http://localhost:3000/healthz
```

- Start from the repository root and run Compose commands from `backend/`.
- **Key-free default mode:** `docker compose up --build --wait app` works without a `.env` file or API keys. The UI clearly notifies you when voice keys are not configured and keeps typed reporting, version-bound confirmation, Coordinator Review, and Lookup operational.
- **Local Python fallback (if Docker is unavailable on Windows):** from `backend/`, set `JALRELAY_DATABASE_PATH` to a writable file path (for example `.\local.sqlite3`), install `requirements/requirements.lock`, and run `python -m uvicorn app.main:app --host 127.0.0.1 --port 3000`.

## Enable Voice (Sarvam AI + Gemini)

From `backend/`, copy the template to the Git-ignored `backend/.env` and set your keys locally (or export them in the shell environment before starting):

```powershell
Set-Location backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Fill in `SARVAM_API_KEY` (STT `saaras:v4`, TTS `bulbul:v3`) and `GEMINI_API_KEY` (default `gemini-3.5-flash-lite`), then restart `docker compose up --build --wait app`. Never commit `backend/.env`.

### Supported Environment Variables (`backend/.env.example`)

| Variable | Default / Placeholder | Purpose |
| :--- | :--- | :--- |
| `JALRELAY_DATABASE_PATH` | `/data/jalrelay.sqlite3` | SQLite database file path (`/data` volume in Docker) |
| `JALRELAY_ORIGIN` | `http://localhost:3000` | Allowed same-origin browser header |
| `JALRELAY_TIMEZONE` | `Asia/Kolkata` | Local timezone for IST date/time parsing |
| `SARVAM_API_KEY` | *(blank)* | Optional Sarvam AI key (enables STT and TTS) |
| `GEMINI_API_KEY` | *(blank)* | Optional Gemini API key (enables structured extraction) |
| `SARVAM_STT_MODEL` | `saaras:v4` | Sarvam speech-to-text model |
| `SARVAM_TTS_MODEL` | `bulbul:v3` | Sarvam text-to-speech model |
| `SARVAM_TTS_VOICE` | `ishita` | Sarvam synthesis speaker voice |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini extraction model |
| `PROVIDER_TIMEOUT_SECONDS` | `30` | Timeout per provider request (seconds) |
| `MAX_AUDIO_BYTES` | `5242880` | Maximum uploaded WAV size (5 MiB) |
| `MAX_AUDIO_SECONDS` | `25` | Maximum uploaded recording duration (seconds) |
| `MAX_PROVIDER_CALLS_PER_SESSION` | `100` | Per-session voice call cap |
| `MAX_PROVIDER_CALLS_PER_DAY` | `300` | Daily per-provider call cap |
| `LOG_LEVEL` | `INFO` | Server log verbosity |

## Verify

```sh
docker compose --profile dev build dev
docker compose --profile dev run --rm dev python -m pip check
docker compose --profile dev run --rm dev python -m pytest -q -m "not live and not e2e"
docker compose --profile dev run --rm dev python -m ruff check app tests ci contracts
docker compose --profile dev run --rm dev python -m ruff format --check app tests ci contracts
docker compose config --quiet
```

The default `app` service builds the minimal runtime target; the `dev` profile includes pytest, ruff, and Playwright. See [backend progress](docs/progress/developer-1.md) and [frontend handoff](docs/demo/handoff-d2.md) for phase notes.

## API contract

The [OpenAPI document](backend/contracts/openapi.json) and [response fixtures](backend/contracts/fixtures/) define the shared client/server contract. Audio uploads use uncompressed PCM `audio/wav`.
