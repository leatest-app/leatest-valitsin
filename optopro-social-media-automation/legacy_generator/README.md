# legacy_generator — provenance notice

This directory holds a byte-for-byte, version-controlled copy of the
originally uploaded production snapshot of the Gemini-writing content
generator (Cloud Run service `timo-botti-tehdas`), imported so that the
Gemini → OpenAI writer migration has a clean git baseline to diff against.

**This is not a live connection to the actual production repository.**
No Claude Code session in this project has ever had access to the real
`timo-botti-tehdas` source repository or its branches. The only source
available was a one-time chat file upload (`main.py` +
`requirements.txt`), with no git history, branch, or known origin repo of
its own. This directory reproduces that upload exactly as received, then
the OpenAI migration is applied as a separate, reviewable commit on top of
it.

**Do not confuse this with `../tehdas/`.** "Factory" (the generator
described in Product Owner instructions) is the English translation of
the Finnish word "Tehdas" — but `../tehdas/` in this repository is a
different, already-approved, non-generative ingestion service built
earlier in this project specifically to remove generative AI from that
component, per OES-002 Editorial Governance. The two must never be
merged or conflated. `legacy_generator/` is the component being migrated
here; `tehdas/` is untouched by this work.

## Configuration (required environment variables)

| Variable | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | Yes | OpenAI API key. Read from the environment only — never hardcoded, logged, or returned in an HTTP response. Production value must come from Google Secret Manager via the Cloud Run secret-injection mechanism, not a plain environment variable literal. |
| `OPENAI_MODEL` | No | Model identifier passed to `client.responses.create(model=...)`. **This is intentionally an environment variable, not a hardcoded value**, so the model can be changed later without a code deployment. If unset, falls back to the `DEFAULT_OPENAI_MODEL` constant in `main.py`, currently `"gpt-5.6"`. The fallback constant exists only as a safety default for local/test runs — production deployments should always set `OPENAI_MODEL` explicitly rather than relying on the code-level default. |

No other environment variables were added or changed by this migration;
`SPREADSHEET_ID` remains a module-level constant in `main.py`, matching
the original Gemini implementation (not part of this task's scope).
