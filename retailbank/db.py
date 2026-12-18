"""DuckDB connection with views over the generated data files."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = REPO_ROOT / "sql"
DATA_DIR = REPO_ROOT / "data"


def _sql_literal(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def connect(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """An in-memory DuckDB database with the views in sql/00_views.sql."""
    for name in ("customers.csv", "transactions.parquet"):
        if not (data_dir / name).exists():
            raise FileNotFoundError(f"{data_dir / name} is missing: run `python generator/generate_data.py` first")
    con = duckdb.connect()
    # View definitions cannot take parameters, so the two file paths are inlined as literals.
    views = (SQL_DIR / "00_views.sql").read_text()
    views = views.replace("$customers_file", _sql_literal(data_dir / "customers.csv"))
    views = views.replace("$transactions_file", _sql_literal(data_dir / "transactions.parquet"))
    con.execute(views)
    return con


def run_query(con: duckdb.DuckDBPyConnection, file_name: str, **params) -> pd.DataFrame:
    """Run one of the files in sql/ with named parameters ($name in the SQL)."""
    return con.execute((SQL_DIR / file_name).read_text(), params or None).df()
