# JalRelay Evaluation & Demo Guide

This guide covers end-to-end verification of JalRelay using **Docker Compose without API keys** (the default evaluator path), as well as optional live voice configuration.

> **Synthetic Demo Data Notice**
> Seeded actors (`Arun`, `Kavya`, Coordinator `Meena`), village tap sources (`East school tap`, `West school tap`, `Community tap`, `Market tap`, `Library tap`), and sample identifiers (`0072`) are synthetic test data for demonstration purposes only.

---

## Path 1: Zero-Key Docker Walkthrough (Recommended for Evaluators)

No `.env` file, Sarvam key, or Gemini key is required.

### 1. Start the application

```bash
cd backend
docker compose up --build --wait app
```

PowerShell equivalent:

```powershell
Set-Location backend
docker compose up --build --wait app
curl.exe --fail http://localhost:3000/healthz
```

Open **`http://localhost:3000`** in Chromium, Chrome, Edge, or Firefox (API docs: `http://localhost:3000/docs`).

---

### 2. Step-by-Step Handoff Journey

#### Step A — Verify Graceful No-Key State & Create a Draft (`Report` tab)

1. Confirm the active actor defaults to **Arun** (`Volunteer`).
2. Notice the Voice Deck displays:
   > *"Voice keys are not configured. Typed entry and confirmation work normally."*
3. Fill in the synthetic observation receipt fields:
   - **Sample ID:** `0072` *(leading zero is preserved throughout submission, review, and lookup)*
   - **Source:** `East school tap`
   - **Collected:** yesterday `07:00` (IST)
   - **Observed:** today `08:30` (IST)
   - **Appearance:** `Blackened`
4. Click **Save draft** -> **Review and confirm**.

![Report Entry Screen](assets/report-screen.webp)

---

#### Step B — Multilingual Check (`En` / `தமிழ்` / `Tanglish`)

Switch the language selector in the top header to **`தமிழ்`** (or **`Tanglish`**) to verify server-localized replies, validation notices, and bundled Tamil typography (`Noto Sans Tamil`) without external font CDNs.

![Tamil UI](assets/multilingual-tamil.webp)

---

#### Step C — Version-Bound Explicit Confirmation

1. In the **Confirm report** panel, inspect the generated confirmation summary showing Sample `0072`, `East school tap`, IST timestamps, and `Blackened`.
2. *(Optional integrity test)* Click **Back**, change any field, and return: edits increment the report `version`, automatically invalidating older confirmation tokens.
3. Click **Confirm and submit** to obtain a submission receipt (`Submitted`, Round 1).

![Confirmation Screen](assets/confirm-screen.webp)

---

#### Step D — Coordinator Review (`Review` tab)

1. Use the top **Actor** selector to switch from **Arun** to **Meena (Coordinator)**.
2. Open the **Review** tab and select **Sample 0072 · East school tap · Submitted**.
3. Inspect two coordinator paths:
   - **Accept for review** -> transitions report to `Accepted` and records the event timestamped in IST.
   - *(Alternative)* Submit a second synthetic draft and choose **Request information** without a reason -> blocked until a non-empty reason is entered; with a reason, the volunteer sees the guidance, revises, re-confirms, and resubmits (`Round 2`).

![Coordinator Review](assets/coordinator-screen.webp)

---

#### Step E — Deterministic Status Lookup (`Lookup` tab)

1. Switch back to **Arun** and open the **Lookup** tab.
2. Search **`0072`**.
3. Verify the exact stored status badge (`Accepted`), water source (`East school tap`), IST update timestamp, and latest actor (`Meena`).

![Status Lookup](assets/lookup-screen.webp)

---

## Path 2: Enabling Live Voice (Sarvam AI + Gemini)

When API keys with active quota are supplied, JalRelay enables browser PCM WAV recording (up to `25s` / `5 MiB`), Sarvam speech-to-text (`saaras:v4`) + readback TTS (`bulbul:v3`), and Gemini structured extraction (`gemini-3.5-flash-lite`).

1. Copy the template inside `backend/`:

   ```powershell
   Set-Location backend
   Copy-Item .env.example .env
   ```

2. Populate `SARVAM_API_KEY` and `GEMINI_API_KEY` in `backend/.env`.
3. Rebuild/restart the container:

   ```powershell
   docker compose up --build --wait app
   ```

4. Suggested multilingual sample utterances on the **Report** tab:
   - **Tanglish:** *"Nethu morning 7 ku east school tap-la sample eduthen. Sample number 0072. Innaiku morning 8:30 ku vial black aayirukku."*
   - **Ambiguity test (source clarification):** *"Sample 0072 from school tap..."* -> prompts to disambiguate between **East school tap** and **West school tap** rather than guessing silently.
   - **Voice approval:** During confirmation, speak *"yes submit"* (`en`), *"ஆம் சமர்ப்பிக்கவும்"` (`ta`), or *"aama submit pannu"` (`tanglish`).

> **Current Voice Quota Note**
> Repository CI and offline verification run without provider keys. Live voice testing in this environment requires active Sarvam AI and Gemini API credits; if keys are exhausted or unset, JalRelay degrades cleanly to typed entry without blocking submission or lookup.

---

## Running Verification Checks Locally

With Docker running (from `backend/`):

```bash
docker compose --profile dev build dev
docker compose --profile dev run --rm dev python -m pytest -q -m "not live and not e2e"
docker compose --profile dev run --rm dev python -m ruff check app tests ci contracts
docker compose --profile dev run --rm dev python -m ruff format --check app tests ci contracts
```

Wait for clean teardown of demo containers when finished:

```bash
docker compose down
```
