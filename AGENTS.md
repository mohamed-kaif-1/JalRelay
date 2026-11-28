# JalRelay repository guidance

- Use the assigned branch. Backend work goes on `dev/backend` and follows the shared API and phase gates. Coordinate with the frontend owner before changing frontend-owned paths or shared interfaces.
- The same-origin FastAPI app owns validation, authorization, confirmation, and SQLite mutations. Voice providers propose data. Use synthetic reports, keep provider keys on the server, and preserve key-free startup.
- Backend ownership includes the API, domain, storage, canonical contracts, Docker, CI, and backend tests. Frontend ownership includes voice adapters, presentation, static assets, browser tests, and demo material.
- Keep source files within 400 lines. Stage explicit owned paths. Keep developer kits, local databases, credentials, recordings, and raw transcripts outside commits.
- Verify each phase in Docker on the exact commit and record the evidence. Keep offline, live, and manual results distinct. Coordinate integration after both tracks are validated.
