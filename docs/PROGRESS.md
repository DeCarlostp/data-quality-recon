# Progress log

Newest entry at the top. Every PR adds one.

## 16/12/2026 · Brief B: full rule set and bank reconciliation

- 4 new rules: journal does not balance, date outside the reporting period or in the future,
  negative or zero amount, cost centre not valid for the account (a warning). The sample ledger
  now has 40 known errors; the first 17 are unchanged.
- The chart of accounts needs a new `cost_centres` column. Older chart files get a message
  naming the missing column.
- The ledger and bank files need a new `reference` column (EFT or invoice reference). Its values
  can be blank.
- Bank reconciliation in DuckDB (`src/dq_recon/sql/reconcile.sql`): matches by reference first
  (within 10 business days, so a reference reused monthly cannot pair the wrong months), then by
  amount within 3 business days. Lists amount mismatches (same reference, different
  amount) and items missing from either side. Descriptions are never used to match.
- The sample bank file has 10 known differences, 40 ledger payments with no bank reference, and 8
  lines worded differently from the ledger that must still match. Tests prove each one.
- The totals check runs from opening balance to closing balance and shows any unexplained amount.
- The app asks for the bank file, reporting period and cash account. The CLI prints the
  reconciliation and has `--from`, `--to` and `--cash-account`.
- Added `docs/DECISIONS.md`.
- Next: Brief C (Excel exceptions report + app polish).
- To check on the preview link, using the sample data:
  - Data quality shows 40 exceptions.
  - Bank reconciliation shows 154 matched and 10 to look into: 3 mismatches, 3 missing from the
    bank and 4 missing from the ledger. 114 matched by reference, 40 by amount and date.
  - The totals check is green, with a closing balance of $2,453,911.45 and a $0.00 difference.
  - Changing "Period end" to 30/09/2025 raises the date exceptions.
  - It reads well on a phone.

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
- [x] B · Full rule set + DuckDB reconciliation (ledger vs bank)
- [ ] C · Excel exceptions report + app polish (dark theme, phone-friendly)
- [ ] D · README for reviewers, screenshots, DECISIONS.md
