"""Checks on the full generated dataset.

* The SQL agrees with an independent pandas calculation.
* The analysis finds the behaviours planted in the data. The answer key (each customer's
  hidden behaviour) is read here only; the analysis code never sees it.
* docs/report.md, which the README quotes, matches what the code produces today.
"""

import re

import pandas as pd
import pytest

from retailbank import early_warning, report, rfm
from retailbank.db import REPO_ROOT, run_query
from tests.conftest import read_parquet


@pytest.fixture(scope="module")
def raw(full_data):
    customers = pd.read_csv(full_data / "customers.csv", parse_dates=["join_date"])
    txns = read_parquet(full_data / "transactions.parquet")
    own = txns[~txns["transaction_type"].isin(["SALARY", "FEE"])]
    return customers, txns, own


def test_monthly_activity_matches_pandas(full_con, raw):
    customers, _, own = raw
    sql = run_query(full_con, "01_monthly_activity.sql")
    month = own["transaction_ts"].dt.to_period("M")
    active = own.groupby(month)["customer_id"].nunique()
    for row in sql.itertuples():
        period = pd.Period(row.month, "M")
        on_book = (customers["join_date"] <= period.end_time).sum()
        assert row.customers_on_book == on_book
        assert row.active_customers == active[period]


def test_customer_features_match_pandas(full_con, raw):
    _, _, own = raw
    sql = run_query(full_con, "04_customer_features.sql", as_of="2025-12-31").set_index("customer_id")
    spend = own[own["direction"] == "DR"].groupby("customer_id")["amount"].sum()
    frequency = own.groupby("customer_id").size()
    sample = sql.index[::97]
    assert (sql.loc[sample, "frequency"] == frequency.reindex(sample, fill_value=0)).all()
    assert sql.loc[sample, "monetary"].to_numpy() == pytest.approx(spend.reindex(sample, fill_value=0).to_numpy())


def test_channel_migration_is_detected(full_con):
    shares = run_query(full_con, "02_channel_shift.sql").pivot(index="month", columns="channel", values="share")
    assert shares["BRANCH"].iloc[-1] < shares["BRANCH"].iloc[0] - 0.08
    assert shares["MOBILE"].iloc[-1] > shares["MOBILE"].iloc[0] + 0.05
    by_age = run_query(full_con, "03_digital_by_age.sql").set_index("age_band")
    assert (by_age["change"] > 0).all()
    assert by_age["digital_share_jan"].is_monotonic_decreasing  # younger bands start more digital


def test_rules_catch_drift_that_started_two_months_before_scoring(full_con, answer_key):
    features = run_query(full_con, "05_early_warning_features.sql", score_date="2025-09-30")
    features = features.merge(answer_key, on="customer_id")
    flagged = early_warning.rule_combined(features)
    # Drift that began in June or July has had time to show: almost all of it is flagged.
    assert flagged[features["drift_month"].isin([6, 7])].mean() > 0.95
    # Drift that began in the scoring month itself is mostly missed: one month of decline
    # is not enough to halve the three-month average. The README states this limitation.
    assert flagged[features["drift_month"] == 9].mean() < 0.2
    # Customers who are not drifting are rarely flagged.
    assert flagged[features["drift_month"] == 0].mean() < 0.02


def test_lapse_outcome_is_mostly_drifting_customers(full_con, answer_key):
    features = run_query(full_con, "05_early_warning_features.sql", score_date="2025-09-30")
    features = features.merge(answer_key, on="customer_id")
    lapsed = early_warning.lapsed(features)
    assert (features.loc[lapsed, "drift_month"] > 0).mean() > 0.85


def test_rfm_at_risk_and_hibernating_are_mostly_drifting_or_irregular(full_con, answer_key):
    scored = rfm.score(run_query(full_con, "04_customer_features.sql", as_of="2025-12-31"))
    scored = scored.merge(answer_key, on="customer_id")
    slipping = scored[scored["segment_rfm"].isin(["At risk", "Hibernating"])]
    explained = (slipping["drift_month"] > 0) | (slipping["behaviour"] == "irregular")
    assert explained.mean() > 0.9
    champions = scored[scored["segment_rfm"] == "Champions"]
    assert (champions["drift_month"] > 0).mean() < 0.05


def test_report_is_up_to_date(full_data):
    committed = (REPO_ROOT / "docs" / "report.md").read_text()
    assert report.build(write_charts=False) == committed, "run `python -m retailbank.report` and commit the result"


def test_analysis_code_never_reads_the_answer_key():
    analysis_files = [*(REPO_ROOT / "retailbank").glob("*.py"), *(REPO_ROOT / "sql").glob("*.sql")]
    assert analysis_files
    for path in analysis_files:
        text = path.read_text()
        assert not re.search(r"answer_key|hidden_|drift_month", text), f"{path.name} refers to the answer key"
