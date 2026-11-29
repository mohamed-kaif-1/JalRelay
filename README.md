# JalRelay backend

JalRelay is a synthetic water-test handoff demo. One FastAPI service owns report state and serves the application. SQLite data lives in a named Docker volume.

## Start

```powershell
Set-Location backend
docker compose up --build --wait app
curl.exe --fail http://localhost:3000/healthz
```

Start from the repository root. After entering `backend/`, run the remaining commands in that folder.
Open `http://localhost:3000/docs` to inspect the API.
Defaults work without provider keys or an environment file. SQLite records survive container restart
and recreation in the `jalrelay-data` volume.

The typed workflow uses synthetic volunteer and coordinator roles. Browser writes use the configured
origin, the session cookie, and the CSRF token returned from session bootstrap. The backend entry
point runs in typed mode by default. The integration entry point can pass the frontend team's
gateway and presenter to `create_app(settings, voice_gateway, presenter)`.

For local Compose overrides, copy the tracked template to the ignored `backend/.env` in PowerShell.
The template leaves `SARVAM_API_KEY` and `GEMINI_API_KEY` blank. Add keys locally when needed and
use the runner's secret mechanism for joint live tests.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

## Verify

```sh
docker compose --profile dev build dev
docker compose --profile dev run --rm dev python -m pip check
docker compose --profile dev run --rm dev python -m pytest -q -m "not live and not e2e"
docker compose --profile dev run --rm dev python -m ruff check app tests ci contracts
docker compose --profile dev run --rm dev python -m ruff format --check app tests ci contracts
docker compose config --quiet
```

Use the Docker Compose `dev` profile for development tools. The default service uses the runtime image. See [backend progress](docs/progress/developer-1.md) for phase evidence.

Dependency inputs and locks live in `backend/requirements/`. Run `python ci/resolve_locks.py` from
`backend/` in the Python image pinned in the Dockerfile to regenerate the Linux locks.
Coordinate changes to dependency pins through the shared contract review.

## API contract

The [OpenAPI document](backend/contracts/openapi.json) and [response fixtures](backend/contracts/fixtures/) are the backend and frontend integration references. Review proposed changes together and update the schema and fixtures before using a new contract version.

The shared baseline is `8d699819842f6455a0d01d242f2005b2022aaf58`. Audio uploads use
`audio/wav` with uncompressed PCM. The API checks the recording size and duration before providers
run. The Docker workflow checks the typed flow against the runtime and uses injected fakes for the
voice suite. The frontend, live provider journeys, and browser acceptance belong to joint integration.
