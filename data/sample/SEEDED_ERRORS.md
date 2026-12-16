# Seeded errors

Made by `data/generate_sample.py`. Do not edit by hand.

`general_ledger.csv` contains exactly these 40 errors. Row is the row number
when the file is opened in Excel (the header is row 1).

| Rule | Row | Transaction ID | What was done |
|---|---|---|---|
| Account not in chart of accounts | 87 | T00086 | Account 1200 changed to 4l00 |
| Account not in chart of accounts | 124 | T00123 | Account 4100 changed to 5101 |
| Account not in chart of accounts | 147 | T00146 | Account 5110 changed to 510 |
| Account not in chart of accounts | 278 | T00275 | Account 1200 changed to 9999 |
| Cost centre not valid for account | 202 | T00199 | Cost centre CC300 changed to CC999, which does not exist |
| Cost centre not valid for account | 259 | T00256 | Cost centre CC300 changed to CC100 on account 5130 |
| Cost centre not valid for account | 328 | T00325 | Cost centre CC100 changed to CC200 on account 4000 |
| Cost centre not valid for account | 447 | T00443 | Cost centre CC200 changed to CC100 on account 4100 |
| Cost centre not valid for account | 449 | T00445 | Cost centre CC400 changed to CC200 on account 5110 |
| Date outside reporting period | 157 | T00156 | Year typed one too low: 25/08/2025 changed to 25/08/2024 |
| Date outside reporting period | 269 | T00266 | Date 06/10/2025 changed to 15/09/2052, the future |
| Date outside reporting period | 367 | T00364 | Date 14/11/2025 changed to 30/06/2025, the day before the period |
| Date outside reporting period | 417 | T00413 | Year typed one too high: 24/11/2025 changed to 24/11/2026 |
| Duplicate transaction ID | 168 | T00162 | Exact copy of an earlier line |
| Duplicate transaction ID | 198 | T00195 | Exact copy of an earlier line |
| Duplicate transaction ID | 207 | T00047 | ID changed from T00204 to one already used |
| Duplicate transaction ID | 234 | T00020 | ID changed from T00231 to one already used |
| Duplicate transaction ID | 373 | T00367 | Exact copy of an earlier line |
| Journal does not balance | 15 | T00014 | J0005: Knock-on from the zero credit |
| Journal does not balance | 40 | T00039 | J0013: Debit on T00040 changed from 167.30 to 617.30 |
| Journal does not balance | 56 | T00055 | J0018: Debit on T00055 changed from 7231.00 to 2731.00 |
| Journal does not balance | 162 | T00161 | J0052: Knock-on from the line entered twice |
| Journal does not balance | 179 | T00177 | J0057: Knock-on from the blank debit and credit |
| Journal does not balance | 197 | T00195 | J0062: Knock-on from the line entered twice |
| Journal does not balance | 292 | T00289 | J0093: Knock-on from the zero credit |
| Journal does not balance | 369 | T00366 | J0118: Knock-on from the line entered twice |
| Journal does not balance | 393 | T00389 | J0125: Knock-on from the blank journal_id |
| Journal does not balance | 396 | T00392 | J0126: Debit on T00393 changed from 389.10 to 839.10 |
| Missing required fields | 95 | (blank) | Blank txn_id |
| Missing required fields | 121 | T00120 | Blank description |
| Missing required fields | 160 | T00159 | Blank account_code |
| Missing required fields | 180 | T00178 | Blank debit and credit |
| Missing required fields | 322 | T00319 | Blank cost_centre |
| Missing required fields | 363 | T00360 | Blank cost_centre and date |
| Missing required fields | 392 | T00388 | Blank journal_id |
| Missing required fields | 403 | T00399 | Blank date |
| Negative or zero amount | 16 | T00015 | Credit 2138.00 changed to 0.00 |
| Negative or zero amount | 35 | T00034 | Credit entered as a debit of -18212.70 |
| Negative or zero amount | 236 | T00233 | Debit entered as a credit of -376.00 |
| Negative or zero amount | 293 | T00290 | Credit 432000.00 changed to 0.00 |

A journal that does not balance is listed once, on its first line. Some are knock-on
effects of another error in this table, such as a line entered twice.

## Reconciliation

`bank_statement.csv` differs from the ledger's cash entries in exactly these
10 ways. Every other cash entry has one bank line for the same amount,
posted up to 2 days later, or on the Monday if that falls on a weekend. The running
balance is correct throughout, so the totals reconcile once these are allowed for.

| Result | Ledger row | Transaction ID | Bank row | Bank ID | What was done |
|---|---|---|---|---|---|
| Missing from bank | 23 | T00022 | - | - | Bank line for -1701.70 removed |
| Missing from bank | 58 | T00057 | - | - | Bank line for -7954.10 removed |
| Missing from bank | 71 | T00070 | - | - | Bank line for -8291.80 removed |
| Missing from ledger | - | - | 23 | B00022 | Bank line added: MONTHLY ACCOUNT FEE, -25.00 |
| Missing from ledger | - | - | 80 | B00079 | Bank line added: INTEREST RECEIVED, 812.35 |
| Missing from ledger | - | - | 106 | B00105 | Bank line added: MERCHANT FEES, -142.80 |
| Missing from ledger | - | - | 139 | B00138 | Bank line added: DIRECT DEBIT FICTIONAL INSURANCE, -1265.00 |
| Amount mismatch | 100 | T00099 | 30 | B00029 | Bank amount changed from -3793.90 to -7393.90 |
| Amount mismatch | 103 | T00102 | 31 | B00030 | Bank amount changed from -7470.10 to -4770.10 |
| Amount mismatch | 192 | T00190 | 58 | B00057 | Bank amount changed from -43072.20 to -34072.20 |

## Different wording, still a match

These 8 bank lines are not errors. The bank words the payment differently,
but it should still match, by reference or by amount and date.
40 bank lines for ledger payments have no reference, as often happens.

| Ledger row | Transaction ID | Bank row | Bank ID | What was done |
|---|---|---|---|---|
| 10 | T00009 | 5 | B00004 | PAYMENT TO MOCK TRAVEL AGENCY reworded to DIRECT DEBIT MOCK TRAVEL PL AU (no reference, same amount) |
| 122 | T00121 | 36 | B00035 | PAYMENT TO TEST TRAINING GROUP reworded to DIRECT DEBIT TEST TRAININ PL AU (has the reference) |
| 134 | T00133 | 41 | B00040 | PAYMENT TO DEMO ENERGY reworded to DIRECT DEBIT DEMO ENERGY PL AU (has the reference) |
| 158 | T00157 | 51 | B00050 | PAYMENT TO PLACEHOLDER MAINTENANCE reworded to DIRECT DEBIT PLACEHOLDER PL AU (has the reference) |
| 332 | T00329 | 105 | B00104 | FORTNIGHTLY PAYROLL reworded to BULK PAYMENT SALARIES NETBANK (no reference, same amount) |
| 365 | T00362 | 117 | B00116 | PAYMENT TO PLACEHOLDER MAINTENANCE reworded to DIRECT DEBIT PLACEHOLDER PL AU (no reference, same amount) |
| 381 | T00377 | 121 | B00120 | PAYMENT TO SAMPLE CLOUD SERVICES reworded to DIRECT DEBIT SAMPLE CLOUD PL AU (has the reference) |
| 436 | T00432 | 141 | B00140 | PAYMENT TO EXAMPLE STATIONERY CO reworded to DIRECT DEBIT EXAMPLE STAT PL AU (no reference, same amount) |
