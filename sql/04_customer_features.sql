-- Customer-level features as at $as_of, for RFM segmentation.
--   recency_days  days since the last transaction the customer made
--   frequency     customer-initiated transactions in the 12 months to $as_of
--   monetary      value of the customer's own debits (spend, transfers, bills, cash) in that period
--   salaried      received a salary credit in at least 3 of the last 6 months
WITH window_txns AS
(
    SELECT *
    FROM transactions
    WHERE transaction_ts < $as_of::DATE + INTERVAL 1 DAY
      AND transaction_ts >= $as_of::DATE - INTERVAL 12 MONTH
)
SELECT c.customer_id,
       c.segment,
       c.age_band,
       date_diff('day', c.join_date, $as_of::DATE) AS tenure_days,
       date_diff('day', MAX(t.transaction_ts) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE'))::DATE,
                 $as_of::DATE) AS recency_days,
       COUNT(*) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE')) AS frequency,
       COALESCE(SUM(t.amount) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE') AND t.direction = 'DR'), 0)
           AS monetary,
       COUNT(DISTINCT date_trunc('month', t.transaction_ts)) FILTER (
           WHERE t.transaction_type = 'SALARY' AND t.transaction_ts >= $as_of::DATE - INTERVAL 6 MONTH) >= 3
           AS salaried
FROM customers AS c
LEFT JOIN window_txns AS t USING (customer_id)
WHERE c.join_date <= $as_of::DATE
GROUP BY c.customer_id, c.segment, c.age_band, c.join_date
ORDER BY c.customer_id;
