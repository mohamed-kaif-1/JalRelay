# JalRelay UI Implementation Plan (Pre-Baseline D2)

**Status:** Pre-baseline ready (awaiting D1-0 baseline SHA, `contracts/openapi.json`, canonical fixtures, and Docker dev environment).
**Owner:** Developer 2 (`feat/jalrelay-voice-ui`) | **Contract Target:** `1.0.0`
**Skills Applied:** `hallmark` (v2.0.0, App Screen / Operate discipline), `impeccable` (v4.11.1, Operate mode, Harden, Audit, Critique, Polish), `executing-plans`, `test-driven-development`, `verification-before-completion`.

---

## 1. Screens and API Dependencies

All routes are same-origin against `app/main.py` (`/api/v1/*`) in production or `tests/support/mock_app.py` (`:3001`) in D2 mock mode (visibly labelled `[MOCK MODE — LABELLED FIXTURES]`).

| Screen | Purpose & Layout | API Dependencies |
|---|---|---|
| **App Shell** (Persistent Top Bar) | Wordmark, synthetic-demo notice, actor switcher (`volunteer` / `coordinator`), language selector (`ta` / `en` / `tanglish`), primary nav (`Report`, `Lookup`, `Review` when coordinator). | `POST /api/v1/sessions` (bootstrap cookie + `csrf_token` + `provider_capabilities`), `POST /api/v1/sessions/actor`, `GET /api/v1/sources` |
| **A. Volunteer Report** | Desktop: two-column split (voice recorder + assistant turn card beside structured H2S fields). Mobile (`360px`) / tablet (`768px`): stacked voice panel above editable form. Shows captured, missing, and ambiguous fields distinctly. | `POST /api/v1/reports`, `GET /api/v1/reports` (resume drafts), `GET /api/v1/reports/{id}`, `POST /api/v1/reports/{id}/turns` (multipart audio), `PATCH /api/v1/reports/{id}` (typed recovery) |
| **B. Confirmation** | Dedicated review-and-confirm panel/view showing complete current snapshot (`source`, `sample_id` text with leading zeros, `h2s_observation`, `collected_at`, `observed_at` in IST, `appearance`), read-back audio + visible text, supported affirmation phrases, typed and voice confirm controls. Disabled when `missing_fields` non-empty; invalidated on any edit. | `POST /api/v1/reports/{id}/confirmation`, `POST /api/v1/reports/{id}/submit` (JSON `confirmation_method="button"` or multipart `confirmation_method="voice"`), `GET /api/v1/reports/{id}` (reconcile uncertain submit) |
| **C. Coordinator Review** | Visible/enabled for coordinator actor (403-protected server-side). Queue list (`submitted`, `needs_information`, `accepted`) + detail pane with full field snapshot, `submission_round`, chronological event history, `Accept` action, and `Request information` with mandatory non-empty `reason`. | `GET /api/v1/reports`, `GET /api/v1/reports/{id}`, `POST /api/v1/reports/{id}/review` (`accept` / `request_information` + `reason` + `expected_version`) |
| **D. Status Lookup** | Lookup form (`sample_id` or `report_id`, optional `source_id`, `collected_date`) + voice lookup button (`POST /api/v1/lookup/turns`). Renders `none` (teachable empty state), `one` (authoritative state, actor, IST timestamp, round, outstanding `reason`), and `multiple` (disambiguation list). | `POST /api/v1/lookup`, `POST /api/v1/lookup/turns` |

---

## 2. Reusable Components and Interaction States

Built in vanilla HTML, semantic landmarks (`<header>`, `<nav>`, `<main>`, `<section>`), modular CSS (`tokens.css`, `base.css`, `components.css`, `layout.css`), and ES modules (`app/static/js/*`):

