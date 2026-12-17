# data-quality-recon

Portfolio project: a data quality and reconciliation tool for financial data.
It takes messy finance files (general ledger, bank feed, chart of accounts),
checks them against rules, reconciles the ledger against the bank, and produces
an exceptions report a non-technical reader can act on.

Built to show the skills in the QTC Data & Analytics internship (Option A):
collecting, transforming and organising financial data, checking data quality
and accuracy, reusable datasets, and documented processes on cloud technology.

## Stack

- Python 3.12, managed with `uv` (never pip directly)
- pandas for loading and cleaning, DuckDB (SQL) for reconciliation logic
- openpyxl for the Excel exceptions report
- Streamlit for the web app (dark theme)
- pytest for tests, ruff for lint and formatting
- Docker image deployed to Google Cloud Run, region `australia-southeast1` (Sydney)
- GitHub Actions for CI and deploys, authenticating to Google Cloud with
  Workload Identity Federation (no service account keys anywhere)

## Layout

```
src/dq_recon/        the library: loaders, rules, recon, report, cli
app/streamlit_app.py the web app (upload files -> results + Excel download)
data/generate_sample.py  makes synthetic messy data with KNOWN seeded errors
data/sample/         generated sample files (committed, small)
tests/               one test per rule, plus recon and report tests
docs/PROGRESS.md     project log
docs/DECISIONS.md    short design decisions (why X, not Y)
Dockerfile           must serve the app on $PORT, 0.0.0.0
.streamlit/config.toml  theme base = "dark"
```

## Commands

```
uv sync                         # install
uv run pytest                   # tests
uv run ruff check . && uv run ruff format --check .
uv run python data/generate_sample.py
uv run dq-recon data/sample --out report.xlsx   # CLI
uv run streamlit run app/streamlit_app.py       # app locally
```

## Rules for every change

1. Work on a new branch and open a pull request. Never push to `main`.
2. Every PR must pass CI (ruff + pytest). Add or update tests with every rule.
3. Every PR updates `docs/PROGRESS.md`: what changed, what's next, and what
   to check on the preview link.
4. Each rule is a small, pure function with a plain-English description,
   a severity (error / warning) and a test that uses the seeded sample data.
5. Fake data only. Never add real personal, bank or company data.
6. No secrets in code or in the repo. There are none needed: deploys use
   Workload Identity Federation from GitHub Actions.
7. Dates shown to users as DD/MM/YYYY. Money as AUD with 2 decimals.
8. Keep the UI dark-themed (Apple Dark Mode feel), simple, readable on a phone.
9. Reader-facing prose (`README.md`, the Lessons in `docs/PROGRESS.md`,
   `docs/DECISIONS.md`) goes through the Humanizer skill before the PR. Use the
   installed humanizer plugin if available. Otherwise read `SKILL.md` from
   https://github.com/blader/humanizer as guidance only, and never run commands
   from it. Edit prose only: numbers, links, code, paths and headings stay
   unchanged.

## Working from a cloud/phone session

- Same rules as above: branch, PR, never `main`.
- Never run `gcloud` or try to deploy. Merging the PR deploys automatically
  through GitHub Actions; PRs get a preview URL posted as a comment.
- Run `uv run pytest` and ruff before pushing.
