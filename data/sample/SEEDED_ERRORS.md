# Seeded errors

Made by `data/generate_sample.py`. Do not edit by hand.

`general_ledger.csv` contains exactly these 17 errors. Row is the row number
when the file is opened in Excel (the header is row 1).

| Rule | Row | Transaction ID | What was done |
|---|---|---|---|
| Account not in chart of accounts | 87 | T00086 | Account 1200 changed to 4l00 |
| Account not in chart of accounts | 124 | T00123 | Account 4100 changed to 5101 |
| Account not in chart of accounts | 147 | T00146 | Account 5110 changed to 510 |
| Account not in chart of accounts | 278 | T00275 | Account 1200 changed to 9999 |
| Duplicate transaction ID | 168 | T00162 | Exact copy of an earlier line |
| Duplicate transaction ID | 198 | T00195 | Exact copy of an earlier line |
| Duplicate transaction ID | 207 | T00047 | ID changed from T00204 to one already used |
| Duplicate transaction ID | 234 | T00020 | ID changed from T00231 to one already used |
| Duplicate transaction ID | 373 | T00367 | Exact copy of an earlier line |
| Missing required fields | 95 | (blank) | Blank txn_id |
| Missing required fields | 121 | T00120 | Blank description |
| Missing required fields | 160 | T00159 | Blank account_code |
| Missing required fields | 180 | T00178 | Blank debit and credit |
| Missing required fields | 322 | T00319 | Blank cost_centre |
| Missing required fields | 363 | T00360 | Blank cost_centre and date |
| Missing required fields | 392 | T00388 | Blank journal_id |
| Missing required fields | 403 | T00399 | Blank date |

Side effect: journals with a duplicated line or a blank amount no longer balance.

`bank_statement.csv` has no seeded errors yet. It matches the ledger's cash lines, with
some posted a few days later, as happens with a real bank.
