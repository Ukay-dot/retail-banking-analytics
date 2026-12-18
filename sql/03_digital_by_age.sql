-- Q3. Who is moving to digital? Digital share of transfers and bill payments by age band,
-- January vs December.
WITH choice AS
(
    SELECT c.age_band,
           month(a.transaction_ts) AS month_number,
           CASE WHEN a.channel IN ('MOBILE', 'INTERNET') THEN 1 ELSE 0 END AS is_digital
    FROM customer_activity AS a
    JOIN customers AS c USING (customer_id)
    WHERE a.transaction_type IN ('TRANSFER_OUT', 'TRANSFER_IN', 'BILL_PAYMENT')
)
SELECT age_band,
       AVG(is_digital) FILTER (WHERE month_number = 1)  AS digital_share_jan,
       AVG(is_digital) FILTER (WHERE month_number = 12) AS digital_share_dec,
       AVG(is_digital) FILTER (WHERE month_number = 12)
         - AVG(is_digital) FILTER (WHERE month_number = 1) AS change
FROM choice
GROUP BY age_band
ORDER BY age_band;
