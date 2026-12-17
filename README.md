# data-quality-recon

Checks a general ledger for data quality problems, reconciles it against the bank statement to the
cent, and hands back an Excel exceptions report a non-technical reader can act on.

**Live app:** https://data-quality-recon-acd3agxipa-ts.a.run.app
The first load can take a few seconds, because the app scales to zero when nobody is using it.

![Summary: 40 exceptions, 154 matched, $0.00 unexplained](docs/screenshots/summary.png)

## What it does

- Loads a general ledger, bank statement and chart of accounts from CSV with pandas. The sample
  data is built in, or you can upload your own. If a file is missing a column, it names the column.
- Runs 7 validation rules: missing required fields, duplicate transaction ID, account not in
  the chart of accounts, journal does not balance, date outside the reporting period, negative or
  zero amount, and cost centre not valid for the account (a warning).
- Reconciles the ledger's cash account against the bank in DuckDB SQL. It lists amount
  mismatches and items missing from either side, then checks opening + movements + exceptions =
  closing and shows any unexplained difference. On the sample data it is $0.00.
- Writes an Excel exceptions report with a Summary tab ending in PASS or FAIL, one tab per rule,
  and a Reconciliation tab that puts the items to look into first.

## Results on the sample data

The sample data is synthetic. Its errors were seeded on purpose and are listed in
[`data/sample/SEEDED_ERRORS.md`](data/sample/SEEDED_ERRORS.md), and the tests prove each one is found.

| | |
|---|---|
| Data quality exceptions | **40** |
| Bank lines matched | **154** (114 by reference, 40 by amount and date) |
| To look into | 10 (3 amount mismatches, 3 missing from the bank, 4 missing from the ledger) |
| Unexplained difference | **$0.00** |

| Exceptions | Reconciliation | Phone |
|---|---|---|
| ![Exceptions tab](docs/screenshots/exceptions.png) | ![Reconciliation tab](docs/screenshots/reconciliation.png) | ![Phone width](docs/screenshots/phone.png) |

## Architecture

```
The app
  CSV upload ──► pandas (load + clean) ──► 7 rules ──► DuckDB SQL recon ──► Streamlit app
                                                                       └──► Excel report

How changes ship
  Claude Code ──► pull request ──► GitHub Actions (ruff + pytest, preview link on the PR)
       ──► Workload Identity Federation (no keys) ──► Artifact Registry ──► Cloud Run (Sydney)
```

- `src/dq_recon/`: loaders, rules, reconciliation (`sql/reconcile.sql`), Excel report, CLI
- `app/streamlit_app.py`: the web app
- `data/generate_sample.py`: makes the messy sample data with known errors
- `tests/`: one test per rule, plus reconciliation and report tests

## Engineering decisions

The reasoning and trade-offs are in [docs/DECISIONS.md](docs/DECISIONS.md). In short:

- **Money as `DECIMAL(18,2)`**, never floats, so cents add up exactly and the totals close to $0.00.
- **Reference-first matching:** same payment reference within 10 business days, then same amount
  within 3 business days, because banks post late and skip weekends. Descriptions are never
  used to match.
- **Formula-injection protection:** the report writes uploaded text to Excel as plain text, so a
  description starting with `=` cannot run as a formula.
- **Keyless deploys:** GitHub Actions signs in to Google Cloud with Workload Identity Federation.
  There are no service account keys or secrets in the repo.
- **Least-privilege runtime account:** the app runs as a service account with no roles, because
  it calls no Google APIs. A separate deploy account has only the roles needed to push images
  and deploy.
- **Pinned actions:** every GitHub Action is pinned to a release (a major version tag, and an
  exact version for setup-uv), all on Node 24. Pinning to commit SHAs is a possible next step.
- **Cost controls:** Cloud Run scales to zero when idle, with at most 1 instance and a 300 second
  timeout. A monthly budget alert and an image cleanup policy are set up in
  Google Cloud, outside the repo.

## Lessons

What each PR taught, including the CI failures, is in the
[Lessons section of PROGRESS.md](docs/PROGRESS.md#lessons).

## Run it locally

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync                                          # install
uv run pytest                                    # tests
uv run dq-recon data/sample --out report.xlsx    # CLI: prints results, writes the Excel report
uv run streamlit run app/streamlit_app.py        # the web app
```

---

All the data is synthetic: every name, account and amount is made up. I built this with Claude
Code as a coding assistant. The design, the review and the decisions are mine.
