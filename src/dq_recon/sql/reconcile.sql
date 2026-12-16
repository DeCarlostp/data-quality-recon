-- Reconcile the ledger's cash entries to the bank statement.
--
-- Input   ledger_input, bank_input   text tables registered by recon.py
--         window_days                how many business days apart two dates can be and still
--                                    match
-- Output  recon_items                one row per match, mismatch or unmatched item
--         recon_totals               one row: ledger closing balance to bank closing balance
--
-- Amounts are signed the same way on both sides: money in is positive, money out is negative.

-- 1. Give both sides proper types.

-- Numbers the business days (Monday to Friday) in order, so subtracting two of them gives the
-- business days between two dates: Thursday to Monday is 2. Saturday and Sunday count as the
-- Friday before. 1 January of year 1 was a Monday. Public holidays are not known here.
CREATE TEMP MACRO business_day_number(day) AS (
    date_diff('day', DATE '0001-01-01', day) // 7 * 5
    + least(date_diff('day', DATE '0001-01-01', day) % 7, 4)
);

CREATE TEMP TABLE ledger_cash AS
SELECT
    CAST(ledger_row AS INTEGER)      AS ledger_row,
    txn_id,
    CAST(ledger_date AS DATE)        AS ledger_date,
    ledger_description,
    CAST(amount AS DECIMAL(18, 2))   AS ledger_amount,
    ledger_reference,
    upper(ledger_reference)          AS reference_key,
    business_day_number(CAST(ledger_date AS DATE)) AS business_day
FROM ledger_input;

CREATE TEMP TABLE bank AS
SELECT
    CAST(line_number AS INTEGER)     AS line_number,   -- 1 is the oldest line
    CAST(bank_row AS INTEGER)        AS bank_row,
    bank_txn_id,
    CAST(bank_date AS DATE)          AS bank_date,
    bank_description,
    CAST(amount AS DECIMAL(18, 2))   AS bank_amount,
    CAST(balance AS DECIMAL(18, 2))  AS balance,
    bank_reference,
    upper(bank_reference)            AS reference_key,
    business_day_number(CAST(bank_date AS DATE)) AS business_day
FROM bank_input;

-- 2. Match by reference first. The dates and descriptions do not have to agree.
--
-- A reference is normally used once. If it is used more than once, pair the lines that have
-- the same amount first, then pair what is left in date order. Those are amount mismatches.

CREATE TEMP TABLE reference_matches AS
WITH ledger_numbered AS (
    SELECT
        ledger_row, reference_key, ledger_amount AS amount,
        row_number() OVER (
            PARTITION BY reference_key, ledger_amount ORDER BY ledger_date, ledger_row
        ) AS place
    FROM ledger_cash
    WHERE reference_key <> '' AND ledger_amount IS NOT NULL
),
bank_numbered AS (
    SELECT
        bank_row, reference_key, bank_amount AS amount,
        row_number() OVER (
            PARTITION BY reference_key, bank_amount ORDER BY bank_date, line_number
        ) AS place
    FROM bank
    WHERE reference_key <> ''
)
SELECT l.ledger_row, b.bank_row
FROM ledger_numbered AS l
JOIN bank_numbered AS b USING (reference_key, amount, place);

CREATE TEMP TABLE mismatches AS
WITH ledger_left AS (
    SELECT
        ledger_row, reference_key,
        row_number() OVER (PARTITION BY reference_key ORDER BY ledger_date, ledger_row) AS place
    FROM ledger_cash
    WHERE reference_key <> '' AND ledger_amount IS NOT NULL
      AND ledger_row NOT IN (SELECT ledger_row FROM reference_matches)
),
bank_left AS (
    SELECT
        bank_row, reference_key,
        row_number() OVER (PARTITION BY reference_key ORDER BY bank_date, line_number) AS place
    FROM bank
    WHERE reference_key <> ''
      AND bank_row NOT IN (SELECT bank_row FROM reference_matches)
)
SELECT l.ledger_row, b.bank_row
FROM ledger_left AS l
JOIN bank_left AS b USING (reference_key, place);

-- 3. Fall back to amount and date for lines with no reference match: same amount, dates
--    within the window, each line used once.
--
-- For each amount, line up the ledger entries and the bank lines in date order, then walk
-- down both queues together. If the two at the front are close enough they match. If not,
-- the older one has no partner, so skip it. This matches as many pairs as possible even
-- when the same amount appears several times.

