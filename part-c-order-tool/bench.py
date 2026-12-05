#!/usr/bin/env python3
"""Measure SQLite search cost on 100,000 orders.

The Part C README has to answer "what happens at 1 lakh orders?" with numbers,
not opinions. This script builds a throwaway database with the *same* schema the
app runs (it executes src/main/resources/schema.sql, not a copy), then times each
real query twice:

  * as the app runs it, using the indexes;
  * with ``NOT INDEXED``, which forces the same query to scan the table.

Same connection, same data, same result rows - only the access path changes. The
result rows are compared, so a "fast" plan that returns different data fails the
bench instead of being reported.

Standard library only. The output is ASCII so it survives a cp1252 console.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "src" / "main" / "resources" / "schema.sql"
DB_PATH = ROOT / "data" / "bench.db"

DEFAULT_ORDERS = 100_000
CUSTOMERS = 40_000
SEED = 20261205
ANCHOR = datetime(2026, 12, 5, 0, 0, 0)
WINDOW_DAYS = 180
STALE_DAYS = 7
TIMESTAMP = "%Y-%m-%dT%H:%M:%S"

COURIERS = (
    ("Delhivery", "DL"),
    ("BlueDart", "BD"),
    ("Ekart", "EK"),
    ("Shadowfax", "SF"),
    ("DTDC", "DT"),
)

PRICES = {
    "Cold Brew 6-pack": 540,
    "Beans 250g": 399,
    "Instant Coffee": 249,
    "Cold Brew 1L": 320,
    "Hazelnut Cold Brew": 560,
}

NAMES = (
    "Asha R", "Rohit K", "Meera S", "Imran S", "Nisha P", "Karthik V",
    "Pallavi P", "Yash L", "Aman K", "Jyoti K", "Nandini G", "Kunal D",
    "Sneha M", "Vikram J", "Priya N", "Arjun T", "Divya B", "Rahul C",
)

PINCODES = (
    "560034", "400050", "110017", "600001", "482001", "500081", "700019",
    "411001", "380015", "201301", "122001", "160017", "641001", "682016",
)

STATUSES = ("delivered", "shipped", "packed", "returned")
STATUS_WEIGHTS = (49.8, 29.3, 15.5, 5.4)


class Bench(NamedTuple):
    name: str
    sql: str
    params: tuple
    indexed_runs: int
    scan_runs: int


def build_rows(count: int, rng: random.Random) -> list[tuple]:
    """Generate realistic order rows: repeat customers, tracking only when shipped."""
    rows: list[tuple] = []
    products = list(PRICES)

    for i in range(count):
        customer = rng.randrange(CUSTOMERS)
        phone = f"9{customer:09d}"
        name = rng.choice(NAMES)
        created = ANCHOR - timedelta(minutes=rng.randrange(WINDOW_DAYS * 24 * 60))
        status = rng.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]

        if status == "packed":
            courier, awb = None, None
        else:
            courier, code = rng.choice(COURIERS)
            awb = f"{code}{i:06d}"

        chosen = rng.sample(products, k=rng.randint(1, 3))
        quantities = [rng.randint(1, 3) for _ in chosen]
        items = ", ".join(f"{product} x{qty}" for product, qty in zip(chosen, quantities))
        total = sum(PRICES[product] * qty for product, qty in zip(chosen, quantities))

        rows.append((
            f"DB{100_000 + i}",
            phone,
            name,
            created.strftime(TIMESTAMP),
            status,
            courier,
            awb,
            rng.choice(PINCODES),
            items,
            total,
        ))
    return rows


def explain(conn: sqlite3.Connection, sql: str, params: tuple) -> str:
    return " | ".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params))


def time_query(
    conn: sqlite3.Connection, sql: str, params: tuple, runs: int
) -> tuple[float, list[tuple]]:
    """Median milliseconds over `runs`, including fetchall() like the endpoint."""
    conn.execute(sql, params).fetchall()  # warm the page cache
    samples: list[float] = []
    rows: list[tuple] = []
    for _ in range(runs):
        started = time.perf_counter_ns()
        rows = conn.execute(sql, params).fetchall()
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return statistics.median(samples), rows


def pick_params(conn: sqlite3.Connection) -> tuple[str, str, str, str]:
    """One representative value per lookup, taken from the generated data."""
    phone = conn.execute(
        "SELECT customer_phone FROM orders GROUP BY customer_phone"
        " HAVING COUNT(*) = 4 LIMIT 1"
    ).fetchone()
    if phone is None:
        phone = conn.execute("SELECT customer_phone FROM orders LIMIT 1").fetchone()
    order_id = conn.execute("SELECT order_id FROM orders LIMIT 1").fetchone()[0]
    awb = conn.execute(
        "SELECT awb FROM orders WHERE awb IS NOT NULL LIMIT 1"
    ).fetchone()[0]
    cutoff = (ANCHOR - timedelta(days=STALE_DAYS)).strftime(TIMESTAMP)
    return phone[0], order_id.lower(), awb.lower(), cutoff


def main() -> int:
    parser = argparse.ArgumentParser(description="SQLite search bench for Part C.")
    parser.add_argument(
        "--orders", type=int, default=DEFAULT_ORDERS, help="rows to generate (default 100000)"
    )
    args = parser.parse_args()
    if args.orders < 100:
        parser.error("--orders must be at least 100")

    rng = random.Random(SEED)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    DB_PATH.unlink(missing_ok=True)

    conn = sqlite3.connect(DB_PATH)
    build_started = time.perf_counter()
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    rows = build_rows(args.orders, rng)
    conn.executemany(
        "INSERT INTO orders (order_id, customer_phone, customer_name, created_at,"
        " status, courier, awb, pincode, items, total) VALUES (?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()
    build_seconds = time.perf_counter() - build_started

    page_count = conn.execute("PRAGMA page_count").fetchone()[0]
    page_size = conn.execute("PRAGMA page_size").fetchone()[0]
    indexes = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'index'"
        " AND name NOT LIKE 'sqlite_%'"
    ).fetchone()[0]

    phone, order_id, awb, cutoff = pick_params(conn)

    columns = (
        "SELECT order_id, customer_phone, customer_name, created_at, status,"
        " courier, awb, pincode, items, total FROM orders"
    )

    benches = [
        Bench(
            "phone -> all orders (newest first)",
            columns + " WHERE customer_phone = ? ORDER BY created_at DESC, order_id DESC",
            (phone,),
            200,
            10,
        ),
        Bench(
            "order ID (case-insensitive)",
            columns + " WHERE order_id = ? COLLATE NOCASE",
            (order_id,),
            200,
            10,
        ),
        Bench(
            "AWB (case-insensitive)",
            columns + " WHERE awb = ? COLLATE NOCASE",
            (awb,),
            200,
            10,
        ),
        Bench(
            "stale shipped flag -> rows",
            columns + " WHERE status = 'shipped' AND created_at < ?"
            " ORDER BY created_at ASC, order_id ASC",
            (cutoff,),
            100,
            10,
        ),
        Bench(
            "stale shipped flag -> count only",
            "SELECT COUNT(*) FROM orders WHERE status = 'shipped' AND created_at < ?",
            (cutoff,),
            100,
            10,
        ),
    ]

    print("Daily Brew Part C - SQLite search bench")
    print(f"orders: {args.orders:,}   customers: {CUSTOMERS:,}   seed: {SEED}")
    print(f"schema: {SCHEMA.relative_to(ROOT).as_posix()} (the file the app runs)")
    print(f"db:     {DB_PATH.relative_to(ROOT).as_posix()} "
          f"({page_count * page_size / 1_048_576:.1f} MB, {indexes} indexes)")
    print(f"build:  {build_seconds:.2f} s (schema + {args.orders:,} inserts)")
    print(f"sqlite: {sqlite3.sqlite_version}   python: {sys.version.split()[0]}")
    print()

    results = []
    for number, bench in enumerate(benches, start=1):
        scan_sql = bench.sql.replace("FROM orders", "FROM orders NOT INDEXED", 1)

        indexed_plan = explain(conn, bench.sql, bench.params)
        scan_plan = explain(conn, scan_sql, bench.params)

        indexed_ms, indexed_rows = time_query(
            conn, bench.sql, bench.params, bench.indexed_runs
        )
        scan_ms, scan_rows = time_query(
            conn, scan_sql, bench.params, bench.scan_runs
        )

        if indexed_rows != scan_rows:
            print(f"FAIL: {bench.name} returned different rows with and without the index")
            return 1

        speedup = scan_ms / indexed_ms if indexed_ms else float("inf")
        results.append((bench.name, indexed_ms, scan_ms, speedup, len(indexed_rows)))

        print(f"{number}. {bench.name}  ({len(indexed_rows)} rows)")
        print(f"   indexed : {indexed_plan}")
        print(f"             {indexed_ms:8.3f} ms  median of {bench.indexed_runs} runs")
        print(f"   scan    : {scan_plan}")
        print(f"             {scan_ms:8.3f} ms  median of {bench.scan_runs} runs")
        print(f"   speedup : {speedup:.1f}x")
        print()

    print("Summary")
    print(f"{'query':38} {'indexed':>11} {'full scan':>12} {'speedup':>9}")
    for name, indexed_ms, scan_ms, speedup, _ in results:
        print(f"{name:38} {indexed_ms:9.3f}ms {scan_ms:10.3f}ms {speedup:8.1f}x")

    print()
    print("Indexed and full-scan results matched on every query.")
    print("Timings include fetchall(), which is the work the API endpoint does.")
    print()
    print("Note: the stale-flag row query returns every match (tens of thousands at")
    print("this size). A sequential scan beats the index there because each match is")
    print("a random table lookup; the count-only form is what the index accelerates.")
    print("At this size the fix is pagination, not another index.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
