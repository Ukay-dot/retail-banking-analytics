"""The generator is deterministic and writes the files the analysis expects."""

import json
import subprocess
import sys

import pandas as pd
import pytest

from retailbank.db import REPO_ROOT
from tests.conftest import read_parquet

GENERATOR = REPO_ROOT / "generator" / "generate_data.py"


def generate(out, seed=7):
    subprocess.run([sys.executable, str(GENERATOR), "--seed", str(seed), "--customers", "150",
                    "--joiners-per-month", "5", "--output", str(out)], check=True, capture_output=True)
    return (pd.read_csv(out / "customers.csv"), read_parquet(out / "transactions.parquet"))



def test_same_seed_same_data(tmp_path):
    first, second = generate(tmp_path / "a"), generate(tmp_path / "b")
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])


def test_different_seed_different_data(tmp_path):
    assert not generate(tmp_path / "a")[1].equals(generate(tmp_path / "b", seed=8)[1])


def test_output_is_well_formed(tmp_path):
    customers, txns = generate(tmp_path / "out")
    assert len(customers) == 150 + 11 * 5
    assert customers["customer_id"].is_unique and txns["transaction_id"].is_unique
    assert set(txns["customer_id"]) <= set(customers["customer_id"])
    assert (txns["amount"] > 0).all()
    assert set(txns["direction"]) == {"DR", "CR"}
    assert txns["transaction_ts"].dt.year.eq(2025).all()
    joined = txns.merge(customers, on="customer_id")
    assert (joined["transaction_ts"] >= pd.to_datetime(joined["join_date"])).all()
    assert not any(c.startswith("hidden") for c in customers.columns)
    scenarios = json.loads((tmp_path / "out" / "planted_scenarios.json").read_text())
    assert {s["id"] for s in scenarios["scenarios"]} == {
        "channel_migration", "gradual_lapse", "irregular_users", "new_customers", "december_uplift"}
