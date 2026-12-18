"""Shared fixtures.

* `make_db` builds a DuckDB connection over a tiny, hand-written dataset, so the SQL can be
  checked against answers worked out by hand.
* `full_data` is the generated dataset in data/. It is generated on first use if missing.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from retailbank.db import DATA_DIR, REPO_ROOT, connect

CUSTOMER_COLUMNS = ["customer_id", "birth_year", "age_band", "segment", "home_branch", "join_date"]
TRANSACTION_COLUMNS = ["transaction_id", "customer_id", "transaction_ts", "transaction_type", "direction",
                       "channel", "amount"]


def write_dataset(directory: Path, customers: list[tuple], transactions: list[tuple]) -> Path:
    """Write customers.csv and transactions.parquet in the same layout as the generator."""
    directory.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(customers, columns=CUSTOMER_COLUMNS).to_csv(directory / "customers.csv", index=False)
    txns = pd.DataFrame(
        [(f"T{i:07d}", *row) for i, row in enumerate(transactions, start=1)], columns=TRANSACTION_COLUMNS)
    txns["transaction_ts"] = pd.to_datetime(txns["transaction_ts"])
    txns["amount"] = txns["amount"].astype(float)
    con = duckdb.connect()
    con.register("txns", txns)
    con.execute(f"COPY txns TO '{(directory / 'transactions.parquet').as_posix()}' (FORMAT parquet)")
    con.close()
    return directory


@pytest.fixture
def make_db(tmp_path):
    def factory(customers, transactions):
        return connect(write_dataset(tmp_path / "data", customers, transactions))
    return factory


@pytest.fixture(scope="session")
def full_data() -> Path:
    if not (DATA_DIR / "transactions.parquet").exists():
        subprocess.run([sys.executable, str(REPO_ROOT / "generator" / "generate_data.py")], check=True)
    return DATA_DIR


@pytest.fixture(scope="session")
def full_con(full_data):
    return connect(full_data)


@pytest.fixture(scope="session")
def answer_key(full_data) -> pd.DataFrame:
    """Hidden behaviour of every customer. Only tests may read this file."""
    return pd.read_csv(full_data / "answer_key.csv")


def read_parquet(path: Path) -> pd.DataFrame:
    """Read a parquet file through DuckDB, so pandas needs no parquet engine of its own."""
    return duckdb.read_parquet(path.as_posix()).df()
