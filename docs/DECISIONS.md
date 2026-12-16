# Design decisions

Short notes on why something was done one way and not another.

## Why DuckDB for the reconciliation

- **SQL suits the job.** A reconciliation is a join between two tables plus some totals. The
  whole method is in one commented file, `src/dq_recon/sql/reconcile.sql`, so someone who
  knows SQL but not Python can check it.
- **Nothing to run or pay for.** DuckDB runs inside the app. Postgres or BigQuery would need a
  server or cloud service, credentials and a network call, for files of a few thousand rows.
- **Exact money.** Amounts are `DECIMAL(18, 2)`, so cents add up exactly. pandas uses floating
  point by default, which can leave tiny false differences.
- **Not pandas for this part.** pandas still loads the files. Matching each line only once, with
  a date window, is harder to read as a chain of merges.

## Why a 3-day matching window

- **Banks post late.** A payment entered on Friday often reaches the statement on Monday, which
  is 3 calendar days. Exact dates would report those as missing.
- **Wider is riskier.** The longer the window, the more likely two unrelated payments of the same
  amount are matched, which hides a real problem. A false "missing" gets looked at; a false
  match does not.
- **Both directions.** Direct debits and fees can reach the bank before someone enters them.
- **Calendar days, not business days.** Business days would need a list of Queensland public
  holidays. The cost: a payment entered on Thursday and posted on Monday, or held over Easter,
  shows as missing on both sides and needs a person to clear it.

The window is `WINDOW_DAYS` in `src/dq_recon/recon.py`.

## How lines are matched

- **Each line is used once.** If the same amount appears several times, lines are paired in date
  order, so two ledger entries can never both claim one bank line.
- **Mismatches need the same description.** After exact matches, a leftover ledger entry and bank
  line are called an amount mismatch only if the description (ignoring case), direction and
  window all agree. Real bank descriptions often differ from the ledger's. Those items are still
  reported, but as missing from each side.

## What the totals check proves

The ledger file has no opening balance, so both sides start from the bank's opening balance.
Ledger movements plus the listed exceptions should then give the bank's closing balance. If they
do not, the bank file's own lines do not add up, for example because a line was lost in the
export. An unreadable amount in the bank file is rejected for the same reason.

## Why one exception per unbalanced journal

The fault belongs to the whole journal, and the data cannot say which line is wrong. It is
reported once, on the journal's first line. A line entered twice therefore appears under two
rules: as a duplicate, and because its journal no longer balances.

## Why the reporting period is worked out from the ledger

The default is the financial year most ledger dates fall in, so the app works without setup and
a few wrong dates cannot shift it. It is always shown and can be changed. "In the future" uses
today's date in Queensland, because the cloud server runs on UTC.
