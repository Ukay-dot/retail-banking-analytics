-- Q5 inputs. Features for a lapse early-warning rule, scored at $score_date, plus the outcome
-- over the following three months (used only to evaluate the rule, never to build it).
--   baseline window: the three months before the recent window
--   recent window:   the three months up to $score_date
--   outcome window:  the three months after $score_date
-- Population: customers established before the baseline window who averaged at least two
-- transactions a month in it, and who are still active in the recent window
-- (customers who are already silent are a dormancy-process case, not an early warning).
WITH bounds AS
(
    SELECT $score_date::DATE + INTERVAL 1 DAY - INTERVAL 6 MONTH AS baseline_start,
           $score_date::DATE + INTERVAL 1 DAY - INTERVAL 3 MONTH AS recent_start,
           $score_date::DATE + INTERVAL 1 DAY                    AS outcome_start,
           $score_date::DATE + INTERVAL 1 DAY + INTERVAL 3 MONTH AS outcome_end
),
per_customer AS
(
    SELECT t.customer_id,
           COUNT(*) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE')
                              AND t.transaction_ts >= b.baseline_start AND t.transaction_ts < b.recent_start) AS baseline_txns,
           COUNT(*) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE')
                              AND t.transaction_ts >= b.recent_start AND t.transaction_ts < b.outcome_start) AS recent_txns,
           COUNT(*) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE')
                              AND t.transaction_ts >= b.outcome_start AND t.transaction_ts < b.outcome_end) AS outcome_txns,
           COUNT(*) FILTER (WHERE t.transaction_type = 'SALARY'
                              AND t.transaction_ts >= b.baseline_start AND t.transaction_ts < b.recent_start) AS baseline_salaries,
           COUNT(*) FILTER (WHERE t.transaction_type = 'SALARY'
                              AND t.transaction_ts >= b.outcome_start - INTERVAL 2 MONTH
                              AND t.transaction_ts < b.outcome_start) AS last_two_months_salaries,
           date_diff('day', MAX(t.transaction_ts) FILTER (WHERE t.transaction_type NOT IN ('SALARY', 'FEE')
                                                            AND t.transaction_ts < b.outcome_start)::DATE,
                     $score_date::DATE) AS days_since_last
    FROM transactions AS t
    CROSS JOIN bounds AS b
    GROUP BY t.customer_id
)
SELECT p.*,
       p.baseline_txns / 3.0 AS baseline_monthly,
       p.recent_txns / 3.0 AS recent_monthly
FROM per_customer AS p
JOIN customers AS c USING (customer_id)
CROSS JOIN bounds AS b
WHERE c.join_date < b.baseline_start
  AND p.baseline_txns >= 6
  AND p.recent_txns > 0
ORDER BY p.customer_id;
