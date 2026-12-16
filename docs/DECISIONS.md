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

## Why a window of 3 business days

This applies only when a line has no reference match. Reference matches get 10 (see below).

- **Banks post late.** A payment entered on Thursday often reaches the statement on Monday.
  Exact dates would report it as missing.
- **Business days, not calendar days.** Banks do not post on weekends, so Thursday to Monday is
  really 2 days. A window of 3 calendar days would miss it. A longer calendar window would be
  too loose midweek.
- **Wider is riskier.** The longer the window, the more likely two unrelated payments of the same
  amount are matched, which hides a real problem. A false "missing" gets looked at; a false
  match does not.
- **Both directions.** Direct debits and fees can reach the bank before someone enters them.
- **Weekend entries** count as the Friday before.
- **Public holidays are not handled.** They count as business days, so a payment held over a
  long break may show as missing on both sides. Fixing that needs a list of holidays to maintain.

The windows are `WINDOW_DAYS` and `REFERENCE_WINDOW_DAYS` in `src/dq_recon/recon.py`.

## How lines are matched, and why reference comes first

1. **Same reference** (ignoring upper and lower case): matched if the amounts agree, or an amount
   mismatch if they do not. The dates must be within 10 business days.
2. **No reference match:** same amount, within 3 business days.

- **A reference identifies the payment.** An amount and date only suggest it. Two payments of the
  same amount in one week are common, and the reference tells them apart.
- **Why 10 business days for references.** Some references are reused every month, such as a
  customer number. Without a limit, one missing payment would pair every later month with the
  wrong one. Ten business days is two weeks, so it allows for slow payments but stays well short
  of a month. A reference reused weekly or fortnightly could still pair the wrong payments. A
  payment that takes longer than 10 business days shows as missing on both sides.
- **Descriptions are never used.** Banks word and shorten them in their own way, so they are shown
  only to help the reader.
- **Two different references can still match in step 2.** Banks often put their own reference on a
  line, so a difference is not proof that the payments differ.
- **A wrong amount with no shared reference is not called a mismatch.** Nothing reliable links the
  two lines, so they are listed as missing from each side.
- **Each line is used once.** If a reference is reused, lines with equal amounts are paired first
  and the rest in date order. One payment split into several bank lines
  shows as a mismatch plus missing items.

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

## Why the Excel report holds values, not formulas

- **It shows everywhere.** Phone and email previews often do not calculate formulas, so totals
  would look blank or zero.
- **It is a record of one run.** The figures are the ones the tests check, and they cannot change
  when someone sorts or deletes a row. The cost: correcting an amount in the workbook does not
  update the totals. Fix the source file and run it again.
- **Two tab names are shortened**, because Excel allows 31 characters. The Summary tab has the
  full rule names.
