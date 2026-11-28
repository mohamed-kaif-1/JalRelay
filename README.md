# JalRelay backend

JalRelay is a synthetic water-test handoff demo. One FastAPI service owns report state and serves the application. SQLite data lives in a named Docker volume.

## Start

```sh
docker compose up --build --wait app
curl --fail http://localhost:3000/healthz
```

The service uses localhost port 3000. Defaults work without provider keys or an environment file. See `.env.example` for optional settings. Provide keys through your shell or runner secret configuration when coordinating live provider tests.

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
