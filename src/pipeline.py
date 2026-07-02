"""
Pipeline entrypoint: extract -> transform -> quality gate -> load.

Run locally:
    python -m src.pipeline

The same steps are orchestrated by Airflow in production (see dags/).
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from src.ingestion.extract import extract_all
from src.transformation.transform import transform_all
from src.quality.checks import run_quality_suite
from src.loading.load import load_to_warehouse, load_to_parquet

ROOT = Path(__file__).resolve().parents[1]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("pipeline")


def run() -> None:
    start = time.time()
    logger.info("=== Pipeline start ===")

    raw = extract_all(ROOT / "data" / "raw")
    tables = transform_all(raw)

    report = run_quality_suite(tables)
    report.raise_on_critical()  # hard gate: bad data never reaches the warehouse

    load_to_warehouse(tables)
    load_to_parquet(tables, ROOT / "data" / "processed")

    logger.info("=== Pipeline complete in %.1fs | quality: %s ===",
                time.time() - start, report.summary())


if __name__ == "__main__":
    try:
        run()
    except Exception:
        logger.exception("Pipeline failed")
        sys.exit(1)
