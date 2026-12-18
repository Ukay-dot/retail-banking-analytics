-- Base views over the raw files. retailbank.db.connect() replaces $customers_file and
-- $transactions_file with the paths of the generated files.
-- customer_activity keeps only transactions the customer chose to make: salary credits
-- and account fees are excluded, because they happen whether or not the customer is engaged.
CREATE OR REPLACE VIEW customers AS
SELECT * FROM read_csv($customers_file, header = true, dateformat = '%Y-%m-%d');

CREATE OR REPLACE VIEW transactions AS
SELECT * FROM read_parquet($transactions_file);

CREATE OR REPLACE VIEW customer_activity AS
SELECT *
FROM transactions
WHERE transaction_type NOT IN ('SALARY', 'FEE');
