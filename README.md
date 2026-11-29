<div align="center">
  <img src="docs/assets/banner.svg" alt="JalRelay — Multilingual Voice-First Water Quality Reporting Banner" width="100%" />

  <h1>JalRelay</h1>
  <p><strong>Multilingual voice-first field water-test capture backed by deterministic validation, version-bound confirmation, and coordinator review.</strong></p>

  <p>
    <a href="https://github.com/mohamed-kaif-1/JalRelay/actions/workflows/backend.yml">
      <img src="https://github.com/mohamed-kaif-1/JalRelay/actions/workflows/backend.yml/badge.svg?branch=main" alt="Backend Docker CI" />
    </a>
    <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.13" />
    <img src="https://img.shields.io/badge/FastAPI-API%20v1-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/SQLite-WAL%20Persistence-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" />
    <img src="https://img.shields.io/badge/Docker-Compose%20Ready-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker Compose" />
    <img src="https://img.shields.io/badge/Voice-Sarvam%20AI%20%2B%20Gemini-3730A3?style=flat-square" alt="Sarvam AI and Gemini" />
  </p>

  <p>
    <a href="#02-problem-statement">Problem</a> ·
    <a href="#04-product-showcase">Showcase</a> ·
    <a href="#06-architecture-overview">Architecture</a> ·
    <a href="#09-quick-start">Quick Start</a> ·
    <a href="#12-verification-and-testing">Verification</a> ·
    <a href="docs/ARCHITECTURE.md">Architecture Docs</a> ·
    <a href="docs/DEMO.md">Evaluation Guide</a>
  </p>
</div>
## Product Demo

