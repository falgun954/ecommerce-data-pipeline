"""
Loading layer.

Writes the star schema into a SQL warehouse.

Primary path: SQLAlchemy engine (works with Postgres, SQLite, Snowflake, etc.
via DATABASE_URL). Fallback path: Python's built-in sqlite3, so the pipeline
runs anywhere with zero extra dependencies.

Also writes processed Parquet files (CSV fallback), mimicking a
lake + warehouse pattern.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_DB_URL = "sqlite:///data/warehouse.db"
DEFAULT_SQLITE_PATH = Path("data") / "warehouse.db"


def _load_via_sqlalchemy(tables: dict[str, pd.DataFrame], url: str) -> None:
    from sqlalchemy import create_engine, text

    logger.info("Connecting to warehouse: %s", url.split("@")[-1])  # never log credentials
    engine = create_engine(url)
    with engine.begin() as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False)
            count = conn.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar()
            logger.info("Loaded %s: %d rows", name, count)


def _load_via_sqlite3(tables: dict[str, pd.DataFrame], db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Connecting to SQLite warehouse: %s", db_path)
    with sqlite3.connect(db_path) as conn:
        for name, df in tables.items():
            df.to_sql(name, conn, if_exists="replace", index=False)
            count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            logger.info("Loaded %s: %d rows", name, count)


def load_to_warehouse(tables: dict[str, pd.DataFrame]) -> None:
    """Load all tables. Uses DATABASE_URL if set (requires SQLAlchemy),
    otherwise falls back to local SQLite via the standard library."""
    url = os.environ.get("DATABASE_URL")
    if url:
        _load_via_sqlalchemy(tables, url)
        return
    try:
        _load_via_sqlalchemy(tables, DEFAULT_DB_URL)
    except ImportError:
        logger.warning("SQLAlchemy not installed; falling back to sqlite3 stdlib")
        _load_via_sqlite3(tables, DEFAULT_SQLITE_PATH)


def load_to_parquet(tables: dict[str, pd.DataFrame], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        path = out_dir / f"{name}.parquet"
        try:
            df.to_parquet(path, index=False)
            logger.info("Wrote %s", path)
        except ImportError:
            # pyarrow not installed — fall back to CSV so the pipeline still works
            csv_path = out_dir / f"{name}.csv"
            df.to_csv(csv_path, index=False)
            logger.warning("pyarrow missing, wrote CSV instead: %s", csv_path)
