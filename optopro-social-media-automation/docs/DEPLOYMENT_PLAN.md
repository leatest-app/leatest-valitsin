# Deployment Plan

**Not executed.** This is a proposal only, prepared per the Product
Owner's Phase 2 instructions. No Cloud Run service, Cloud Scheduler job,
or IAM binding has been touched.

## Prerequisites before any deployment

1. Product Owner reviews this plan and `docs/VALIDATION_REPORT.md`.
2. Product Owner decides the open question in `docs/ARCHITECTURE.md`
   (what calls Tehdas's new endpoint, and how it authenticates). Tehdas
   should not be deployed publicly-invocable until that decision is made.
3. Existing production source for both services is backed up (see
   `docs/ROLLBACK_PLAN.md`) before any redeploy.

## Tehdas

- Deploy target: Cloud Run service (HTTP), same runtime as today
  (`functions-framework`-compatible container).
- **Remove or disable the existing Cloud Scheduler trigger** that
  currently fires Tehdas on Tuesdays/Thursdays to generate content — that
  trigger drove the old generative flow and has no role in the new
  deterministic ingestion service. Tehdas is now invoked on demand by
  whatever caller submits approved content (undecided, see above).
- Recommended safeguards: `--max-instances=1 --concurrency=1`. These
  reduce the chance of two ingestion calls racing on the duplicate check,
  though the primary defense against duplicates is the duplicate-key
  check itself (`publish_date + publish_time + title`).
- Require authentication on the endpoint (Cloud Run "require
  authentication" + IAM invoker role, or an API key/service-to-service
  token) once the caller is decided. Do not deploy with unauthenticated
  public access.
- Environment: no `SENDER_PASSWORD` needed (Tehdas never sends email).
  Needs Sheets write scope via the service's existing Application
  Default Credentials, same as today.

## Postimies

- Deploy target: unchanged (same Cloud Run / Cloud Functions service the
  current production code runs on).
- **Recommended safeguards:** `--max-instances=1 --concurrency=1`, so
  that only one invocation can process the sheet at a time. This is the
  primary defense against two overlapping runs both sending the same
  row's email (see `docs/ARCHITECTURE.md` → "Known limitation").
- **Cloud Scheduler retry settings:** recommend setting retry count to
  `0` (no automatic retry on non-2xx response) for the trigger that calls
  Postimies. A failed run now leaves affected rows in `PROCESSING` or
  `ERROR` by design — an automatic retry would re-run the whole function
  against rows that may already be correctly in a non-`READY` state,
  which is safe, but a retry is not needed to recover a stuck row (that
  requires manual review, not a retry).
- **Scheduler timezone:** confirm and document the existing Cloud
  Scheduler job's timezone (must match the intended `publish_time`,
  `Europe/Helsinki` expected but NOT VERIFIED from source — this lives in
  Scheduler config, not in `postimies/main.py`).
- **Scheduler frequency:** confirm and document the existing trigger
  frequency (NOT VERIFIED from source — Postimies itself runs once per
  invocation and processes all of today's READY rows in that run; it does
  not need to run more than once a day, and running it more than once a
  day is exactly the scenario the `PROCESSING` status is designed to make
  safe rather than to invite).
- **Service timeout:** confirm the Cloud Run/Functions timeout is long
  enough to process the maximum expected number of READY rows for a
  single day (each row does one blocking SMTP send).
- Environment: unchanged — `SENDER_PASSWORD`, `SPREADSHEET_ID`.

## Rollout sequence (once approved)

1. Deploy Tehdas first, with authentication enabled and its old
   Scheduler trigger removed. Do not point any production caller at it
   yet.
2. Smoke-test Tehdas against a **non-production** sheet or a disposable
   test range, using the payload contract in `docs/ARCHITECTURE.md`.
3. Deploy Postimies with the `PROCESSING` lifecycle. Because the READY
   row format is unchanged (same 10 columns), this is compatible with
   rows already sitting in the sheet from the old Tehdas.
4. Monitor the next scheduled Postimies run's logs for `PROCESSING`,
   `SENT`, `ERROR`, and any `DELIVERY_UNCERTAIN` entries.
5. Only after that run is confirmed healthy, connect a real caller to
   Tehdas's endpoint per the Product Owner's separate decision.

## Explicitly out of scope for this deployment

- Building or choosing the mechanism that feeds ChatGPT-approved content
  into Tehdas.
- Any change to how ChatGPT produces or approves content.
