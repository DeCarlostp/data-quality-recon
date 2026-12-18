# Progress log

Newest entry at the top. Every PR adds one. What the PRs taught is under [Lessons](#lessons).

## 17/12/2026 · Humanizer rule

- Added rule 9 to `CLAUDE.md`: prose in the README, the Lessons below and DECISIONS.md goes
  through the Humanizer skill before a PR. Numbers, links, code, paths and headings stay as they
  are.
- No code or app changes, and no existing prose was edited.
- Next: unchanged from Brief D below.
- To check on the preview link: nothing new. The app opens with the sample data showing 40
  exceptions, 154 matched and a $0.00 unexplained difference, as before.

## 17/12/2026 · Brief D: README for reviewers

- Rewrote `README.md` for someone with 2 minutes: summary and live link, what it does, results on
  the sample data, an architecture diagram, engineering decisions (linking DECISIONS.md), lessons
  (linking the section below) and how to run it locally.
- Added 4 screenshots in `docs/screenshots/`, taken with a headless browser from the app running
  locally on the sample data: summary numbers, Exceptions tab, Reconciliation tab with the totals
  check, and phone width (iPhone 13 size).
- No code changes. DECISIONS.md already covered the decisions the README links to.
- Edited the README prose for plain wording: fewer bold labels, named actors instead of the
  passive, and a plainer footer. Numbers, links, commands, paths, headings and screenshots are
  unchanged.
- The reconciliation bullet no longer claims every file closes to $0.00: it says the tool
  shows any unexplained difference, and that on the sample data it is $0.00.
- Next: all four briefs are done. Possible follow-ups: pin GitHub Actions to commit SHAs instead
  of version tags; handle Queensland public holidays in the business-day windows.
- To check on the preview link and on GitHub:
  - The README renders on the PR's branch, the 4 images show, and every link works (live app,
    DECISIONS.md, the Lessons section, SEEDED_ERRORS.md).
  - The figures in the README match the app: 40 exceptions, 154 matched (114 by reference, 40 by
    amount and date), 10 to look into and a $0.00 unexplained difference.

## 17/12/2026 · Brief H: housekeeping

- GitHub Actions warned that some pipeline steps still ran on Node 20. Every action in
  `pipeline.yml` now uses a version that runs on Node 24:
  - `actions/checkout` v4 → v7
  - `astral-sh/setup-uv` v5 → v10.4.2 (setup-uv no longer publishes a `v10` tag that follows
    the latest release, so it is pinned to the exact version)
  - `google-github-actions/auth` v2 → v3
  - `google-github-actions/setup-gcloud` v2 → v3
- Nothing else in the pipeline changed: same steps, same inputs, same deploy settings.
- Added `.claude/settings.json`, which turns off the automatic Claude attribution lines on
  commits and PRs.
- Next: Brief D (README for reviewers, screenshots, DECISIONS.md).
- To check on the preview link and in the PR's Actions run:
  - The "test" and "deploy" jobs pass, and the run summary shows no Node 20 warning.
  - The preview link is posted on the PR as before, and the app opens with the sample data
    showing 40 exceptions, 154 matched and a $0.00 unexplained difference.

## 16/12/2026 · Brief C: Excel report and app polish

- Excel report (`src/dq_recon/report.py`): a Summary tab with the counts and the full totals check
  ending in PASS or FAIL, one tab per rule (errors before warnings), then a Reconciliation tab
  with the items to look into first and the matched lines below them.
- `dq-recon data/sample --out report.xlsx` writes it. The app has a "Download Excel report" button.
- App: total exceptions, matched and unexplained difference as large numbers at the top, then
  Exceptions and Reconciliation tabs. Exceptions filter by rule and severity.
- The reporting period and cash account moved into a section that opens when tapped, so the
  results come first on a phone.
- Checked at 390px wide: tables scroll sideways inside their own box and the page does not.
- Fixed: on the live site, a date with the year mistyped as 0025 was shown as 25.
- Added the Lessons section below.
- Next: Brief D (README for reviewers, screenshots).
- To check on the preview link, on a phone, using the sample data:
  - The top shows 40 exceptions, 154 matched and a $0.00 unexplained difference.
  - "Download Excel report" opens a workbook with 9 tabs. Summary ends with "Unexplained
    difference" $0.00 and PASS.
  - Filtering by the rule "Duplicate transaction ID" shows 5 of 40. Filtering by the severity
    "Warning" instead also shows 5.
  - Swiping a table sideways moves the table, not the page.
  - The Reconciliation tab shows 3 mismatches, 3 missing from the bank and 4 missing from the
    ledger, and a green totals check.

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

## Lessons

Newest first. Add one whenever a PR teaches something.

- **PR #4: passing on a Mac is not passing on the server.** The first push failed CI. Python on
  Linux writes the year 0025 as 25 and on a Mac as 0025, so the live site was showing a mistyped
  year as a normal-looking date. Lesson: CI should run on the same system as the live app, and a
  test that fails there may have found a real bug, so fix the code and not the test.
- **PR #4: text from a file can turn into a formula.** The Excel library treats any text starting
  with "=" as a formula, so a description in an uploaded ledger could have run as one in the
  report. All text is now written as plain text, with a test. Lesson: treat uploaded data as
  untrusted all the way to the output.
- **PR #3: CI stopped a bad push.** The third push failed ruff because one line was one character
  too long. `main` is protected and requires the "test" check, so the PR could not be merged until
  a follow-up commit fixed it. Lesson: CI gates catch problems before they reach the live app,
  without anyone remembering to check.
- **PR #3: match by payment reference first, then by amount and date.** References only pair
  within 10 business days, because some are reused every month. Lesson: design for how real bank
  data looks. The trade-offs are in [DECISIONS.md](DECISIONS.md).
- **PR #3: fix the rule, not the test data.** The matching window was 3 calendar days, which misses
  a Thursday payment that posts on Monday. The sample dates had been moved to hide that case. They
  were restored, and the window became 3 business days.
- **PR #3: store money as exact decimals.** Amounts are `DECIMAL(18, 2)`, not floats, so cents add
  up exactly and the reconciliation closes to $0.00. See [DECISIONS.md](DECISIONS.md).

## Plan

- [x] A · Walking skeleton, first deploy
- [x] B · Full rule set + DuckDB reconciliation (ledger vs bank)
- [x] C · Excel exceptions report + app polish (dark theme, phone-friendly)
- [x] D · README for reviewers, screenshots, DECISIONS.md
