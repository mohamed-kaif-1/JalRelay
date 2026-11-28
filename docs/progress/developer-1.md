# Developer 1 progress

Branch `dev/backend` · Contract `1.0.0` · Shared baseline `8d699819842f6455a0d01d242f2005b2022aaf58`

| Phase | Status | Evidence |
| --- | --- | --- |
| D1-0 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46154461273) with both images, dependency/import smoke, 34 contract tests, Ruff, non-root runtime, and key-free health and home checks. The frontend acknowledged the contract and PCM WAV. |
| D1-1 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46154740871) on `064f52b`. The 42 contract, storage, and API tests passed. The active actor, CSRF token, and catalog survived a Compose restart. |
| D1-2 | Verified | [Docker CI passed](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46155693653) on `adee97d`. The 70 tests include stale and concurrent submission, atomic rollback, corrected resubmission, and visibility. The key-free typed workflow and accepted-report persistence passed in Compose. |
| D1-3 | Candidate | Offline provider injection, bounded PCM WAV, stale and role-change checks, usage limits, voice approval, and synthesis recovery. |
| D1-4 | Pending | |

CI verifies each candidate at its exact commit. The phase record after a push can link the tested SHA and its run.
