-- name: daily_volume
SELECT txn_date, COUNT(*) AS txn_count, ROUND(SUM(amount), 2) AS txn_value
FROM transactions GROUP BY txn_date ORDER BY txn_date;

-- name: channel_mix
SELECT channel, COUNT(*) AS txn_count, ROUND(SUM(amount), 2) AS txn_value
FROM transactions GROUP BY channel ORDER BY txn_value DESC;

-- name: reconciliation_breaks
SELECT 'MISSING_POSTING' AS break_type, t.txn_id, t.amount AS txn_amount, NULL AS ledger_amount
FROM transactions t LEFT JOIN ledger l ON l.txn_id = t.txn_id
WHERE l.txn_id IS NULL
UNION ALL
SELECT 'AMOUNT_MISMATCH', t.txn_id, t.amount, l.amount
FROM transactions t JOIN ledger l ON l.txn_id = t.txn_id
WHERE ABS(t.amount - l.amount) > 0.005
UNION ALL
SELECT 'ORPHAN_POSTING', l.txn_id, NULL, l.amount
FROM ledger l LEFT JOIN transactions t ON t.txn_id = l.txn_id
WHERE t.txn_id IS NULL;

-- name: high_risk_transactions
-- Rule: amount above the account's 99th-percentile proxy (5x its average) or wire over 500,000.
WITH avg_amt AS (SELECT account_id, AVG(amount) AS a FROM transactions GROUP BY account_id)
SELECT t.txn_id, t.account_id, t.channel, t.amount
FROM transactions t JOIN avg_amt v ON v.account_id = t.account_id
WHERE t.amount > 5 * v.a OR (t.channel = 'Wire' AND t.amount > 500000)
ORDER BY t.amount DESC;

-- name: exception_sla
SELECT category,
       COUNT(*) AS raised,
       SUM(resolved_on IS NOT NULL) AS resolved,
       ROUND(AVG(julianday(resolved_on) - julianday(raised_on)), 2) AS avg_days_to_resolve,
       ROUND(100.0 * SUM(resolved_on IS NOT NULL AND julianday(resolved_on) - julianday(raised_on) <= 2) / COUNT(*), 1) AS pct_within_sla
FROM exceptions GROUP BY category ORDER BY raised DESC;

-- name: segment_summary
SELECT a.segment, COUNT(DISTINCT a.account_id) AS accounts, COUNT(t.txn_id) AS txns, ROUND(SUM(t.amount), 2) AS value
FROM accounts a LEFT JOIN transactions t ON t.account_id = a.account_id
GROUP BY a.segment ORDER BY value DESC;
