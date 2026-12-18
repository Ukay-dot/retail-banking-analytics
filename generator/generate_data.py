"""Generate a synthetic year (2025) of retail current-account transactions.

Output (in data/, not committed; regenerate with this script):

* customers.csv          - one row per customer
* transactions.parquet   - one row per transaction (~0.5 million)
* planted_scenarios.json - the behaviours built into the data (see below)
* answer_key.csv         - each customer's hidden behaviour, for the tests only;
                           the analysis code never reads it (a test enforces this)

Planted scenarios
-----------------
The data is synthetic, so any pattern the analysis finds exists because it was
put here. These are listed openly; the analysis has to find and measure them
from the transactions alone (it never reads the generator's hidden labels):

* channel_migration  - every month a little more transfer and bill-payment
  activity moves from the branch to mobile and internet banking; younger
  customers start more digital and move faster.
* gradual_lapse      - about 10% of customers start to drift away at a random
  month between June and November: activity falls by more than half each month,
  salary credits stop (salaried customers move their salary first), and the
  first month of drift brings one large transfer out.
* irregular_users    - about 6% of customers transact rarely and unevenly. They
  They are not leaving, but they look quiet, so a recency-based segmentation
  can mistake them for customers who are drifting away.
* new_customers      - 40 customers join each month from February.
* december_uplift    - customers transact about 12% more in December.

Run from the repository root:

    python generator/generate_data.py
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
YEAR = 2025
BRANCHES = ["BR001", "BR002", "BR003", "BR004", "BR005", "BR006", "BR007", "BR008"]
AGE_BANDS = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
AGE_BAND_WEIGHTS = [0.13, 0.24, 0.22, 0.18, 0.13, 0.10]
AGE_BAND_RANGES = {"18-24": (18, 24), "25-34": (25, 34), "35-44": (35, 44),
                   "45-54": (45, 54), "55-64": (55, 64), "65+": (65, 85)}
# Share of "choice" transactions (transfers, bills) done digitally in January, by age band,
# and how fast that share grows per month.
DIGITAL_START = {"18-24": 0.78, "25-34": 0.70, "35-44": 0.58, "45-54": 0.45, "55-64": 0.32, "65+": 0.18}
DIGITAL_GROWTH = {"18-24": 0.012, "25-34": 0.014, "35-44": 0.014, "45-54": 0.012, "55-64": 0.010, "65+": 0.007}
MOBILE_SHARE_OF_DIGITAL = {"18-24": 0.85, "25-34": 0.75, "35-44": 0.62, "45-54": 0.50, "55-64": 0.40, "65+": 0.30}

# Customer-initiated transaction mix: type -> (weight, direction, lognormal mu, sigma)
TXN_MIX = {
    "CARD_PAYMENT": (40, "DR", 3.3, 0.9),
    "TRANSFER_OUT": (18, "DR", 4.8, 1.0),
    "BILL_PAYMENT": (14, "DR", 4.2, 0.7),
    "WITHDRAWAL": (14, "DR", 4.3, 0.6),
    "TRANSFER_IN": (9, "CR", 4.9, 1.0),
    "DEPOSIT": (5, "CR", 5.0, 0.9),
}
SEGMENT_SPEND_MULTIPLIER = {"MASS": 1.0, "AFFLUENT": 2.5, "PRIVATE": 6.0}
SALARY = {"MASS": 1_800, "AFFLUENT": 5_500, "PRIVATE": 16_000}

PLANTED_SCENARIOS = [
    {"id": "channel_migration",
     "description": "Transfers and bill payments shift from branch to mobile/internet every month; "
                    "younger customers start more digital and move faster."},
    {"id": "gradual_lapse",
     "description": "About 10% of customers start drifting away between June and November: activity "
                    "falls by more than half each month, salary credits stop, and the first drift "
                    "month brings one large transfer out."},
    {"id": "irregular_users",
     "description": "About 6% of customers transact rarely and unevenly without leaving, so "
                    "they look quiet to a recency-based segmentation."},
    {"id": "new_customers", "description": "40 customers join each month from February."},
    {"id": "december_uplift", "description": "Customers transact about 12% more in December."},
]


def month_start(month: int) -> date:
    return date(YEAR, month, 1)


def days_in_month(month: int) -> int:
    return ((month_start(month + 1) if month < 12 else date(YEAR + 1, 1, 1)) - month_start(month)).days


def make_customers(rng: np.random.Generator, n_initial: int, joiners_per_month: int) -> pd.DataFrame:
    join_months = [1] * n_initial + [m for m in range(2, 13) for _ in range(joiners_per_month)]
    n = len(join_months)
    age_band = rng.choice(AGE_BANDS, size=n, p=AGE_BAND_WEIGHTS)
    ages = np.array([rng.integers(AGE_BAND_RANGES[b][0], AGE_BAND_RANGES[b][1] + 1) for b in age_band])
    segment = rng.choice(["MASS", "AFFLUENT", "PRIVATE"], size=n, p=[0.78, 0.19, 0.03])
    join_dates = []
    for m in join_months:
        if m == 1:  # existing customers: joined in earlier years
            join_dates.append(date(2015, 1, 1) + timedelta(days=int(rng.integers(0, 3650))))
        else:
            join_dates.append(month_start(m) + timedelta(days=int(rng.integers(0, days_in_month(m)))))

    behaviour = rng.choice(["regular", "irregular"], size=n, p=[0.94, 0.06])
    drift_month = np.where(rng.random(n) < 0.10, rng.integers(6, 12, size=n), 0)
    drift_month = np.where(np.array(join_months) > 3, 0, drift_month)  # new joiners don't drift this year
    return pd.DataFrame({
        "customer_id": [f"C{i:05d}" for i in range(1, n + 1)],
        "birth_year": YEAR - ages,
        "age_band": age_band,
        "segment": segment,
        "home_branch": rng.choice(BRANCHES, size=n),
        "join_date": join_dates,
        "hidden_join_month": join_months,
        "hidden_salaried": rng.random(n) < np.where(segment == "MASS", 0.45, 0.6),
        "hidden_behaviour": behaviour,
        "hidden_drift_month": drift_month,
        "hidden_activity": rng.lognormal(np.log(9), 0.45, size=n) * np.where(segment == "MASS", 1.0, 1.4),
        "hidden_digital_offset": rng.normal(0, 0.08, size=n),
    })


def activity_multiplier(customer, month: int) -> float:
    if customer.hidden_drift_month and month >= customer.hidden_drift_month:
        k = month - customer.hidden_drift_month + 1
        return 0.0 if k >= 4 else 0.4 ** k
    return 1.0


def simulate(customers: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    types = list(TXN_MIX)
    weights = np.array([TXN_MIX[t][0] for t in types], dtype=float)
    weights /= weights.sum()
    records = []

    for c in customers.itertuples(index=False):
        for month in range(c.hidden_join_month, 13):
            first_day = max(month_start(month), c.join_date) if month == c.hidden_join_month else month_start(month)
            n_days = days_in_month(month) - (first_day.day - 1)
            multiplier = activity_multiplier(c, month)

            # Salary credit around the 25th, until the customer starts drifting.
            if c.hidden_salaried and multiplier == 1.0 and n_days > 6:
                pay_day = min(25, days_in_month(month))
                records.append((c.customer_id, datetime(YEAR, month, pay_day, 6, 0), "SALARY", "CR", "SYSTEM",
                                round(SALARY[c.segment] * rng.normal(1, 0.03), 2)))
            # First month of drift: balance moved elsewhere.
            if c.hidden_drift_month == month:
                records.append((c.customer_id, datetime(YEAR, month, int(rng.integers(1, 15)), 10, 30),
                                "TRANSFER_OUT", "DR", "MOBILE",
                                round(SALARY[c.segment] * rng.uniform(1.5, 3.0), 2)))
            # Monthly account fee.
            records.append((c.customer_id, datetime(YEAR, month, days_in_month(month), 23, 0), "FEE", "DR",
                            "SYSTEM", 2.50))

            if c.hidden_behaviour == "irregular":
                expected = 1.5 if rng.random() < 0.5 else 0.0  # quiet months are common
            else:
                expected = c.hidden_activity * (1.12 if month == 12 else 1.0)
            n_txn = rng.poisson(expected * multiplier * n_days / days_in_month(month))
            if n_txn == 0:
                continue

            digital_share = np.clip(DIGITAL_START[c.age_band] + DIGITAL_GROWTH[c.age_band] * (month - 1)
                                    + c.hidden_digital_offset, 0.02, 0.98)
            mobile_share = MOBILE_SHARE_OF_DIGITAL[c.age_band]
            for txn_type in rng.choice(types, size=n_txn, p=weights):
                _, direction, mu, sigma = TXN_MIX[txn_type]
                if txn_type == "CARD_PAYMENT":
                    channel = "POS" if rng.random() < 0.75 else "ECOMMERCE"
                elif txn_type in ("TRANSFER_OUT", "BILL_PAYMENT", "TRANSFER_IN"):
                    if rng.random() < digital_share:
                        channel = "MOBILE" if rng.random() < mobile_share else "INTERNET"
                    else:
                        channel = "BRANCH"
                elif txn_type == "WITHDRAWAL":
                    channel = "ATM" if rng.random() < 0.85 else "BRANCH"
                else:  # DEPOSIT
                    channel = "BRANCH" if rng.random() < 0.6 else "ATM"
                day = first_day.day + int(rng.integers(0, n_days))
                ts = datetime(YEAR, month, day) + timedelta(seconds=int(rng.integers(6 * 3600, 23 * 3600)))
                amount = rng.lognormal(mu, sigma) * SEGMENT_SPEND_MULTIPLIER[c.segment]
                records.append((c.customer_id, ts, str(txn_type), direction, channel, round(max(amount, 1.0), 2)))

    txns = pd.DataFrame(records, columns=["customer_id", "transaction_ts", "transaction_type", "direction",
                                          "channel", "amount"])
    txns = txns.sort_values(["transaction_ts", "customer_id"], kind="stable").reset_index(drop=True)
    txns.insert(0, "transaction_id", [f"T{i:07d}" for i in range(1, len(txns) + 1)])
    return txns


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=2025)
    parser.add_argument("--customers", type=int, default=4000)
    parser.add_argument("--joiners-per-month", type=int, default=40)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data")
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    customers = make_customers(rng, args.customers, args.joiners_per_month)
    transactions = simulate(customers, rng)

    out: Path = args.output
    out.mkdir(parents=True, exist_ok=True)
    public = customers[[c for c in customers.columns if not c.startswith("hidden_")]]
    public.to_csv(out / "customers.csv", index=False)
    con = duckdb.connect()
    con.register("transactions_df", transactions)
    con.execute(f"COPY transactions_df TO '{(out / 'transactions.parquet').as_posix()}' (FORMAT parquet)")
    answer_key = customers[["customer_id", "hidden_behaviour", "hidden_salaried", "hidden_drift_month"]]
    answer_key.columns = ["customer_id", "behaviour", "salaried", "drift_month"]
    answer_key.to_csv(out / "answer_key.csv", index=False)
    (out / "planted_scenarios.json").write_text(json.dumps(
        {"note": "Behaviours deliberately built into the synthetic data.", "scenarios": PLANTED_SCENARIOS},
        indent=2) + "\n")
    print(f"wrote {len(public):,} customers and {len(transactions):,} transactions to {out}")


if __name__ == "__main__":
    main()
