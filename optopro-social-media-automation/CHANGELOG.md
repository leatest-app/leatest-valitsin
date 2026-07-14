# Changelog

## [Unreleased — local, not deployed]

### Tehdas — rewritten as deterministic ingestion service

- Removed: Gemini/`google.genai` client, `MODEL_ID`, `TIMO_STRATEGY`
  prompt, automatic topic invention, LI/FB/IG/TAGS content generation,
  the `tarkista_laatu` quality filter, and automatic `READY` approval of
  generated content.
- Added: HTTP JSON ingestion endpoint (`main_tehdas` → `ingest()`) that
  validates a caller-supplied, already-approved content package and
  writes it unchanged to `Schedule`.
- Added: payload validation (`validate_payload`) — required fields,
  date/time format checks, externally supplied `status` ignored.
- Added: duplicate prevention keyed on `publish_date + publish_time +
  title`, checked against rows in any of `READY`, `PROCESSING`, `SENT`,
  `REVIEW`, `ERROR` — returns HTTP 409 with the existing row number.
- Added: 9 automated tests (`tehdas/test_main.py`), all passing against
  mocked Sheets access.
- Removed unused dependencies from `requirements.txt`: `google-genai`,
  `pydantic` (neither was actually imported in the prior source either).

### Postimies — status lifecycle hardened

- Changed: status sequence from `READY → send → SENT` to
  `READY → PROCESSING → send → SENT`, with `PROCESSING → ERROR` on SMTP
  failure. Row is claimed (written as `PROCESSING`) *before* the email is
  sent.
- Added: per-row `try/except` around the claim, send, and final status
  update steps, so one row's failure does not abort processing of other
  rows and does not silently leave a sent email unmarked.
- Added: `DELIVERY_UNCERTAIN` high-severity log entry for the specific
  case where SMTP succeeds but the `SENT` write fails — row is left in
  `PROCESSING` and is never auto-resent.
- Changed: empty `fb_text`/`ig_text` now omit that channel's section from
  the composed email instead of rendering an empty block; the email is
  still sent as a single message.
- Confirmed unchanged (verified during read-only analysis, not modified):
  one email is composed and sent per matching `Schedule` row; there was
  never a per-channel-column send loop.
- Added: 10 automated tests (`postimies/test_main.py`), all passing
  against mocked Sheets and SMTP access.
- Removed unused dependencies from `requirements.txt`: `google-genai`,
  `pydantic` (neither was ever imported in Postimies).

### Documentation

- Added `README.md`, `docs/ARCHITECTURE.md`, `docs/VALIDATION_REPORT.md`,
  `docs/DEPLOYMENT_PLAN.md`, `docs/ROLLBACK_PLAN.md`.

### Explicitly not done in this change

- No deployment to Cloud Run.
- No change to Cloud Scheduler or IAM.
- No real email sent, no production Sheet read or written.
- No decision on what calls Tehdas's new endpoint or how it
  authenticates — left open per Product Owner instruction.
