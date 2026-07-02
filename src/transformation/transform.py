"""
Transformation layer.

Two stages:
1. clean_*   — fix real-world messiness (types, nulls, duplicates, bad values)
2. build_*   — model cleaned data into a star schema (dims + facts)

Star schema produced:
    dim_customer, dim_product, dim_date
    fact_orders (one row per order item)
    fact_web_events
"""

from __future__ import annotations

import logging

import pandas as pd

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- cleaning --

def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates(subset=["customer_id"], keep="first").copy()
    df["first_name"] = df["first_name"].str.strip().str.title()
    df["last_name"] = df["last_name"].str.strip().str.title()
    df["email"] = df["email"].str.lower()
    df["country"] = (
        df["country"].str.upper().replace({"UNKNOWN": None})
    )
    df["signup_date"] = pd.to_datetime(df["signup_date"], errors="coerce")
    logger.info("clean_customers: %d rows after dedup", len(df))
    return df


def clean_products(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # strip currency symbols, coerce to float
    df["unit_price"] = (
        df["unit_price"].astype(str).str.replace(r"[^0-9.]", "", regex=True)
    )
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df["is_active"] = df["is_active"].astype(bool)
    return df


def clean_orders(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates(subset=["order_id"]).copy()
    df["order_ts"] = pd.to_datetime(df["order_ts"], errors="coerce")
    df["status"] = df["status"].str.lower().str.strip()
    df = df.dropna(subset=["order_ts", "customer_id"])
    return df


def clean_order_items(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates(subset=["order_item_id"]).copy()
    # negative or zero quantities are data errors -> drop and log
    bad = df["quantity"] <= 0
    if bad.any():
        logger.warning("clean_order_items: dropping %d rows with quantity <= 0", bad.sum())
    df = df[~bad].copy()
    df["line_amount"] = (df["quantity"] * df["unit_price"]).round(2)
    return df


def clean_web_events(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates(subset=["event_id"]).copy()
    df["event_ts"] = pd.to_datetime(df["event_ts"], errors="coerce")
    df = df.dropna(subset=["event_ts"])
    # anonymous events keep null customer_id — that's valid, not an error
    df["customer_id"] = df["customer_id"].astype("Int64")
    return df


# ---------------------------------------------------------------- modeling --

def build_dim_customer(customers: pd.DataFrame) -> pd.DataFrame:
    dim = customers.rename(columns={"customer_id": "customer_key"}).copy()
    dim["full_name"] = dim["first_name"] + " " + dim["last_name"]
    return dim[["customer_key", "full_name", "email", "country", "signup_date"]]


def build_dim_product(products: pd.DataFrame) -> pd.DataFrame:
    dim = products.rename(columns={"product_id": "product_key"}).copy()
    return dim[["product_key", "product_name", "category", "unit_price", "is_active"]]


def build_dim_date(orders: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    all_dates = pd.concat([
        orders["order_ts"].dt.normalize(),
        events["event_ts"].dt.normalize(),
    ]).dropna().drop_duplicates().sort_values()
    dim = pd.DataFrame({"date": all_dates})
    dim["date_key"] = dim["date"].dt.strftime("%Y%m%d").astype(int)
    dim["year"] = dim["date"].dt.year
    dim["month"] = dim["date"].dt.month
    dim["day"] = dim["date"].dt.day
    dim["day_of_week"] = dim["date"].dt.dayofweek
    dim["is_weekend"] = dim["day_of_week"].isin([5, 6])
    return dim[["date_key", "date", "year", "month", "day", "day_of_week", "is_weekend"]]


def build_fact_orders(orders: pd.DataFrame, items: pd.DataFrame) -> pd.DataFrame:
    fact = items.merge(orders, on="order_id", how="inner")
    fact["date_key"] = fact["order_ts"].dt.strftime("%Y%m%d").astype(int)
    fact = fact.rename(columns={
        "customer_id": "customer_key",
        "product_id": "product_key",
    })
    return fact[[
        "order_item_id", "order_id", "customer_key", "product_key", "date_key",
        "order_ts", "status", "quantity", "unit_price", "line_amount",
    ]]


def build_fact_web_events(events: pd.DataFrame) -> pd.DataFrame:
    fact = events.rename(columns={"customer_id": "customer_key"}).copy()
    fact["date_key"] = fact["event_ts"].dt.strftime("%Y%m%d").astype(int)
    return fact[[
        "event_id", "customer_key", "date_key", "event_ts",
        "event_type", "session_id", "device",
    ]]


def transform_all(raw: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Full transform: clean every source, then build the star schema."""
    customers = clean_customers(raw["customers"])
    products = clean_products(raw["products"])
    orders = clean_orders(raw["orders"])
    items = clean_order_items(raw["order_items"])
    events = clean_web_events(raw["web_events"])

    return {
        "dim_customer": build_dim_customer(customers),
        "dim_product": build_dim_product(products),
        "dim_date": build_dim_date(orders, events),
        "fact_orders": build_fact_orders(orders, items),
        "fact_web_events": build_fact_web_events(events),
    }
