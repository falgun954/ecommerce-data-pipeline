"""Unit tests for the transformation and data quality layers."""

import pandas as pd
import pytest

from src.transformation.transform import (
    clean_customers,
    clean_order_items,
    clean_products,
    build_dim_date,
)
from src.quality.checks import (
    Severity,
    check_no_nulls,
    check_positive,
    check_referential_integrity,
    check_unique,
    QualityReport,
    CheckResult,
)


# ------------------------------------------------------------ transform ----

def test_clean_customers_dedupes_and_normalizes():
    raw = pd.DataFrame({
        "customer_id": [1, 1, 2],
        "first_name": ["  MAYA ", "  MAYA ", "ben"],
        "last_name": ["patel", "patel", "LEE"],
        "email": ["Maya@Example.COM", "Maya@Example.COM", None],
        "country": ["us", "us", "unknown"],
        "signup_date": ["2023-01-05", "2023-01-05", "not-a-date"],
    })
    out = clean_customers(raw)
    assert len(out) == 2                                # duplicate dropped
    assert out.iloc[0]["first_name"] == "Maya"          # trimmed + title case
    assert out.iloc[0]["email"] == "maya@example.com"   # lowercased
    assert pd.isna(out.iloc[1]["country"])              # 'unknown' -> null
    assert pd.isna(out.iloc[1]["signup_date"])          # bad date coerced


def test_clean_products_strips_currency_symbols():
    raw = pd.DataFrame({
        "product_id": [1, 2],
        "product_name": ["A", "B"],
        "category": ["X", "X"],
        "unit_price": ["$19.99", "5.50"],
        "is_active": [True, False],
    })
    out = clean_products(raw)
    assert out["unit_price"].tolist() == [19.99, 5.50]
    assert out["unit_price"].dtype == float


def test_clean_order_items_drops_bad_quantities_and_computes_amount():
    raw = pd.DataFrame({
        "order_item_id": ["a", "b", "c"],
        "order_id": [1, 1, 2],
        "product_id": [1, 2, 3],
        "quantity": [2, -1, 0],
        "unit_price": [10.0, 5.0, 3.0],
    })
    out = clean_order_items(raw)
    assert len(out) == 1
    assert out.iloc[0]["line_amount"] == 20.0


def test_build_dim_date_flags_weekends():
    orders = pd.DataFrame({"order_ts": pd.to_datetime(["2024-01-06"])})  # Saturday
    events = pd.DataFrame({"event_ts": pd.to_datetime(["2024-01-08"])})  # Monday
    dim = build_dim_date(orders, events)
    weekend = dim.set_index("date_key").loc[20240106, "is_weekend"]
    weekday = dim.set_index("date_key").loc[20240108, "is_weekend"]
    assert bool(weekend) is True
    assert bool(weekday) is False


# -------------------------------------------------------------- quality ----

def test_check_unique_detects_duplicates():
    df = pd.DataFrame({"id": [1, 2, 2]})
    result = check_unique(df, "t", "id")
    assert result.passed is False


def test_check_no_nulls_passes_on_clean_column():
    df = pd.DataFrame({"a": [1, 2, 3]})
    assert check_no_nulls(df, "t", ["a"]).passed is True


def test_check_positive_fails_on_zero():
    df = pd.DataFrame({"qty": [1, 0, 3]})
    assert check_positive(df, "t", "qty").passed is False


def test_referential_integrity_finds_orphans():
    fact = pd.DataFrame({"customer_key": [1, 2, 99]})
    dim = pd.DataFrame({"customer_key": [1, 2, 3]})
    result = check_referential_integrity(fact, dim, "fact", "customer_key")
    assert result.passed is False
    assert "1 orphan" in result.detail


def test_report_raises_only_on_critical():
    report = QualityReport()
    report.add(CheckResult("t", "warn_check", False, Severity.WARNING))
    report.raise_on_critical()  # warnings don't raise

    report.add(CheckResult("t", "crit_check", False, Severity.CRITICAL))
    with pytest.raises(ValueError, match="crit_check"):
        report.raise_on_critical()
