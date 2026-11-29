# Developer 1 progress

Branch `dev/backend` · Contract `1.0.0` · Shared baseline `8d699819842f6455a0d01d242f2005b2022aaf58`

| Phase | Status | Evidence |
| --- | --- | --- |
| D1-0 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46154461273) with both images, dependency/import smoke, 34 contract tests, Ruff, non-root runtime, and key-free health and home checks. The frontend acknowledged the contract and PCM WAV. |
| D1-1 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46154740871) on `064f52b`. The 42 contract, storage, and API tests passed. The active actor, CSRF token, and catalog survived a Compose restart. |
| D1-2 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46155693653) on `adee97d`. The 70 tests include stale and concurrent submission, atomic rollback, corrected resubmission, and visibility. The key-free typed workflow and accepted-report persistence passed in Compose. |
| D1-3 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46155881273) on `7c4c263`. The 84 tests include fake-provider voice checks for WAV bounds, timeout recovery, stale writes, quota, replay, affirmation, and text fallback. |
| D1-4 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46156128264) on `1a36907`. All 86 offline tests, Ruff, Chromium launch, source line limits, non-root runtime and image contents passed. The key-free typed workflow and SQLite persistence passed across restart and recreation. |

Each CI link identifies the exact tested phase commit.

## Integration handoff

- Backend checks cover R01, R02, R05, R07–R11, R13, R14, R16, and the repository and container portions of R18. R06 correction and draft recovery are covered through the typed API and injected provider tests.
- The backend handoff commit is `1a369076717f2c87333e8fe42f7193d6d1673610` on `dev/backend`. The frontend can use the shared baseline above and the [contract and presenter keys](../../backend/contracts/README.md). The runtime mounts packaged frontend assets and serves the agreed OpenAPI document at `/openapi.json`.
- Joint integration will verify the actual frontend, provider adapters and credentials, three-language speech journeys, Chrome/Edge interactions, and release artifacts on the integrated commit.
