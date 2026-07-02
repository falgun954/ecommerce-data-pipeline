"""
Data quality framework.

A lightweight, dependency-free checks engine in the spirit of Great
Expectations: declare expectations per table, run them, get a structured
report. The pipeline fails hard if any CRITICAL check fails.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

import pandas as pd

logger = logging.getLogger(__name__)


class Severity(str, Enum):
    CRITICAL = "critical"   # pipeline must stop
    WARNING = "warning"     # log and continue


@dataclass
class CheckResult:
    table: str
    check: str
    passed: bool
    severity: Severity
    detail: str = ""


@dataclass
class QualityReport:
    results: list[CheckResult] = field(default_factory=list)

    def add(self, result: CheckResult) -> None:
        self.results.append(result)
        level = logging.INFO if result.passed else (
            logging.ERROR if result.severity == Severity.CRITICAL else logging.WARNING
        )
        logger.log(level, "[%s] %s.%s %s", 
                   "PASS" if result.passed else "FAIL",
                   result.table, result.check, result.detail)

    @property
    def critical_failures(self) -> list[CheckResult]:
        return [r for r in self.results
                if not r.passed and r.severity == Severity.CRITICAL]

    def raise_on_critical(self) -> None:
        if self.critical_failures:
            names = ", ".join(f"{r.table}.{r.check}" for r in self.critical_failures)
            raise ValueError(f"Critical data quality failures: {names}")

    def summary(self) -> str:
        passed = sum(r.passed for r in self.results)
        return f"{passed}/{len(self.results)} checks passed"


# ------------------------------------------------------------------ checks --

def check_not_empty(df: pd.DataFrame, table: str,
                    severity=Severity.CRITICAL) -> CheckResult:
    return CheckResult(table, "not_empty", len(df) > 0, severity,
                       f"({len(df)} rows)")


def check_no_nulls(df: pd.DataFrame, table: str, columns: list[str],
                   severity=Severity.CRITICAL) -> CheckResult:
    null_counts = {c: int(df[c].isna().sum()) for c in columns}
    bad = {c: n for c, n in null_counts.items() if n > 0}
    return CheckResult(table, "no_nulls", not bad, severity,
                       f"nulls in {bad}" if bad else f"columns {columns} clean")


def check_unique(df: pd.DataFrame, table: str, column: str,
                 severity=Severity.CRITICAL) -> CheckResult:
    dupes = int(df[column].duplicated().sum())
    return CheckResult(table, f"unique_{column}", dupes == 0, severity,
                       f"{dupes} duplicates" if dupes else "")


def check_positive(df: pd.DataFrame, table: str, column: str,
                   severity=Severity.CRITICAL) -> CheckResult:
    bad = int((df[column] <= 0).sum())
    return CheckResult(table, f"positive_{column}", bad == 0, severity,
                       f"{bad} non-positive values" if bad else "")


def check_referential_integrity(fact: pd.DataFrame, dim: pd.DataFrame,
                                fact_table: str, key: str,
                                severity=Severity.WARNING) -> CheckResult:
    fact_keys = set(fact[key].dropna().unique())
    dim_keys = set(dim[key].unique())
    orphans = fact_keys - dim_keys
    return CheckResult(fact_table, f"ref_integrity_{key}", not orphans, severity,
                       f"{len(orphans)} orphan keys" if orphans else "")


def check_values_in_set(df: pd.DataFrame, table: str, column: str,
                        allowed: set, severity=Severity.WARNING) -> CheckResult:
    actual = set(df[column].dropna().unique())
    unexpected = actual - allowed
    return CheckResult(table, f"allowed_values_{column}", not unexpected, severity,
                       f"unexpected: {unexpected}" if unexpected else "")


# ------------------------------------------------------------------- suite --

def run_quality_suite(tables: dict[str, pd.DataFrame]) -> QualityReport:
    """Run the full expectation suite against the modeled star schema."""
    report = QualityReport()
    dim_c, dim_p = tables["dim_customer"], tables["dim_product"]
    fact_o, fact_e = tables["fact_orders"], tables["fact_web_events"]

    for name, df in tables.items():
        report.add(check_not_empty(df, name))

    report.add(check_unique(dim_c, "dim_customer", "customer_key"))
    report.add(check_unique(dim_p, "dim_product", "product_key"))
    report.add(check_unique(fact_o, "fact_orders", "order_item_id"))
    report.add(check_unique(fact_e, "fact_web_events", "event_id"))

    report.add(check_no_nulls(fact_o, "fact_orders",
                              ["customer_key", "product_key", "line_amount"]))
    report.add(check_positive(fact_o, "fact_orders", "quantity"))
    report.add(check_positive(fact_o, "fact_orders", "line_amount"))

    report.add(check_referential_integrity(fact_o, dim_c, "fact_orders", "customer_key"))
    report.add(check_referential_integrity(fact_o, dim_p, "fact_orders", "product_key"))

    report.add(check_values_in_set(
        fact_o, "fact_orders", "status",
        {"completed", "shipped", "cancelled", "returned", "pending"}))

    logger.info("Quality suite: %s", report.summary())
    return report
