-- Q1. How active is the customer base each month?
-- An active customer made at least one transaction themselves in the month.
WITH months AS
(
    SELECT DISTINCT date_trunc('month', transaction_ts)::DATE AS month FROM transactions
),
on_book AS
(
    SELECT m.month, COUNT(*) AS customers_on_book
    FROM months AS m
    JOIN customers AS c ON c.join_date < m.month + INTERVAL 1 MONTH
    GROUP BY m.month
),
activity AS
(
    SELECT date_trunc('month', transaction_ts)::DATE AS month,
           COUNT(DISTINCT customer_id) AS active_customers,
           COUNT(*) AS transactions
    FROM customer_activity
    GROUP BY 1
)
SELECT o.month,
       o.customers_on_book,
       COALESCE(a.active_customers, 0) AS active_customers,
       COALESCE(a.active_customers, 0) / o.customers_on_book AS active_rate,
       a.transactions / a.active_customers AS transactions_per_active
FROM on_book AS o
LEFT JOIN activity AS a USING (month)
ORDER BY o.month;
