# Architecture & Design Decisions

This doc explains the *why* behind the pipeline's structure — useful for
walking through the project in an interview.

## Pipeline stages

1. **Extract** (`src/ingestion/extract.py`) — reads raw CSV/JSONL sources
   into DataFrames. Every extractor returns the same shape (a DataFrame),
   so swapping a CSV source for an API or a database extract later doesn't
   change anything downstream.

2. **Transform** (`src/transformation/transform.py`) — split into two
   distinct concerns that are easy to conflate but shouldn't be:
   - `clean_*` functions fix data quality problems in each raw source
     (wrong types, inconsistent casing, duplicates, invalid values).
   - `build_*` functions reshape cleaned sources into a star schema
     (dimensions + facts). Cleaning and modeling are separate steps so
     each can be tested and reasoned about independently.

3. **Quality gate** (`src/quality/checks.py`) — runs after modeling, before
   loading. This ordering matters: checks run against the *final* shape
   the warehouse will see, not raw intermediate data. Checks carry a
   severity (`CRITICAL` / `WARNING`); only critical failures halt the
   pipeline, so the system stays useful even when non-blocking anomalies
   show up.

4. **Load** (`src/loading/load.py`) — writes to a SQL warehouse (Postgres
   in production, SQLite for local dev, selected via `DATABASE_URL`) and
   to Parquet (a simple lake layer). Loads use replace semantics for
   idempotency — rerunning a failed pipeline run is always safe.

## Why a star schema

Dimensional modeling was chosen over a normalized (3NF) schema because the
end consumers are analytics queries (revenue by category, cohort
retention, RFM segments) that need to aggregate facts against a handful of
descriptive attributes. A star schema keeps those queries to simple joins
against small dimension tables instead of multi-hop joins across a
normalized schema.

`dim_date` is a classic pattern: rather than compute "is this a weekend?"
or "which fiscal month?" in every query, that logic is computed once when
the dimension is built.

## Why Airflow tasks pass data via disk, not XCom

Airflow's XCom is designed for small pieces of metadata (a file path, a row
count, a status flag) — it's backed by the metadata database and isn't
meant to carry DataFrames. The DAG here writes intermediate results to
`data/staging/` and `data/modeled/` between tasks, and each task reads what
it needs from disk. This also means intermediate state is inspectable
during debugging — you can look at `data/modeled/fact_orders.csv` after a
failed load task to see exactly what would have loaded.

## Why the quality framework is hand-rolled instead of Great Expectations

For a portfolio project, a ~150-line dependency-free checks engine
demonstrates the *concepts* (declarative expectations, severity levels, a
structured report, a hard gate) without requiring the reader to learn a
third-party framework's API just to see what's being tested. In a real
production system at scale, adopting Great Expectations, dbt tests, or
Soda would be the pragmatic choice — the `docs` mention this explicitly
under "Extending this project" in the README.

## Why SQLAlchemy with a stdlib sqlite3 fallback

`load_to_warehouse()` tries SQLAlchemy first (so the same code path works
against Postgres, MySQL, Snowflake, etc. via `DATABASE_URL`), and falls
back to Python's built-in `sqlite3` module if SQLAlchemy isn't installed.
This means the pipeline runs in constrained environments (a fresh
container, a CI runner with minimal deps) without any external
dependencies at all, while still being production-ready when SQLAlchemy
and a real `DATABASE_URL` are available.

## Testing strategy

- **Unit tests** (`tests/test_transform_and_quality.py`) test cleaning
  logic and quality checks in isolation, with small hand-built DataFrames
  where the expected output is obvious by inspection.
- **Integration test** (`tests/test_pipeline_integration.py`) runs the
  actual generator and pipeline as subprocesses against a temp directory,
  then queries the resulting SQLite warehouse to confirm the tables exist
  and a real analytics query returns sane results. This catches wiring
  bugs (import errors, schema mismatches) that unit tests alone wouldn't.

## What would change for a real production deployment

- Extraction would pull from actual upstream systems (a production DB via
  CDC/replication, S3 event notifications for clickstream, a CRM API) —
  the extractor interface wouldn't need to change.
- Loads would move from full-table replace to incremental upserts (Airflow
  DAG parameterized by execution date, `MERGE`/`ON CONFLICT` logic).
- Quality checks would alert (Slack/PagerDuty) on failure rather than just
  logging, and historical check results would be stored for trend
  monitoring.
- Secrets (`DATABASE_URL`, etc.) would come from a secrets manager, not
  environment variables in a compose file.
