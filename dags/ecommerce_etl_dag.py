"""
Airflow DAG: daily e-commerce ETL.

Mirrors src/pipeline.py but as discrete, retryable, observable tasks.
Runs inside the Docker Compose stack (see docker/docker-compose.yml).

Design choices worth noting in interviews:
- Each stage is its own task so failures are isolated and retryable.
- Data passes between tasks via the warehouse/lake, NOT XCom
  (XCom is for small metadata only — never DataFrames).
- The quality gate sits between transform and load: bad data can't ship.
- catchup=False + idempotent loads (replace semantics) keep reruns safe.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator

ROOT = Path("/opt/airflow/project")  # mounted in docker-compose

default_args = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "depends_on_past": False,
    "email_on_failure": False,
}


def _extract(**_):
    import sys
    sys.path.insert(0, str(ROOT))
    from src.ingestion.extract import extract_all
    raw = extract_all(ROOT / "data" / "raw")
    # persist intermediate state to disk (never pass DataFrames via XCom)
    staging = ROOT / "data" / "staging"
    staging.mkdir(exist_ok=True)
    for name, df in raw.items():
        df.to_csv(staging / f"{name}.csv", index=False)


def _transform_and_validate(**_):
    import sys
    sys.path.insert(0, str(ROOT))
    import pandas as pd
    from src.transformation.transform import transform_all
    from src.quality.checks import run_quality_suite

    staging = ROOT / "data" / "staging"
    raw = {p.stem: pd.read_csv(p) for p in staging.glob("*.csv")}
    tables = transform_all(raw)
    report = run_quality_suite(tables)
    report.raise_on_critical()          # fail the task -> Airflow alerts

    modeled = ROOT / "data" / "modeled"
    modeled.mkdir(exist_ok=True)
    for name, df in tables.items():
        df.to_csv(modeled / f"{name}.csv", index=False)


def _load(**_):
    import sys
    sys.path.insert(0, str(ROOT))
    import pandas as pd
    from src.loading.load import load_to_warehouse

    modeled = ROOT / "data" / "modeled"
    tables = {p.stem: pd.read_csv(p) for p in modeled.glob("*.csv")}
    load_to_warehouse(tables)


with DAG(
    dag_id="ecommerce_daily_etl",
    description="Extract -> transform -> quality gate -> load (star schema)",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule="0 5 * * *",   # 05:00 UTC daily, after upstream exports land
    catchup=False,
    tags=["ecommerce", "etl", "production"],
) as dag:

    extract = PythonOperator(task_id="extract", python_callable=_extract)

    transform_validate = PythonOperator(
        task_id="transform_and_validate",
        python_callable=_transform_and_validate,
    )

    load = PythonOperator(task_id="load_warehouse", python_callable=_load)

    extract >> transform_validate >> load
