"""Integration test: run the full ETL against freshly generated data."""

import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_full_pipeline_end_to_end(tmp_path, monkeypatch):
    # generate a small dataset, run pipeline, verify warehouse contents
    monkeypatch.chdir(ROOT)
    gen = subprocess.run(
        [sys.executable, "src/ingestion/generate_data.py",
         "--customers", "50", "--orders", "200", "--events", "300"],
        capture_output=True, text=True,
    )
    assert gen.returncode == 0, gen.stderr

    run = subprocess.run(
        [sys.executable, "-m", "src.pipeline"],
        capture_output=True, text=True,
    )
    assert run.returncode == 0, run.stderr

    db = ROOT / "data" / "warehouse.db"
    assert db.exists()

    with sqlite3.connect(db) as conn:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        expected = {"dim_customer", "dim_product", "dim_date",
                    "fact_orders", "fact_web_events"}
        assert expected <= tables

        # revenue query must return rows and only positive amounts
        rows = conn.execute("""
            SELECT p.category, ROUND(SUM(f.line_amount), 2) AS revenue
            FROM fact_orders f
            JOIN dim_product p ON p.product_key = f.product_key
            WHERE f.status = 'completed'
            GROUP BY p.category
        """).fetchall()
        assert len(rows) > 0
        assert all(r[1] > 0 for r in rows)
