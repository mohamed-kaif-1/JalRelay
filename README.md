# JalRelay backend

JalRelay is a synthetic water-test handoff demo. One FastAPI service owns report state and serves the application. SQLite data lives in a named Docker volume.

## Start

```powershell
docker compose up --build --wait app
curl.exe --fail http://localhost:3000/healthz
```

Run these commands from the repository root. Open `http://localhost:3000/docs` to inspect the API.
Defaults work without provider keys or an environment file. SQLite records survive container restart
and recreation in the `jalrelay-data` volume.

The typed workflow uses synthetic volunteer and coordinator roles. Browser writes use the configured
origin, the session cookie, and the CSRF token returned from session bootstrap. The backend entry
point runs in typed mode by default. The integration entry point can pass the frontend team's
gateway and presenter to `create_app(settings, voice_gateway, presenter)`. See `.env.example` for
settings and configure provider keys through the runner's secret mechanism for joint live tests.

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

The Linux dependency locks are generated from the two `.in` files with `python ci/resolve_locks.py` in the Python image pinned in the Dockerfile. Coordinate changes to dependency pins through the shared contract review.

## API contract

The [OpenAPI document](contracts/openapi.json) and [response fixtures](contracts/fixtures/) are the backend and frontend integration references. Review proposed changes together and update the schema and fixtures before using a new contract version.

The shared baseline is `8d699819842f6455a0d01d242f2005b2022aaf58`. Audio uploads use
`audio/wav` with uncompressed PCM. The API checks the recording size and duration before providers
run. The Docker workflow checks the typed flow against the runtime and uses injected fakes for the
voice suite. The frontend, live provider journeys, and browser acceptance belong to joint integration.