[![Watch JalRelay Demo](https://img.youtube.com/vi/0oGEJKgbjIo/maxresdefault.jpg)](https://youtu.be/0oGEJKgbjIo)

[Watch the full demo on YouTube](https://youtu.be/0oGEJKgbjIo)
---

## 01 Overview

**JalRelay** is a voice-first field observation and coordinator handoff system built by **Team Cache** for the **Wispr Flow x Scaler** hackathon. Volunteers record community water-test observations (`H2S vial observation`) in **English**, **Tamil (`தமிழ்`)**, or **Tanglish**, review extracted receipt fields, commit submissions with an explicit version-bound confirmation, and coordinate follow-ups with a supervisor—while maintaining full typed operation even without external AI keys or when voice quotas are exhausted.

---

## 02 Problem Statement

Community water-monitoring handoffs frequently break down between the field tap and the coordinator desk:

- **Multilingual voice friction**: Field volunteers naturally report observations in mixed Tamil, English, and Tanglish speech, whereas rigid forms slow down entry on site.
- **Unstructured AI risks**: Passing speech directly into free-text notes drops leading zeros in sample numbers (turning `0072` into `72`), mixes local IST timestamps, or guesses when two sources share similar names (such as `East school tap` vs. `West school tap`).
- **Missing auditability and resilience**: Without explicit human confirmation on exact draft versions, review reasons, and an offline/typed fallback, a single transcription error or exhausted API key stalls field reporting completely.

---

## 03 Solution Overview

JalRelay separates **untrusted spoken AI proposals** from a **deterministic state core**:

1. **Multilingual Voice Deck**: Captures uncompressed 16-bit PCM WAV recordings (`<= 25s`, `<= 5 MiB`), transcribes speech with **Sarvam AI** (`saaras:v4`), extracts structured fields with **Gemini** (`gemini-3.5-flash-lite`), and speaks readback summaries via **Sarvam TTS** (`bulbul:v3`).
2. **Deterministic Core Authority**: A single **FastAPI + SQLite (WAL)** service owns source catalog matching, leading-zero-preserving sample IDs, `Asia/Kolkata` date/time validation, optimistic concurrency (`version`), and atomic state transitions.
3. **Graceful Key-Free Fallback**: When `SARVAM_API_KEY` and `GEMINI_API_KEY` are blank, the server advertises voice capabilities as disabled cleanly (`KEY_NOT_SET`), notifies the UI, and runs every typed capture, confirmation, review, and lookup workflow out of the box.

---

## 04 Product Showcase

> *All screenshots below were captured directly from the live key-free `main` build using the seeded synthetic demo workspace.*

<table>
  <tr>
    <td width="50%">
      <strong>Report Entry &amp; Graceful No-Key Fallback (English)</strong><br />
      <img src="docs/assets/report-screen.webp" alt="JalRelay Report Entry Screen" width="100%" />
      <sub>Voice Deck surfaces key status transparently alongside the structured H2S Observation Receipt for sample <code>0072</code>.</sub>
    </td>
    <td width="50%">
      <strong>Multilingual UI &amp; Typography (Tamil / தமிழ்)</strong><br />
      <img src="docs/assets/multilingual-tamil.webp" alt="JalRelay Tamil Interface" width="100%" />
      <sub>Localized controls, labels, source names, and server replies using bundled Noto Sans Tamil WOFF2 fonts.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>Version-Bound Explicit Confirmation</strong><br />
      <img src="docs/assets/confirm-screen.webp" alt="JalRelay Confirmation Screen" width="100%" />
      <sub>Locks submission to the exact draft version via HMAC token and localized summary before writing a submission round.</sub>
    </td>
    <td width="50%">
      <strong>Coordinator Review &amp; Event History</strong><br />
      <img src="docs/assets/coordinator-screen.webp" alt="JalRelay Coordinator Review Screen" width="100%" />
      <sub>Role-enforced coordinator queue showing full field state, chronological event audit trail, Accept, and Request information.</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2">
      <strong>Deterministic Status Lookup</strong><br />
      <img src="docs/assets/lookup-screen.webp" alt="JalRelay Status Lookup Screen" width="100%" />
      <sub>Returns verified SQLite state (<code>Accepted</code>), source display name, IST timestamp, and latest actor—never synthesized statuses.</sub>
    </td>
  </tr>
</table>

---

## 05 End-to-End User Workflow

```mermaid
flowchart LR
  Capture["1. Voice or Typed Capture\n(Sample 0072, Source, IST times, Appearance)"]
  Validate["2. Deterministic Validation\n(Ambiguity prompts & field issues)"]
  Confirm["3. Version-Bound Confirmation\n(5-min HMAC token + localized summary)"]
  Review{"4. Coordinator Review\n(Role-enforced queue)"}
  NeedInfo["Needs Information\n(Mandatory reason -> Round N+1 revision)"]
  Accepted["Accepted\n(Audited in events table)"]
  Lookup["5. Status Lookup\n(Spoken or typed query by Sample/Report ID)"]

  Capture --> Validate
  Validate -->|"Fields complete"| Confirm
  Validate -->|"Clarify or edit"| Capture
  Confirm -->|"Explicit submit"| Review
  Review -->|"Accept"| Accepted
  Review -->|"Request info"| NeedInfo
  NeedInfo -->|"Volunteer revises"| Capture
  Accepted --> Lookup
  Review --> Lookup
```

Walk through the complete evaluator scenario in **[docs/DEMO.md](docs/DEMO.md)**.

---

## 06 Architecture Overview

```mermaid
flowchart TB
  Browser["Same-Origin Browser SPA\n(ES Modules + CSS + PCM WAV Recorder)"]
  Boundary["BrowserBoundary Middleware\n(Origin check + Cookie + HMAC X-CSRF-Token)"]
  API["FastAPI v1 Routes & Validation\n(/api/v1/*, /healthz)"]
  Core["Deterministic Core\n(reports, confirmation, lookup, operations, usage)"]
  Presenter["LocalPresenter\n(en, ta, tanglish templates)"]
  Gateway["Stateless Voice Adapters\n(SarvamClient + GeminiExtractor)"]
  SQLite[("SQLite WAL Database\n(/data/jalrelay.sqlite3)")]

  Browser -->|"Same-origin HTTP / Multipart WAV"| Boundary
  Boundary --> API
  API --> Core
  Core --> Presenter
  Core --> SQLite
  API -->|"Zero-authority proposals only"| Gateway
```

| Layer | Responsibility | Key Modules |
| :--- | :--- | :--- |
| **Browser UI** | Recording orb, waveform visualizer, receipt form, confirmation, lookup, review | [`backend/app/static/`](backend/app/static/) |
| **HTTP & Security** | Same-origin validation, `jalrelay_session` cookie, CSRF digest verification, WAV limits | [`backend/app/api/`](backend/app/api/), [`backend/app/core/security.py`](backend/app/core/security.py) |
| **Deterministic Core** | Optimistic versioning, HMAC confirmation tokens, review transitions, idempotent operations | [`backend/app/core/`](backend/app/core/) |
| **Voice Adapters** | Optional Sarvam STT/TTS (`saaras:v4` / `bulbul:v3`) and Gemini structured extraction | [`backend/app/voice/`](backend/app/voice/) |
| **Persistence** | SQLite WAL schema (`workspaces`, `actors`, `reports`, `events`, `submissions`, `confirmations`, `request_operations`, `usage_counters`) | [`backend/app/storage/`](backend/app/storage/) |

See **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for schema details, state transitions, and API contracts.

---

## 07 Key Engineering Guarantees

- **Zero-Authority AI Boundary**: Provider responses from Sarvam and Gemini are untrusted proposals validated strictly by backend rules before any SQLite write occurs.
- **Version-Bound Confirmation Tokens**: Confirmation mints a 5-minute HMAC token tied to `(session, report_id, version, request_id)`. Editing any draft field increments `version` and invalidates prior confirmation tokens automatically.
- **Preserved Sample Precision**: `sample_id` values such as `0072` remain exact strings across voice extraction, typed edits, database queries, and status lookups.
- **Ambiguity Over Silent Guessing**: Ambiguous phrases such as `"school tap"` surface candidate options (`East school tap`, `West school tap`) instead of picking one silently.
- **Payload-Fingerprinted Idempotency**: Every state-changing request carries a `request_id` hashed into `request_operations`; duplicate network retries return the original receipt, while conflicting payload reuse is rejected.
- **Session Concurrency & Daily Quotas**: `VoiceLimits` locks active voice turns per session and enforces persistent SQLite call limits (`MAX_PROVIDER_CALLS_PER_SESSION`, `MAX_PROVIDER_CALLS_PER_DAY`) and upstream timeouts.

---

## 08 Tech Stack

| Component | Choice | Details |
| :--- | :--- | :--- |
| **Backend Runtime** | Python `3.13` + FastAPI | Single-origin service serving `/api/v1/*`, `/healthz`, `/docs`, and static UI |
| **Data & Validation** | SQLite (WAL) + Pydantic v2 | Explicit SQL migration (`001_initial.sql`), foreign keys, contract OpenAPI schema |
| **Speech & Extraction** | Sarvam AI + Google Gemini | `saaras:v4` (STT), `bulbul:v3` (`ishita` TTS), `gemini-3.5-flash-lite` (extraction) |
| **Frontend** | Vanilla ES Modules + CSS | Self-hosted `Instrument Sans` & `Noto Sans Tamil` WOFF2 fonts, custom Web Audio WAV encoder |
| **Containers** | Docker Multi-Stage + Compose | Minimal non-root `runtime` (`jalrelay` UID `10001`), healthcheck, persistent `jalrelay-data` volume |
| **Quality & CI** | pytest · Ruff · Playwright | Contract fixture suite, API/UI/lifecycle tests, Chromium E2E inside Docker Compose |

---

## 09 Quick Start

### Recommended: Root-Level Zero-Key Docker Compose

JalRelay boots directly from the repository root without a `.env` file or API keys via [`docker-compose.yml`](docker-compose.yml) (which includes [`backend/compose.yaml`](backend/compose.yaml)):

```bash
git clone https://github.com/mohamed-kaif-1/JalRelay.git
cd JalRelay
docker compose up --build -d --wait
curl --fail http://localhost:3000/healthz
```

PowerShell:

```powershell
git clone https://github.com/mohamed-kaif-1/JalRelay.git
Set-Location JalRelay
docker compose up --build -d --wait
curl.exe --fail http://localhost:3000/healthz
```

*(Running Compose commands inside `backend/` with `docker compose up --build --wait app` remains supported and shares the same `jalrelay` project name and `jalrelay-data` volume.)*

- **App URL:** [`http://localhost:3000`](http://localhost:3000)
- **Health Endpoint:** [`http://localhost:3000/healthz`](http://localhost:3000/healthz)
- **OpenAPI Docs:** [`http://localhost:3000/docs`](http://localhost:3000/docs)
- **Database Volume:** Persists automatically in the `jalrelay-data` Docker volume (`/data/jalrelay.sqlite3`).
- **Port & Origin Access:** `backend/compose.yaml` binds `127.0.0.1:3000:3000` (host loopback only) and `BrowserBoundary` enforces `JALRELAY_ORIGIN=http://localhost:3000`. Open **`http://localhost:3000`** in your browser (using `127.0.0.1:3000` returns `ORIGIN_FORBIDDEN` unless `JALRELAY_ORIGIN=http://127.0.0.1:3000` is set in `backend/.env`). When running on a remote VM, tunnel loopback with `ssh -L 3000:127.0.0.1:3000 <user>@<host>`.

### Local Python Fallback (Without Docker)

From `backend/` using Python 3.13:

```powershell
Set-Location backend
python -m pip install -r requirements\requirements.lock
$env:JALRELAY_DATABASE_PATH = ".\local.sqlite3"
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000
```

---

## 10 Configuration & Enabling Voice

The canonical environment template lives at [`backend/.env.example`](backend/.env.example) (discovered via the root [`.env.example`](.env.example) pointer so root and `backend/` runs never diverge into conflicting `.env` files). To enable live multilingual STT, extraction, and TTS from the repository root, copy the template to the Git-ignored `backend/.env`:

```bash
cp backend/.env.example backend/.env
```

PowerShell:

```powershell
Copy-Item backend\.env.example backend\.env
```

Set `SARVAM_API_KEY` and `GEMINI_API_KEY` inside `backend/.env`, then restart from the root (or `backend/`):

```bash
docker compose up --build -d --wait
```

### Environment Variables ([`backend/.env.example`](backend/.env.example))

| Variable | Default / Placeholder | Purpose |
| :--- | :--- | :--- |
| `JALRELAY_DATABASE_PATH` | `/data/jalrelay.sqlite3` | SQLite database file path (`/data` volume in Docker) |
| `JALRELAY_ORIGIN` | `http://localhost:3000` | Allowed same-origin browser request origin |
| `JALRELAY_TIMEZONE` | `Asia/Kolkata` | Local timezone used for IST timestamps and relative dates |
| `SARVAM_API_KEY` | *(blank)* | Optional Sarvam AI key enabling STT and TTS |
| `GEMINI_API_KEY` | *(blank)* | Optional Gemini API key enabling structured extraction |
| `SARVAM_STT_MODEL` | `saaras:v4` | Sarvam speech-to-text model |
| `SARVAM_TTS_MODEL` | `bulbul:v3` | Sarvam text-to-speech synthesis model |
| `SARVAM_TTS_VOICE` | `ishita` | Sarvam synthesis speaker voice |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini extraction model |
| `PROVIDER_TIMEOUT_SECONDS` | `30` | Timeout per upstream voice provider call (seconds) |
| `MAX_AUDIO_BYTES` | `5242880` | Maximum uploaded WAV payload size (`5 MiB`) |
| `MAX_AUDIO_SECONDS` | `25` | Maximum uploaded WAV recording duration (`25s`) |
| `MAX_PROVIDER_CALLS_PER_SESSION` | `100` | Per-session voice call limit |
| `MAX_PROVIDER_CALLS_PER_DAY` | `300` | Daily per-provider call limit |
| `LOG_LEVEL` | `INFO` | Server log verbosity |

---

## 11 Project Structure

```text
JalRelay/
├── .github/workflows/backend.yml   # Docker, offline tests, Ruff, and Playwright E2E CI
├── .env.example                    # Root pointer to backend/.env.example
├── docker-compose.yml              # Root Compose entrypoint (includes backend/compose.yaml)
├── README.md
├── backend/
│   ├── Dockerfile                  # Multi-stage dev & non-root runtime targets
│   ├── compose.yaml                # Key-free app service + dev verification profile
│   ├── .env.example                # Supported configuration variables
│   ├── pyproject.toml              # Ruff & pytest configuration
│   ├── requirements/               # Compiled production and dev dependency locks
│   ├── contracts/                  # Shared OpenAPI 1.0.0 schema and contract fixtures
│   ├── ci/verify_runtime.py        # End-to-end persistence & key-free runtime verifier
│   ├── app/
│   │   ├── main.py                 # FastAPI entrypoint and SPA hosting
│   │   ├── settings.py             # Environment configuration loader
│   │   ├── api/                    # Session, report, lookup, voice, and WAV routes
│   │   ├── core/                   # Confirmation, lifecycle, lookup, idempotency, security, limits
│   │   ├── voice/                  # JalRelayVoiceGateway, SarvamClient, GeminiExtractor
│   │   ├── presentation/           # LocalPresenter and en / ta / tanglish templates
│   │   ├── storage/                # SQLite WAL transaction wrapper, migrations, seeds
│   │   └── static/                 # Frontend JS modules, CSS design system, WOFF2 fonts
│   └── tests/                      # Unit, API, contract, UI, voice, and Playwright E2E suites
└── docs/
    ├── ARCHITECTURE.md             # System architecture, invariants, and schema reference
    ├── DEMO.md                     # Evaluator step-by-step walkthrough
    ├── assets/                     # Banner SVG, social preview PNG, WebP screenshots
    ├── demo/                       # Hackathon pitch deck and 3-minute script
    ├── implementation/             # Contract and UI implementation notes
    └── progress/                   # Developer milestone records
```

---

## 12 Verification and Testing

On `main` (verified in GitHub Actions workflow [`backend.yml`](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46292333187) and release run [`46291666010`](https://github.com/mohamed-kaif-1/JalRelay/actions/runs/46291666010)):

- **Offline suite**: `115 passed, 3 deselected` (`tests/contracts`, `tests/core`, `tests/api`, `tests/ui`, `tests/voice`, and `tests/support` — live external-provider tests deselected).
- **Lint & formatting**: `ruff check` (`All checks passed!`) and `ruff format --check` (`65 files already formatted`).
- **Docker key-free verification**: Builds and boots `backend/compose.yaml` (`app`) cleanly with zero `.env` or API keys, passes `/healthz` (`200`), persists SQLite records across container recreation (`verify_runtime.py`), and passes Playwright browser E2E verification (`tests/e2e/test_typed_and_voice_journeys.py`).

Run the Docker verification profile locally from `backend/`:

```bash
docker compose --profile dev build dev
docker compose --profile dev run --rm dev python -m pip check
docker compose --profile dev run --rm dev python -m pytest -q -m "not live and not e2e"
docker compose --profile dev run --rm dev python -m ruff check app tests ci contracts
docker compose --profile dev run --rm dev python -m ruff format --check app tests ci contracts
```

---

## 13 Known Limitations & Roadmap

- **Synthetic Demo Scope**: Seeded workspaces, volunteers (`Arun`, `Kavya`), coordinator (`Meena`), and tap names are synthetic evaluation fixtures; production deployment requires real identity/authentication integration and field coordinator onboarding.
- **Voice Provider Credits**: Fresh live voice end-to-end runs depend on funded `SARVAM_API_KEY` and `GEMINI_API_KEY` credentials. Exhausted credits are cleanly isolated behind typed recovery and never block submission or lookup.
- **Planned Field Validation**: Pilot testing of local water-committee H2S field templates, noisy ambient audio tolerance, and multi-coordinator workspace policies.

---

## 14 Team and Credits

Built by **Team Cache You ** for the **Wispr Flow x Scaler** hackathon:

- **Mohamed Kaif** ([`@mohamed-kaif-1`](https://github.com/mohamed-kaif-1))
- **Mohammed Aasim** ([`@Aasim-T`](https://github.com/Aasim-T))

---

## 15 License

No root repository `LICENSE` file has been published yet. Adding a permissive open-source license (such as **MIT**) in the repository root is recommended before external distribution.

Bundled UI typography (`Instrument Sans` and `Noto Sans Tamil`) is included with SIL Open Font License notices in [`backend/app/static/fonts/`](backend/app/static/fonts/).
