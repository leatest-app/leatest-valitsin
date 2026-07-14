# Rollback Plan

Nothing has been deployed yet, so no rollback is currently required. This
plan applies only after the changes in this repository are deployed per
`docs/DEPLOYMENT_PLAN.md`.

## What is preserved for rollback

The original downloaded production source (before this rewrite) is
preserved as of this analysis:

- Original Postimies `main.py` / `requirements.txt` — read in full during
  the read-only analysis phase; content is reproduced in this session's
  history and can be restored verbatim if needed.
- Original Tehdas `main.py` / `requirements.txt` — same.

Before deploying, the Product Owner should also export the current
production revision's source directly from each Cloud Run service's
"Source" tab (or `gcloud run services describe`) as an independent,
timestamped backup, since Cloud Run keeps prior revisions but a manual
export is the fastest path back to exact original source if needed.

## Rollback steps

### If a new Postimies deployment misbehaves

1. In Cloud Run, open the Postimies service → **Revisions**.
2. Identify the last known-good revision (the one running before this
   change was deployed).
3. Route 100% of traffic back to that revision (Cloud Run supports this
   without a new build — it is immediate).
4. Re-enable the previous Cloud Scheduler retry/trigger configuration if
   it was changed as part of this rollout.
5. Any rows left in `PROCESSING` or `ERROR` by the new code must be
   reviewed manually before the old code processes the sheet again — the
   old code has no awareness of `PROCESSING`/`ERROR` and will not touch
   rows that aren't `READY`, so no automatic double-send can happen
   during rollback, but a human should check the sheet's current state
   first.

### If a new Tehdas deployment misbehaves

1. Since Tehdas's old (generative) trigger is being removed as part of
   this change, rolling back Tehdas means restoring the previous
   revision **and** re-enabling its old Cloud Scheduler trigger.
2. Route 100% of traffic back to the last known-good revision in Cloud
   Run → **Revisions**.
3. Disable/remove authentication added for the new HTTP endpoint if it
   is not compatible with the restored revision.

### If both must be rolled back together

Roll back Postimies first (it only reads the sheet), then Tehdas. This
avoids a window where the new Tehdas could write rows in a format the old
Postimies doesn't expect (the column order is unchanged in this proposal,
so this is a precaution, not a known incompatibility).

## What rollback does not need to undo

No Google Sheet data is deleted or rewritten destructively by either
service in this design — Tehdas only appends new rows, Postimies only
updates a single status cell per row it processes. Rolling back code does
not require repairing sheet data, only reviewing rows left in
non-terminal (`PROCESSING`) states as noted above.
