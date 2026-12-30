-- Bank settlement reconciliation in plain SQL (runs on SQLite, ports to
-- PostgreSQL or Microsoft Access with small changes).
-- Gives the same reason codes as src/reconcile.py.
SELECT
    p.transaction_id,
    p.expected_settlement,
    s.bank_amount,
    ROUND(COALESCE(s.bank_amount, 0) - p.expected_settlement, 2) AS difference,
    CASE
        WHEN s.bank_amount IS NULL OR s.bank_amount = 0 THEN 'MISSING_SETTLEMENT'
        WHEN ABS(s.bank_amount - p.expected_settlement) <= 0.01 THEN 'MATCHED'
        WHEN s.bank_amount < p.expected_settlement THEN 'UNDER_SETTLED'
        ELSE 'OVER_SETTLED'
    END AS reconciliation_status
FROM payments AS p
LEFT JOIN bank_settlements AS s
    ON s.transaction_id = p.transaction_id
ORDER BY p.transaction_id;
