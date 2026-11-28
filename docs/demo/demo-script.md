# JalRelay 3-Minute Demonstration Script

**Target Duration:** 2 minutes 50 seconds (<= 3:00 cap).
**Disclosure Requirement:** Every actor, water source, sample ID (`0072`), and observation shown is synthetic demo data. Do not record live footage until I1 integration + free provider keys are verified.

---

| Time | Screen / Action | Spoken / Visible Narration | Verification Notes |
|---|---|---|---|
| **0:00–0:20** | Title + App Shell (`no-key` / configured startup) | "JalRelay is a voice-first handoff tracker for village H2S vial water observations. Everything shown uses synthetic demo actors and sources. Notice the main interface starts cleanly without secrets, and typed recovery works offline." | Show top bar, actor switcher, and language selector (`en`, `ta`, `tanglish`). |
| **0:20–1:05** | Screen A: Voice Turn + Ambiguity Clarification (Tanglish / Tamil) | Volunteer clicks **Record**, speaks: *"Nethu morning 7 ku school tap-la sample eduthen. Sample number 0027. Innaiku morning 8:30 ku vial black aayirukku."* App retains `0027` and asks which school tap (`School Kitchen Tap` vs `School Entrance Tap`). Volunteer selects `School Entrance Tap`. | Demonstrates guided extraction without guessing ambiguous aliases. |
| **1:05–1:40** | Screen A -> Screen B: Correction + Current-Version Confirmation | Volunteer corrects sample ID to `0072` (leading zero preserved). Clicks **Review and confirm** to hear/read full summary (`0072`, IST times, `blackened`). Shows an edit invalidates confirmation, then confirms explicitly (`yes submit` or button). | Proves version-bound confirmation & leading-zero preservation. |
| **1:40–2:15** | Screen C: Coordinator Review + Resubmission / Accept | Switch Sample actor to **Coordinator**. Open submitted report, inspect fields and chronological event history, demonstrate **Accept** (or **Request information** with mandatory reason -> volunteer round-2 resubmission). | Proves server-enforced roles, reason requirement, and event trail. |
| **2:15–2:35** | Screen D: Status Lookup | Volunteer switches back and queries `0072` (spoken or typed). App reads back exact stored state, actor, IST timestamp, and submission round. | Proves zero invented statuses. |
| **2:35–2:55** | Honest Scope & Limitations | Summarize measured accuracy, latency, typed fallback, and open pilot questions (practitioner template validation, coordinator adoption, real auth deferred). | Explicit no-overclaim close. |
