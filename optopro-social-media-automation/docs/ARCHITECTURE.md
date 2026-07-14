# Architecture

## Verified execution flow

```text
ChatGPT (Editor-in-Chief)
    writes + approves title, post_text, fb_text, ig_text, hashtags
        |
        v
   [avoin kysymys: mikä kutsuu Tehtaan endpointia — päätetään erikseen]
        |
        v  HTTP POST (JSON)
+-------------------+
|      Tehdas       |   validoi payloadin, tarkistaa duplikaatit,
|  (main_tehdas)     |   kirjoittaa yhden rivin muuttumattomana
+-------------------+
        |
        v  append (status=READY)
   Google Sheets: Schedule
        |
        v  (ajastettu / laukaistu ajo)
+-------------------+
|     Postimies      |   lukee tämän päivän READY-rivit,
|  (main_postimies)  |   claimaa PROCESSING, lähettää yhden
+-------------------+   sähköpostin, merkitsee SENT/ERROR
        |
        v
   info@leatest.fi (yksi email per Schedule-rivi)
```

## Sheet columns (exact order, do not rename)

```text
publish_date  publish_time  channel  title  post_text  fb_text  ig_text  hashtags  status  notes
```

`tehdas/main.py:COLUMNS` and the column-index reads in `postimies/main.py`
both depend on this exact order and count (10 columns, A–J).

## Tehdas ingestion contract

Required fields: `publish_date`, `publish_time`, `title`, `post_text`.
Optional string fields (may be empty, must be present as strings once
stored): `channel`, `fb_text`, `ig_text`, `hashtags`, `notes`.

- Text fields are stored exactly as received — no trimming, no rewriting,
  no enrichment.
- `publish_date` is parsed only to build the duplicate-check key
  (`YYYY-MM-DD`, `MM/DD/YYYY`, or `DD.MM.YYYY` all accepted); the stored
  value is the original string as supplied.
- Any `status` supplied by the caller is ignored. The service always sets
  `READY` internally after validation and duplicate-check pass, never
  before.
- Duplicate key: `publish_date (normalized) + publish_time + title`,
  checked against existing rows in **any** of `READY`, `PROCESSING`,
  `SENT`, `REVIEW`, `ERROR` — not only `SENT` rows.
- A row is only ever written once validation and the duplicate check both
  pass (`ingest()` in `tehdas/main.py`) — no partial rows.

## Postimies status lifecycle

```text
READY --(claimed)--> PROCESSING --(SMTP ok)--> SENT
                          |
                          +--(SMTP fails)--> ERROR
```

- A row is selected only when `status == READY` for today's `publish_date`.
- The row is moved to `PROCESSING` *before* the email is sent. If that
  claim write itself fails, the row is left untouched and no email is
  sent for it in this run (`outcome: claim_failed`).
- Only after a successful SMTP send does the row move to `SENT`.
- If SMTP send fails, the row moves to `ERROR`.
- `PROCESSING` and `ERROR` rows are never picked up automatically by a
  later run — they require manual review before any retry.
- If SMTP succeeds but the `SENT` write fails, the row is deliberately
  left in `PROCESSING` and a `DELIVERY_UNCERTAIN` error is logged. The
  row is *not* reverted to `READY` and is *not* auto-resent, because that
  could send the same email twice. See Known Limitation below.

## Known limitation: this is not a transactional exactly-once guarantee

Google Sheets does not support atomic compare-and-swap on a cell. Two
genuinely simultaneous invocations of Postimies could both read a row as
`READY` before either has written `PROCESSING`, and both would then send
an email for it. The `PROCESSING` claim step closes the *crash-recovery*
gap (send succeeds, status write fails, or process dies mid-run — see
Test 8 / Test 10 in `docs/VALIDATION_REPORT.md`), but it does not by
itself make two *concurrent* invocations mutually exclusive.

The safeguard against that scenario is infrastructure-level: run the
service with `max-instances=1` and `concurrency=1` so that only one
invocation can execute at a time (see `docs/DEPLOYMENT_PLAN.md`). SMTP
and Google Sheets are two independent systems; nothing in this design
claims exactly-once delivery across both.

## Open question (explicitly deferred)

What authenticates and calls Tehdas's new HTTP endpoint, and how
ChatGPT-approved content is actually transported to it, is **not decided
in this phase** and was explicitly left for a separate decision by the
Product Owner. This document only defines the payload contract Tehdas
expects to receive.
