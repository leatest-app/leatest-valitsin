# Validation Report

All tests run locally against mocked Google Sheets (`FakeSheets` test
doubles) and a mocked SMTP send function. No production Sheet was read or
written; no real email was sent.

## How to reproduce

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt -r tehdas/requirements.txt -r postimies/requirements.txt
cd tehdas && python -m pytest -q
cd ../postimies && python -m pytest -q
```

## Results

**Tehdas — `tehdas/test_main.py`: 9 passed**

| # | Test | Outcome |
|---|------|---------|
| 1 | Valid payload → one unchanged READY row | pass |
| 2 | Missing `title` → HTTP 400, no append | pass |
| 3 | Missing `post_text` → HTTP 400, no append | pass |
| 4 | Empty `fb_text`/`ig_text` → accepted | pass |
| 5 | Duplicate key → HTTP 409, no append, existing row number reported | pass |
| 5b | Duplicate blocked regardless of existing row's status (READY/PROCESSING/SENT/REVIEW/ERROR) | pass |
| 6 | No `genai`/`generate_content` import or call anywhere in `tehdas/main.py` (AST-checked) | pass |
| 7 | Payload text preserved exactly, including quotes/newlines/double spaces | pass |
| 8 | Externally supplied `status` cannot override internally-set `READY` | pass |

**Postimies — `postimies/test_main.py`: 10 passed**

| # | Test | Outcome |
|---|------|---------|
| 1 | READY row → PROCESSING → one email → SENT | pass |
| 2 | SMTP failure → ERROR, no SENT | pass |
| 3 | PROCESSING row ignored | pass |
| 4 | ERROR row ignored | pass |
| 5 | SENT row ignored | pass |
| 6 | Empty FB/IG → one email, only populated channel sections rendered | pass |
| 7 | PROCESSING claim failure → SMTP never called | pass |
| 8 | SMTP succeeds, SENT write fails → row stays PROCESSING, `DELIVERY_UNCERTAIN` logged | pass |
| 9 | Two READY rows → two emails, one per row | pass |
| 10 | Second invocation after first has claimed/sent a row → row not resent | pass |

Command output (2026-07-14, local run in an isolated virtualenv):

```text
tehdas:     9 passed in 0.22s
postimies: 10 passed in 0.14s
```

## Known limitation (disclosed, not a defect)

Test 10 validates *sequential* re-invocation, which is what the
`PROCESSING` claim actually guarantees on its own. It does **not** prove
mutual exclusion between two *simultaneously* running invocations —
Google Sheets has no atomic compare-and-swap, so two truly parallel
invocations could both read the same row as `READY` before either writes
`PROCESSING`. That gap is closed at the infrastructure level
(`max-instances=1`, `concurrency=1`), not by application logic alone. See
`docs/ARCHITECTURE.md` → "Known limitation" and `docs/DEPLOYMENT_PLAN.md`.

This system reduces duplicate-send risk to a documented, narrow window
that requires simultaneous overlapping execution to trigger, and turns
any leftover risk into a `PROCESSING`/`DELIVERY_UNCERTAIN` state that
requires manual review rather than a silent duplicate send. It does not
claim to be a transactional exactly-once guarantee.