1. **Field Group (`field-control.js`):** `<label>` above input/select, `aria-required` + visible `(required)` text, `aria-invalid`, `aria-describedby` linking to reserved `min-height: 1lh` helper/error slot. Constant `1px` border; focus ring via inset `outline: 2px solid var(--color-focus)`.
2. **Action Buttons (`button`):** Primary deep teal (`--color-accent`), secondary outlined (`--color-paper-2`), destructive/cancel restrained secondary. Explicit `type="button"` / `type="submit"`, minimum `44×44px` hit target, `white-space: nowrap`, disabled state uses all three channels (`disabled`, `opacity: 0.55`, `cursor: not-allowed`), loading preserves label width + inline spinner after 150ms.
3. **Voice Recorder & Playback (`recorder.js`, `audio-player.js`):** Separate `Record`, `Stop`, and `Cancel` buttons. Supported-MIME probing (`MediaRecorder.isTypeSupported` preferring `audio/webm;codecs=opus`, `audio/ogg;codecs=opus`, `audio/mp4`), hard 25-second auto-stop timer + 5 MiB size guard, explicit notice that unsaved recordings are lost on refresh. Playback widget plays server `audio_base64` (`audio/mpeg`) and always keeps visible `display_text` when `speech_status !== "ready"`.
4. **Status & Event Timeline (`status-badge.js`, `event-history.js`):** Status badges pair color + explicit text label (`Draft`, `Submitted`, `Needs information`, `Accepted`). Event history renders `<ol>` with `actor_name`, formatted IST timestamp, state transition, `submission_round`, and `reason` via `textContent` only (XSS-safe).
5. **Ambiguity & Clarification Prompts (`clarification-banner.js`):** Highlights ambiguous fields (e.g., multiple `"school tap"` matches or ambiguous AM/PM period) with clickable/keyboard candidate buttons that patch or populate the exact field.
6. **Accessible Confirmation Panel (`confirmation-panel.js`):** Native focus management to summary heading on open, Escape/Back returns to draft without submitting, locked until `missing_fields.length === 0`, stale `expected_version` automatically invalidates confirmation state.
7. **Live Region Announcer (`announcer.js`):** Dedicated `aria-live="polite"` status region and `aria-live="assertive"` error alert region for screen-reader state updates (recording started/stopped, saved version, errors).

---

## 3. Typography, Colors, Spacing, and Responsive Layout

### Font Policy & License Verification
- **Goldnic Exclusion:** Checked Goldnic license; it is a commercial proprietary font by CraftedType Studio without verified open-source web-embedding or repo-redistribution permission. Per specification, **exclude Goldnic** and use **Instrument Sans** for the JalRelay wordmark.
- **Self-Hosted Fonts (SIL OFL 1.1):** Self-host WOFF2 subsets + preserve `OFL.txt` notices under `app/static/fonts/`:
  - **English / Tanglish / Wordmark:** `Instrument Sans` (weights `400`, `500`, `600`, `700`; `font-display: swap`; `font-synthesis: none`; `font-variant-numeric: tabular-nums lining-nums` for IDs, rounds, timers, and dates).
  - **Tamil & Mixed-Script:** `Noto Sans Tamil` (weights `400`, `500`, `600`, `700`; `font-display: swap`). Combined stack `"Instrument Sans", "Noto Sans Tamil", ui-sans-serif, system-ui, sans-serif` ensures Latin digits/codes align cleanly while Tamil glyphs shape properly.
  - **Tamil Readability:** Body minimum `16px` (`1rem`), Tamil line-height `1.65` (English/Tanglish `1.55`), `letter-spacing: 0` on Tamil and mixed-script text (never negative tracking that clips vowel signs), `overflow-wrap: break-word; min-width: 0` on grid/flex containers, and 35% button/label expansion budget.

