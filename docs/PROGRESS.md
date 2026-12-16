# Progress log

Newest entry at the top. Every PR adds one.

## 16/12/2026 · Cost limits

- Both deploy commands in the pipeline now use `--max-instances 1 --timeout 300`. The live
  service was already changed by hand; this stops the next deploy undoing it.
- Set up in Google Cloud, not in this repo:
  - Budget "portfolio-cap": A$20 a month across the billing account, with emails at 50%, 90%
    and 100% of actual spend before credits. It warns only; it does not stop spending.
  - Image cleanup on the `portfolio` registry: keep the 5 newest versions, delete others older
    than 7 days. One build stores 3 versions, so 5 versions is just under 2 builds.
- Next: Brief B (full rule set + DuckDB reconciliation).
- To check on the preview link: the app loads and the sample data shows 17 exceptions. This is
  the first PR to get a preview.

## 16/12/2026 · Brief A: walking skeleton

- Sample data generator: 502 ledger rows, 160 bank rows and a chart of accounts, with 17
  known errors listed in `data/sample/SEEDED_ERRORS.md`.
- First 3 rules: missing required fields, duplicate transaction ID, account not in the
  chart of accounts. Tests prove each finds exactly its seeded errors.
- `dq-recon data/sample` prints a count per rule. The Excel `--out` option comes in Brief C.
- Streamlit app (dark theme): sample data or uploaded CSVs, counts per rule, exception table.
  It does not ask for a bank file yet, because nothing uses one until Brief B.
- Dockerfile for Cloud Run.
- Next: merge for the first deploy, then Brief B (full rule set + DuckDB reconciliation).
- To check: this PR gets no preview link, because previews start after the first merge to
  `main`. After merging, open the live site and confirm the sample data shows 17 exceptions
  (8 missing fields, 5 duplicates, 4 unknown accounts), then try it on a phone.

## 16/12/2026 · Starter kit

- Added CLAUDE.md, CI/CD pipeline (ruff + pytest, Cloud Run deploy with PR previews),
  one-time Google Cloud setup script, this log.
- Next: Brief A, the walking skeleton (sample data generator, first 3 rules,
  CLI, minimal Streamlit app, Dockerfile) and the first deploy to Cloud Run.

## Plan

- [x] A · Walking skeleton, first deploy
- [ ] B · Full rule set + DuckDB reconciliation (ledger vs bank)
- [ ] C · Excel exceptions report + app polish (dark theme, phone-friendly)
- [ ] D · README for reviewers, screenshots, DECISIONS.md
