-- Q2. How is channel usage shifting? Share of transfers and bill payments made in branch,
-- on mobile and on internet banking, by month. These are the transactions a customer can
-- choose to make in any of the three.
WITH monthly AS
(
    SELECT date_trunc('month', transaction_ts)::DATE AS month,
           channel,
           COUNT(*) AS transactions
    FROM customer_activity
    WHERE transaction_type IN ('TRANSFER_OUT', 'TRANSFER_IN', 'BILL_PAYMENT')
    GROUP BY 1, 2
)
SELECT month,
       channel,
       transactions,
       transactions / SUM(transactions) OVER (PARTITION BY month) AS share
FROM monthly
ORDER BY month, channel;
