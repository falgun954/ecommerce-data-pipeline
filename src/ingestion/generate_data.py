"""
Synthetic e-commerce data generator.

Simulates raw source data as it would arrive from upstream systems:
- customers (CRM export, CSV)
- products (catalog dump, CSV)
- orders (transactional DB extract, CSV)
- order_items (transactional DB extract, CSV)
- web_events (clickstream, newline-delimited JSON)

Intentionally injects real-world messiness (nulls, duplicates, bad types,
inconsistent casing) so the transformation layer has something to clean.
"""

from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"

FIRST_NAMES = ["Aisha", "Ben", "Chen", "Diana", "Elias", "Fatima", "Grace",
               "Hiro", "Ines", "Jamal", "Kira", "Liam", "Maya", "Noah",
               "Omar", "Priya", "Quinn", "Rosa", "Sam", "Tara"]
LAST_NAMES = ["Ali", "Brown", "Costa", "Diaz", "Evans", "Fischer", "Garcia",
              "Huang", "Ivanov", "Jones", "Khan", "Lee", "Mori", "Nguyen",
              "Okafor", "Patel", "Quintero", "Rossi", "Singh", "Tanaka"]
COUNTRIES = ["US", "GB", "DE", "IN", "BR", "JP", "CA", "AU", "FR", "NG"]
CATEGORIES = {
    "Electronics": ["Wireless Earbuds", "Smart Watch", "USB-C Hub", "Webcam"],
    "Home": ["Coffee Grinder", "Desk Lamp", "Throw Blanket", "Air Purifier"],
    "Fitness": ["Yoga Mat", "Resistance Bands", "Foam Roller", "Water Bottle"],
    "Books": ["Data Pipelines 101", "SQL Deep Dive", "Python Cookbook"],
}
EVENT_TYPES = ["page_view", "add_to_cart", "checkout_start", "purchase", "search"]
ORDER_STATUSES = ["completed", "completed", "completed", "shipped", "cancelled", "returned"]


def _maybe_dirty(value, dirty_rate: float = 0.03, dirty_value=None):
    """Randomly replace a value to simulate messy source data."""
    return dirty_value if random.random() < dirty_rate else value


def generate_customers(n: int) -> pd.DataFrame:
    rows = []
    start = datetime(2023, 1, 1)
    for i in range(1, n + 1):
        first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
        email = f"{first}.{last}{i}@example.com".lower()
        rows.append({
            "customer_id": i,
            # messy casing on purpose
            "first_name": _maybe_dirty(first, 0.05, first.upper()),
            "last_name": last,
            "email": _maybe_dirty(email, 0.02, None),        # some null emails
            "country": _maybe_dirty(random.choice(COUNTRIES), 0.03, "unknown"),
            "signup_date": (start + timedelta(days=random.randint(0, 700))).date().isoformat(),
        })
    df = pd.DataFrame(rows)
    # inject duplicate rows to test dedup logic
    dupes = df.sample(max(1, n // 50), random_state=42)
    return pd.concat([df, dupes], ignore_index=True)


def generate_products() -> pd.DataFrame:
    rows, pid = [], 1
    for category, names in CATEGORIES.items():
        for name in names:
            rows.append({
                "product_id": pid,
                "product_name": name,
                "category": category,
                # price as string with occasional currency symbol -> type cleaning needed
                "unit_price": _maybe_dirty(f"{random.uniform(8, 250):.2f}", 0.1,
                                           f"${random.uniform(8, 250):.2f}"),
                "is_active": random.choice([True, True, True, False]),
            })
            pid += 1
    return pd.DataFrame(rows)


def generate_orders(n_orders: int, n_customers: int, products: pd.DataFrame):
    orders, items = [], []
    start = datetime(2024, 1, 1)
    for oid in range(1, n_orders + 1):
        order_ts = start + timedelta(minutes=random.randint(0, 60 * 24 * 540))
        orders.append({
            "order_id": oid,
            "customer_id": random.randint(1, n_customers),
            "order_ts": order_ts.isoformat(),
            "status": random.choice(ORDER_STATUSES),
            "currency": "USD",
        })
        for _ in range(random.randint(1, 4)):
            product = products.sample(1).iloc[0]
            items.append({
                "order_item_id": str(uuid.uuid4()),
                "order_id": oid,
                "product_id": int(product["product_id"]),
                "quantity": _maybe_dirty(random.randint(1, 5), 0.02, -1),  # bad qty
                "unit_price": float(str(product["unit_price"]).lstrip("$")),
            })
    return pd.DataFrame(orders), pd.DataFrame(items)


def generate_web_events(n: int, n_customers: int, out_path: Path) -> None:
    start = datetime(2024, 1, 1)
    with out_path.open("w") as f:
        for _ in range(n):
            event = {
                "event_id": str(uuid.uuid4()),
                "customer_id": random.choice([random.randint(1, n_customers), None]),
                "event_type": random.choice(EVENT_TYPES),
                "event_ts": (start + timedelta(seconds=random.randint(0, 86400 * 540))).isoformat(),
                "session_id": str(uuid.uuid4())[:8],
                "device": random.choice(["mobile", "desktop", "tablet"]),
            }
            f.write(json.dumps(event) + "\n")


def main(n_customers: int, n_orders: int, n_events: int, seed: int) -> None:
    random.seed(seed)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    customers = generate_customers(n_customers)
    products = generate_products()
    orders, items = generate_orders(n_orders, n_customers, products)

    customers.to_csv(RAW_DIR / "customers.csv", index=False)
    products.to_csv(RAW_DIR / "products.csv", index=False)
    orders.to_csv(RAW_DIR / "orders.csv", index=False)
    items.to_csv(RAW_DIR / "order_items.csv", index=False)
    generate_web_events(n_events, n_customers, RAW_DIR / "web_events.jsonl")

    print(f"Generated: {len(customers)} customers, {len(products)} products, "
          f"{len(orders)} orders, {len(items)} order items, {n_events} web events")
    print(f"Output dir: {RAW_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic raw data")
    parser.add_argument("--customers", type=int, default=500)
    parser.add_argument("--orders", type=int, default=2000)
    parser.add_argument("--events", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    main(args.customers, args.orders, args.events, args.seed)