### Design Tokens (`app/static/css/tokens.css`, OKLCH)
- **Surfaces (off-white, tinted toward teal hue 190):** `--color-paper: oklch(97.6% 0.008 190)`, `--color-paper-2: oklch(95.2% 0.012 190)`, `--color-surface: oklch(99.3% 0.004 190)`, `--color-rule: oklch(86.0% 0.014 190)`, `--color-field-border: oklch(61.0% 0.020 190)` (≥ 3:1 input edge contrast).
- **Text (dark readable ink):** `--color-ink: oklch(19.0% 0.020 195)` (> 12:1 on paper), `--color-ink-2: oklch(31.0% 0.018 195)`, `--color-muted: oklch(46.0% 0.016 195)` (≥ 4.5:1 on paper).
- **Primary Deep Teal & Focus:** `--color-accent: oklch(40.0% 0.095 190)`, `--color-accent-hover: oklch(34.5% 0.095 190)`, `--color-accent-active: oklch(30.0% 0.090 190)`, `--color-accent-soft: oklch(92.0% 0.032 190)`, `--color-accent-ink: oklch(98.5% 0.006 190)` (> 7:1 on accent), `--color-focus: oklch(44.0% 0.140 195)`.
- **Semantic Status (always paired with text):**
  - Submitted / Info: `--color-info: oklch(42.0% 0.100 225)` on `oklch(93.5% 0.025 225)`
  - Accepted / Success: `--color-ok: oklch(41.0% 0.115 152)` on `oklch(93.0% 0.035 152)`
  - Needs info / Warning: `--color-warn: oklch(47.0% 0.130 68)` on `oklch(94.0% 0.045 78)`
  - Error / Missing: `--color-error: oklch(46.0% 0.165 25)` on `oklch(94.0% 0.035 25)`
- **Spacing & Radii:** `--space-3xs: 2px`, `--space-2xs: 4px`, `--space-xs: 8px`, `--space-sm: 12px`, `--space-md: 16px`, `--space-lg: 24px`, `--space-xl: 40px`, `--space-2xl: 64px`; `--radius-input: 8px`, `--radius-card: 12px`, `--radius-pill: 999px`.
- **Motion:** State transitions only (`150ms`–`220ms` `--ease-out` on `transform`/`opacity`/`background-color`/`border-color`, never `transition: all`, never animated focus ring). `@media (prefers-reduced-motion: reduce)` collapses transitions while keeping loading state labels visible.

### Responsive Layout & Zoom
- `html, body { overflow-x: clip; }`; capped centered workspace `max-width: 1360px`; grid tracks use `minmax(0, 1fr)`.
- **360px:** Single-column stacked cards, full-width 44px+ controls, wrapped nav tabs/segmented controls without horizontal overflow, row-stacked tables.
- **768px:** Compact header, stacked or narrow-split form, unobstructed focus order.
- **1440px & 200% Zoom:** Two-column workspace (`minmax(0, 1fr)` + `minmax(0, 1.15fr)`), readable 65–75ch prose limits, zero clipped labels or overlapping sticky bars.

---

## 4. State, Failure, and Security Behavior

