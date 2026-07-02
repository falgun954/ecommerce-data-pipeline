-- Star schema DDL (PostgreSQL dialect).
-- Explicit constraints document the contract the pipeline's quality
-- checks enforce upstream — defense in depth.

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.dim_customer (
    customer_key    INTEGER PRIMARY KEY,
    full_name       TEXT NOT NULL,
    email           TEXT,
    country         CHAR(2),
    signup_date     DATE
);

CREATE TABLE IF NOT EXISTS analytics.dim_product (
    product_key     INTEGER PRIMARY KEY,
    product_name    TEXT NOT NULL,
    category        TEXT NOT NULL,
    unit_price      NUMERIC(10,2) CHECK (unit_price > 0),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS analytics.dim_date (
    date_key        INTEGER PRIMARY KEY,   -- YYYYMMDD
    date            DATE NOT NULL,
    year            SMALLINT NOT NULL,
    month           SMALLINT NOT NULL,
    day             SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,     -- 0 = Monday
    is_weekend      BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics.fact_orders (
    order_item_id   UUID PRIMARY KEY,
    order_id        INTEGER NOT NULL,
    customer_key    INTEGER NOT NULL REFERENCES analytics.dim_customer(customer_key),
    product_key     INTEGER NOT NULL REFERENCES analytics.dim_product(product_key),
    date_key        INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    order_ts        TIMESTAMPTZ NOT NULL,
    status          TEXT NOT NULL,
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    unit_price      NUMERIC(10,2) NOT NULL,
    line_amount     NUMERIC(12,2) NOT NULL CHECK (line_amount > 0)
);

CREATE TABLE IF NOT EXISTS analytics.fact_web_events (
    event_id        UUID PRIMARY KEY,
    customer_key    INTEGER REFERENCES analytics.dim_customer(customer_key),  -- NULL = anonymous
    date_key        INTEGER NOT NULL REFERENCES analytics.dim_date(date_key),
    event_ts        TIMESTAMPTZ NOT NULL,
    event_type      TEXT NOT NULL,
    session_id      TEXT NOT NULL,
    device          TEXT
);

-- Indexes tuned for the analytics queries in sql/analytics/
CREATE INDEX IF NOT EXISTS idx_fact_orders_date     ON analytics.fact_orders(date_key);
CREATE INDEX IF NOT EXISTS idx_fact_orders_customer ON analytics.fact_orders(customer_key);
CREATE INDEX IF NOT EXISTS idx_fact_orders_status   ON analytics.fact_orders(status);
CREATE INDEX IF NOT EXISTS idx_fact_events_type_ts  ON analytics.fact_web_events(event_type, event_ts);
