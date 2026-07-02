"""
Extraction layer.

Reads raw source files into pandas DataFrames. In a real system these
functions would pull from APIs, S3, Kafka, or production databases —
the interface (return typed DataFrames) stays the same, which is the point:
downstream code never cares where data came from.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def extract_csv(path: Path) -> pd.DataFrame:
    logger.info("Extracting CSV: %s", path)
    df = pd.read_csv(path)
    logger.info("  -> %d rows, %d columns", len(df), len(df.columns))
    return df


def extract_jsonl(path: Path) -> pd.DataFrame:
    logger.info("Extracting JSONL: %s", path)
    records = []
    with path.open() as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("  skipping malformed JSON on line %d", line_no)
    df = pd.DataFrame(records)
    logger.info("  -> %d rows", len(df))
    return df


def extract_all(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """Extract every source into a dict of DataFrames keyed by source name."""
    return {
        "customers": extract_csv(raw_dir / "customers.csv"),
        "products": extract_csv(raw_dir / "products.csv"),
        "orders": extract_csv(raw_dir / "orders.csv"),
        "order_items": extract_csv(raw_dir / "order_items.csv"),
        "web_events": extract_jsonl(raw_dir / "web_events.jsonl"),
    }