- **Loading:** Skeleton rows/cards for report list/detail; inline disabled button label (`Saving…`, `Processing voice…`, `Submitting…`) preventing double-submission.
- **Empty:** Instructional empty states (`No draft selected — start a new report or record an observation`, `No matching records found for that ID`).
- **Validation (`422`):** Inline field errors bound with `aria-describedby`, focusing first invalid control on submit failure; preserves unsaved typed values; preserves `"0072"` leading zeros (`type="text"` + `inputmode="numeric"` or text, never `type="number"`).
- **Microphone Permission & Capability:** Probe `navigator.mediaDevices?.getUserMedia` and `MediaRecorder.isTypeSupported`. On `NotAllowedError` / `NotFoundError` / unsupported MIME, show non-blocking guidance and focus the typed field recovery form.
- **No-Key (`503 KEY_NOT_SET` / `provider_capabilities` false):** Disable voice turn capture with explicit explanation (`Voice transcription unavailable: API key not configured. Use typed fields below.`); keep full typed report, confirmation, coordinator review, and typed lookup operational.
- **Timeout (`504`) & Uncertain Receipt Recovery:** Preserve stable `request_id` (UUID v4) in memory for retries of the exact same `(operation, actor_id, payload)` until payload or actor changes. Offer explicit `Retry same request` and `Check saved state` (`GET /api/v1/reports/{id}`).
- **Quota (`429 USAGE_LIMIT`):** Clear banner with remaining-flow guidance to typed entry; no silent retry loops.
- **TTS Failure (`200` + `speech_status="unavailable"`):** Persist state cleanly, show reply `display_text` with muted note (`Audio playback unavailable; text shown above`).
- **Stale Version (`409 STALE_VERSION` / `CONFIRMATION_INVALID`):** Invalidate local confirmation token immediately, reload authoritative `GET /api/v1/reports/{id}`, surface non-destructive conflict notice showing latest server version, and prevent overwriting newer data.
- **Actor Switch (`T12`):** Immediately abort active `MediaRecorder` / discard unsent audio blob, abort pending `AbortController` voice/confirmation requests, clear stale report selection/confirmation tokens/draft error state, call `POST /api/v1/sessions/actor`, and reload actor-scoped reports.
- **XSS Safety (`T10`):** Zero `innerHTML` with server/transcript/reason strings; strictly `textContent` and `document.createElement`.

---

## 5. Per-Phase Test Cases & Evidence Matrix

| Phase | Required Automated & Manual Checks | Evidence Recorded |
|---|---|---|
| **D2-0** | Contract/fixture validation against D1 `contracts/openapi.json` & fixtures; mock server `:3001` tests for `/healthz`, `KEY_NOT_SET`, ambiguity, `409`, `429`, `speech_status="unavailable"`. | `pytest tests/support` / `tests/ui` exits + Ruff clean + verified remote SHA. |
| **D2-1** | Mocked HTTPX unit tests (`test_sarvam.py`, `test_gemini.py`, `test_pipeline.py`): missing key → `KEY_NOT_SET`, timeout → `504` / clean abort, malformed JSON rejected, `>5 MiB` / `>25s` rejected, quota `429`, prompt injection never returns actor/lifecycle fields, ambiguous time keeps `period=None`, usage counters accurate without key leaks. Live 30-case corpus if keys/credits verified (≥9/10 critical fields per style); else `BLOCKED_LIVE`. | Separate mocked vs live counts/denominators + Ruff clean + pushed SHA. |
| **D2-2** | `test_templates.py`: canonical `sample_id` (`"0072"`) and IST timestamps identical in `display_text` and `speech_text`; native Tamil TTS script vs Romanized Tanglish display. `test_browser_states.py` (Playwright): sample `0072` leading zeros, no-key typed recovery, ambiguous school tap selection, complete summary + edit invalidation, role switch stops recording & clears stale state, `409` reload, same-`request_id` retry, `<script>` transcript rendered as literal text, 360/768/1440px & 200% zoom + keyboard nav + Impeccable critique fixes. | Playwright pass output, Impeccable critique/audit log, `sloplint`/a11y checks, pushed I1 input SHA. |
| **D2-3** | Separate test checkout at exact I1 SHA: real API CSRF/Origin/cookie checks, typed E2E journey before voice, 30 utterances (if pending), 6 full real-voice journeys (2/style, 0 wrong confirmed critical fields), 10 spoken corrections, typed comparison & latency median/max, Chrome + Edge actual version rendering/keyboard checks. | Browser versions, E2E test outputs, speech evaluation table, typed benchmark, pushed fix SHA. |
| **D2-4** | Impeccable audit/harden/polish pass, ≤ 3-minute demo script + capture (honestly labelled synthetic/live status), text-readable PDF pitch deck (≤ 30 pages, ≤ 10 MB), complete D2 handoff form. | Verified artifact limits, 400-line check across all files, git exclude/secret audit, final I2 input SHA. |
