"""Each query in sql/ run on a tiny dataset whose answers are worked out by hand in the comments."""

import pandas as pd
import pytest

from retailbank.db import run_query

# A: 18-24, B: 65+, N: joins mid-February, Z: joins after the year ends.
CUSTOMERS = [
    ("A", 2003, "18-24", "MASS", "BR001", "2024-01-01"),
    ("B", 1950, "65+", "AFFLUENT", "BR002", "2024-01-01"),
    ("N", 1995, "25-34", "MASS", "BR001", "2025-02-15"),
    ("Z", 1990, "25-34", "MASS", "BR001", "2026-01-05"),
]
TRANSACTIONS = [
    # customer, timestamp, type, direction, channel, amount
    ("A", "2025-01-05 10:00", "TRANSFER_OUT", "DR", "MOBILE", 100),
    ("A", "2025-01-20 12:00", "CARD_PAYMENT", "DR", "POS", 50),
    ("A", "2025-01-25 06:00", "SALARY", "CR", "SYSTEM", 1000),
    ("A", "2025-02-03 09:00", "BILL_PAYMENT", "DR", "INTERNET", 30),
    ("A", "2025-07-25 06:00", "SALARY", "CR", "SYSTEM", 1000),
    ("A", "2025-08-25 06:00", "SALARY", "CR", "SYSTEM", 1000),
    ("A", "2025-09-25 06:00", "SALARY", "CR", "SYSTEM", 1000),
    ("A", "2025-12-10 15:00", "TRANSFER_OUT", "DR", "BRANCH", 40),
    ("B", "2025-01-07 11:00", "TRANSFER_OUT", "DR", "BRANCH", 200),
    ("B", "2025-01-31 23:00", "FEE", "DR", "SYSTEM", 5),
    ("B", "2025-02-28 23:00", "FEE", "DR", "SYSTEM", 5),
    ("B", "2025-12-11 08:00", "BILL_PAYMENT", "DR", "MOBILE", 25),
    ("N", "2025-02-20 14:00", "TRANSFER_IN", "CR", "MOBILE", 500),
]


@pytest.fixture
def con(make_db):
    return make_db(CUSTOMERS, TRANSACTIONS)


def test_customer_activity_excludes_salary_and_fees(con):
    types = {row[0] for row in con.execute("SELECT DISTINCT transaction_type FROM customer_activity").fetchall()}
    assert types.isdisjoint({"SALARY", "FEE"})
    assert con.execute("SELECT COUNT(*) FROM customer_activity").fetchone()[0] == 7


def test_monthly_activity(con):
    result = run_query(con, "01_monthly_activity.sql").set_index("month")
    result.index = result.index.strftime("%Y-%m")
    # January: A and B on book (N joins in February); both active; 3 own transactions.
    assert result.loc["2025-01", ["customers_on_book", "active_customers"]].tolist() == [2, 2]
    assert result.loc["2025-01", "transactions_per_active"] == pytest.approx(1.5)
    # February: N joins (3 on book); B only paid a fee, so A and N are active.
    assert result.loc["2025-02", ["customers_on_book", "active_customers"]].tolist() == [3, 2]
    assert result.loc["2025-02", "active_rate"] == pytest.approx(2 / 3)
    # July: only A's salary arrived. The month is kept, with nobody active.
    assert result.loc["2025-07", "active_customers"] == 0
    assert result.loc["2025-07", "active_rate"] == 0
    assert pd.isna(result.loc["2025-07", "transactions_per_active"])
    # Z joins in 2026 and is never on book.
    assert result["customers_on_book"].max() == 3


def test_channel_shift_shares(con):
    result = run_query(con, "02_channel_shift.sql")
    result["month"] = result["month"].dt.strftime("%Y-%m")
    shares = result.set_index(["month", "channel"])["share"]
    # January: A transfers on mobile, B in branch. Card payments are not a channel choice.
    assert shares.loc[("2025-01", "MOBILE")] == pytest.approx(0.5)
    assert shares.loc[("2025-01", "BRANCH")] == pytest.approx(0.5)
    assert ("2025-01", "POS") not in shares.index
    # February: A pays a bill online, N receives a transfer on mobile.
    assert shares.loc[("2025-02", "INTERNET")] == pytest.approx(0.5)
    assert result.groupby("month")["share"].sum().tolist() == pytest.approx([1.0] * 3)


