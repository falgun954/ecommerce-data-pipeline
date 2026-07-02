# E-Commerce Data Pipeline

A production-style batch data pipeline built to demonstrate the full range of
data engineering skills — from Python ETL fundamentals to orchestration,
data quality gating, dimensional modeling, containerization, and CI/CD.

The pipeline ingests messy raw e-commerce data (customers, products, orders,
clickstream events), cleans and validates it, models it into a **star
schema**, and loads it into a SQL warehouse for analytics.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        A1[customers.csv]
        A2[products.csv]
        A3[orders.csv]
        A4[order_items.csv]
        A5[web_events.jsonl]
    end

    subgraph Extract
        B[extract.py]
    end

    subgraph Transform
        C1[clean_*<br/>types, nulls, dedup]
        C2[build_*<br/>star schema modeling]
    end

    subgraph Quality Gate
        D{15 checks:<br/>uniqueness, nulls,<br/>referential integrity}
    end

    subgraph Load
        E1[(SQL Warehouse<br/>SQLite / Postgres)]
        E2[(Parquet Lake)]
    end

    subgraph Analytics
        F[SQL: cohorts, RFM,<br/>funnels, window fns]
    end

    A1 & A2 & A3 & A4 & A5 --> B --> C1 --> C2 --> D
    D -- pass --> E1
    D -- pass --> E2
    D -- critical fail --> X[Pipeline halts<br/>bad data never ships]
    E1 --> F
```

**Orchestration:** the same steps run as an Airflow DAG (`dags/`) for
production scheduling, retries, and observability — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Star Schema

| Table | Type | Grain |
|---|---|---|
| `dim_customer` | Dimension | one row per customer |
| `dim_product` | Dimension | one row per product |
| `dim_date` | Dimension | one row per calendar day |
| `fact_orders` | Fact | one row per order line item |
| `fact_web_events` | Fact | one row per clickstream event |

Full DDL: [`sql/ddl/create_star_schema.sql`](sql/ddl/create_star_schema.sql)

## What this project demonstrates

- **Python ETL** — extraction from CSV/JSONL, pandas-based cleaning (type
  coercion, dedup, null handling, currency parsing)
- **Dimensional modeling** — star schema with surrogate keys and a proper
  date dimension
- **Data quality engineering** — a reusable checks framework (uniqueness,
  null constraints, referential integrity, allowed-value sets) with
  critical vs. warning severity and a hard pipeline gate
- **SQL** — CTEs, window functions (`RANK`, `LAG`, `NTILE`), cohort
  retention analysis, RFM segmentation, funnel analysis
- **Orchestration** — an Airflow DAG with isolated, retryable tasks
- **Containerization** — Dockerfile for the pipeline + Docker Compose stack
  (Postgres warehouse + Airflow)
- **Testing** — unit tests for transformation logic and quality checks,
  plus an end-to-end integration test
- **CI/CD** — GitHub Actions running lint, tests, a pipeline smoke run, and
  a Docker build on every push

## Project layout

```
├── src/
│   ├── ingestion/       # data generator + extract.py
│   ├── transformation/  # cleaning + star schema builders
│   ├── quality/         # checks framework
│   ├── loading/         # warehouse + parquet writers
│   └── pipeline.py      # local entrypoint (extract → transform → quality → load)
├── dags/                # Airflow DAG (production orchestration)
├── sql/
│   ├── ddl/             # Postgres star schema DDL
│   └── analytics/       # business queries (window fns, cohorts, RFM)
├── docker/              # Dockerfile + docker-compose (Postgres + Airflow)
├── tests/               # unit + integration tests
└── .github/workflows/   # CI pipeline
```

## Quickstart

### Option A — run locally (SQLite, zero setup)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python src/ingestion/generate_data.py     # generates synthetic raw data
python -m src.pipeline                    # extract -> transform -> quality gate -> load

sqlite3 data/warehouse.db < sql/analytics/business_queries.sql
```

### Option B — full stack with Docker (Postgres + Airflow)

```bash
cd docker
docker compose up -d
```

Airflow UI: http://localhost:8080 (`airflow` / `airflow`) — trigger the
`ecommerce_daily_etl` DAG. Warehouse is reachable at `localhost:5433`
(`warehouse` / `warehouse`, db `analytics`).

### Run tests

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Design notes

- **Quality gate before load.** `run_quality_suite()` runs 15 checks and
  `raise_on_critical()` stops the pipeline before anything bad reaches the
  warehouse. Non-critical issues log as warnings so the pipeline stays
  observable without being fragile.
- **DataFrames never cross Airflow's XCom.** Intermediate state is written
  to disk between tasks — XCom is for small metadata, not data payloads.
- **Idempotent loads.** Tables load with replace semantics, so re-running a
  DAG run (or the local pipeline) after a failure is always safe.
- **SQLite fallback.** `load.py` uses SQLAlchemy/Postgres when
  `DATABASE_URL` is set, and falls back to stdlib `sqlite3` otherwise —
  useful for running the whole thing with zero external dependencies.

## Extending this project

- Swap the synthetic generator for a real API (e.g. a public e-commerce
  dataset) to show ingestion from a live source
- Add `dbt` on top of the star schema for declarative transformations and
  built-in testing
- Add a BI layer (Metabase/Superset) pointed at the Postgres warehouse
- Add incremental/upsert loads instead of full-table replace

## License

MIT — see [LICENSE](LICENSE).
