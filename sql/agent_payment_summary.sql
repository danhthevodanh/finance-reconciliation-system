-- Paid amounts per agent next to the commission system's figures.
-- A quick first check before the full rule-based comparison in Python.
SELECT
    c.agent_id,
    c.gross_commission,
    COUNT(p.payment_id)               AS payments,
    COALESCE(SUM(p.amount_paid), 0)   AS paid_net,
    COALESCE(SUM(p.pit_withheld), 0)  AS paid_pit,
    COALESCE(SUM(p.debt_offset), 0)   AS paid_offset
FROM commissions AS c
LEFT JOIN agent_payments AS p
    ON p.agent_id = c.agent_id
GROUP BY c.agent_id, c.gross_commission
HAVING COUNT(p.payment_id) <> 1
ORDER BY payments DESC, c.agent_id;