def test_digital_by_age(con):
    result = run_query(con, "03_digital_by_age.sql").set_index("age_band")
    # 18-24 (A): mobile in January, branch in December.
    assert result.loc["18-24"].tolist() == pytest.approx([1.0, 0.0, -1.0])
    # 65+ (B): branch in January, mobile in December.
    assert result.loc["65+"].tolist() == pytest.approx([0.0, 1.0, 1.0])
    # 25-34 (N) made no channel-choice transaction in January or December.
    assert result.loc["25-34"].isna().all()


def test_customer_features(con):
    result = run_query(con, "04_customer_features.sql", as_of="2025-12-31").set_index("customer_id")
    assert "Z" not in result.index  # joined after the as-of date
    a, b, n = result.loc["A"], result.loc["B"], result.loc["N"]
    assert a["recency_days"] == 21          # 10 Dec -> 31 Dec
    assert a["frequency"] == 4              # salaries are not counted
    assert a["monetary"] == pytest.approx(220)
    assert bool(a["salaried"]) is True      # salary in Jul, Aug and Sep: 3 of the last 6 months
    assert a["tenure_days"] == 730
    assert b["frequency"] == 2 and b["monetary"] == pytest.approx(225)  # fees excluded
    assert bool(b["salaried"]) is False
    assert n["monetary"] == 0               # a transfer in is not spend
    assert n["recency_days"] == 314


def test_customer_features_ignore_transactions_after_as_of(con):
    result = run_query(con, "04_customer_features.sql", as_of="2025-06-30").set_index("customer_id")
    assert result.loc["A", "frequency"] == 3
    assert bool(result.loc["A", "salaried"]) is False  # only the January salary falls in the 6 months to 30 Jun
    assert result.loc["B", "recency_days"] == 174       # 7 Jan -> 30 Jun


# Scored at 30 Sep 2025: baseline Apr-Jun, recent Jul-Sep, outcome Oct-Dec.
WARNING_CUSTOMERS = [
    ("E", 1980, "45-54", "MASS", "BR001", "2024-01-01"),  # drifting
    ("F", 1980, "45-54", "MASS", "BR001", "2024-01-01"),  # too little baseline activity
    ("G", 1980, "45-54", "MASS", "BR001", "2024-01-01"),  # already silent in the recent window
    ("H", 1980, "45-54", "MASS", "BR001", "2025-05-01"),  # joined during the baseline window
]


def own(customer, ts):
    return (customer, ts, "CARD_PAYMENT", "DR", "POS", 10)


def salary(customer, ts):
    return (customer, ts, "SALARY", "CR", "SYSTEM", 1000)


WARNING_TRANSACTIONS = [
    *[own("E", f"2025-{m:02d}-{d:02d} 12:00") for m in (4, 5, 6) for d in (5, 15, 25)],  # 9 in baseline
    *[salary("E", f"2025-{m:02d}-25 06:00") for m in (4, 5, 6)],
    salary("E", "2025-07-25 06:00"),                    # last salary, outside the last two months
    own("E", "2025-07-15 12:00"),
    own("E", "2025-09-10 12:00"),                       # last activity before scoring
    own("E", "2025-10-01 00:00"),                       # first instant of the outcome window
    *[own("F", f"2025-{m:02d}-05 12:00") for m in (4, 5, 6, 7, 8)],
    *[own("G", f"2025-{m:02d}-{d:02d} 12:00") for m in (4, 5, 6) for d in (5, 15)],
    *[own("H", f"2025-{m:02d}-{d:02d} 12:00") for m in (5, 6, 7) for d in (5, 15, 25)],
]


def test_early_warning_features(make_db):
    con = make_db(WARNING_CUSTOMERS, WARNING_TRANSACTIONS)
    result = run_query(con, "05_early_warning_features.sql", score_date="2025-09-30")
    assert result["customer_id"].tolist() == ["E"]  # F: 3 baseline txns; G: silent; H: too new
    e = result.iloc[0]
    assert (e["baseline_txns"], e["recent_txns"], e["outcome_txns"]) == (9, 2, 1)
    assert (e["baseline_salaries"], e["last_two_months_salaries"]) == (3, 0)
    assert e["days_since_last"] == 20
    assert e["baseline_monthly"] == pytest.approx(3.0)
    assert e["recent_monthly"] == pytest.approx(2 / 3)