CREATE TEMP TABLE date_matches AS
WITH RECURSIVE
ledger_queue AS (
    SELECT
        ledger_row, business_day, ledger_amount AS amount,
        row_number() OVER (PARTITION BY ledger_amount ORDER BY ledger_date, ledger_row) AS place
    FROM ledger_cash
    WHERE ledger_date IS NOT NULL AND ledger_amount IS NOT NULL
      AND ledger_row NOT IN (SELECT ledger_row FROM reference_matches)
      AND ledger_row NOT IN (SELECT ledger_row FROM mismatches)
),
bank_queue AS (
    SELECT
        bank_row, business_day, bank_amount AS amount,
        row_number() OVER (PARTITION BY bank_amount ORDER BY bank_date, line_number) AS place
    FROM bank
    WHERE bank_row NOT IN (SELECT bank_row FROM reference_matches)
      AND bank_row NOT IN (SELECT bank_row FROM mismatches)
),
walk AS (
    SELECT l.ledger_row, b.bank_row, l.amount, l.place AS ledger_place, b.place AS bank_place,
           b.business_day - l.business_day AS days_later
    FROM ledger_queue AS l
    JOIN bank_queue AS b ON b.amount = l.amount
    WHERE l.place = 1 AND b.place = 1

    UNION ALL

    SELECT l.ledger_row, b.bank_row, l.amount, l.place, b.place,
           b.business_day - l.business_day
    FROM walk
    JOIN ledger_queue AS l
        ON l.amount = walk.amount
        AND l.place = walk.ledger_place
            + CASE WHEN walk.days_later < -getvariable('window_days') THEN 0 ELSE 1 END
    JOIN bank_queue AS b
        ON b.amount = walk.amount
        AND b.place = walk.bank_place
            + CASE WHEN walk.days_later > getvariable('window_days') THEN 0 ELSE 1 END
)
SELECT ledger_row, bank_row
FROM walk
WHERE abs(days_later) <= getvariable('window_days');

-- 4. Put every line from both sides into one list. The full join keeps unmatched lines.

CREATE TEMP TABLE recon_items AS
WITH pairs AS (
    SELECT ledger_row, bank_row, 'Matched' AS status, 'Reference' AS matched_by
    FROM reference_matches
    UNION ALL
    SELECT ledger_row, bank_row, 'Amount mismatch', 'Reference' FROM mismatches
    UNION ALL
    SELECT ledger_row, bank_row, 'Matched', 'Amount and date' FROM date_matches
),
ledger_side AS (
    SELECT l.*, pairs.bank_row AS paired_bank_row, pairs.status, pairs.matched_by
    FROM ledger_cash AS l
    LEFT JOIN pairs USING (ledger_row)
)
SELECT
    CASE
        WHEN l.ledger_row IS NULL THEN 'Missing from ledger'
        WHEN b.bank_row IS NULL THEN 'Missing from bank'
        ELSE l.status
    END AS status,
    l.matched_by,
    l.ledger_row, l.txn_id, l.ledger_date, l.ledger_reference, l.ledger_description,
    l.ledger_amount,
    b.bank_row, b.bank_txn_id, b.bank_date, b.bank_reference, b.bank_description, b.bank_amount,
    b.bank_amount - l.ledger_amount AS difference
FROM ledger_side AS l
FULL JOIN bank AS b ON b.bank_row = l.paired_bank_row;

-- 5. Totals. Start from the bank's opening balance, add the ledger's cash movements, then
--    adjust for each kind of exception. The result should be the bank's closing balance.

CREATE TEMP TABLE recon_totals AS
WITH balances AS (
    SELECT
        arg_min(balance - bank_amount, line_number) AS opening,
        arg_max(balance, line_number)               AS bank_closing,
        sum(bank_amount)                            AS bank_movements
    FROM bank
),
movements AS (
    SELECT
        coalesce(sum(ledger_amount), 0) AS ledger_movements,
        coalesce(sum(ledger_amount) FILTER (status = 'Missing from bank'), 0)
            AS missing_from_bank,
        coalesce(sum(bank_amount) FILTER (status = 'Missing from ledger'), 0)
            AS missing_from_ledger,
        coalesce(sum(difference) FILTER (status = 'Amount mismatch'), 0)
            AS mismatch_difference
    FROM recon_items
)
SELECT
    opening,
    ledger_movements,
    opening + ledger_movements AS ledger_closing,
    missing_from_bank,
    missing_from_ledger,
    mismatch_difference,
    opening + ledger_movements
        - missing_from_bank + missing_from_ledger + mismatch_difference AS adjusted_closing,
    bank_movements,
    bank_closing
FROM balances, movements;
