"""Check that the generated Part C data is actually sane.

The tool is only as honest as its data: a wrong `total`, a shipped order with
no AWB or a missing flag case would quietly produce a wrong suggested reply.
Every check below fails loudly instead of printing a warning, so this can be
used as a gate before the app runs.

Exit code 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ANCHOR = datetime(2026, 12, 5, 0, 0, 0)
TIMESTAMP = "%Y-%m-%dT%H:%M:%S"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
GIVEN_DIR = DATA_DIR / "given"

STATUSES = {"packed", "shipped", "delivered", "returned"}
CHANNELS = {"whatsapp", "email", "instagram", "chat"}
TICKET_STATUSES = {"open", "closed"}

PRODUCT_PRICES = {
    "Cold Brew 6-pack": 540,
    "Beans 250g": 399,
    "Instant Coffee": 249,
}

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
PINCODE_RE = re.compile(r"^\d{6}$")
AWB_RE = re.compile(r"^[A-Z]{2}\d{6}$")
ITEM_RE = re.compile(r"^(?P<name>.+) x(?P<qty>\d+)$")

STALE_DAYS = 7


class Checker:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def check(self, ok: bool, message: str) -> None:
        if not ok:
            self.failures.append(message)

    def report(self) -> int:
        if not self.failures:
            print("all checks passed")
            return 0
        print(f"{len(self.failures)} check(s) failed:", file=sys.stderr)
        for failure in self.failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _parse_items(cell: str) -> list[tuple[str, int]]:
    return [
        (match.group("name"), int(match.group("qty")))
        for match in (ITEM_RE.match(part.strip()) for part in cell.split(","))
        if match
    ]


def _check_orders(rows: list[dict[str, str]], checker: Checker, expected: int) -> None:
    checker.check(len(rows) == expected, f"expected {expected} orders, found {len(rows)}")

    ids = [row["order_id"] for row in rows]
    checker.check(len(set(ids)) == len(ids), "duplicate order_id values")

    awbs = [row["awb"] for row in rows if row["awb"]]
    checker.check(len(set(awbs)) == len(awbs), "duplicate AWB values")

    for row in rows:
        order_id = row["order_id"]
        if row["status"] not in STATUSES:
            checker.check(False, f"{order_id}: unknown status {row['status']!r}")
        if not PHONE_RE.match(row["customer_phone"]):
            checker.check(False, f"{order_id}: phone {row['customer_phone']!r} is not 10 digits")
        if not PINCODE_RE.match(row["pincode"]):
            checker.check(False, f"{order_id}: pincode {row['pincode']!r} is not 6 digits")
        if not row["customer_name"].strip():
            checker.check(False, f"{order_id}: empty customer_name")

        try:
            created = datetime.strptime(row["created_at"], TIMESTAMP)
        except ValueError:
            checker.check(False, f"{order_id}: created_at {row['created_at']!r} is not ISO")
            continue
        if created > ANCHOR + timedelta(days=1):
            checker.check(False, f"{order_id}: created_at is in the future")
        if created < ANCHOR - timedelta(days=120):
            checker.check(False, f"{order_id}: created_at is older than the window")

        parsed = _parse_items(row["items"])
        if not parsed:
            checker.check(False, f"{order_id}: items cell {row['items']!r} does not parse")
            continue
        unknown = [name for name, _ in parsed if name not in PRODUCT_PRICES]
        if unknown:
            checker.check(False, f"{order_id}: unknown product(s) {unknown}")
            continue
        expected_total = sum(PRODUCT_PRICES[name] * qty for name, qty in parsed)
        if int(row["total"]) != expected_total:
            checker.check(
                False,
                f"{order_id}: total {row['total']} != items {expected_total}",
            )

        if row["status"] == "packed":
            if row["courier"] or row["awb"]:
                checker.check(False, f"{order_id}: packed order has a courier or AWB")
        else:
            if not row["courier"]:
                checker.check(False, f"{order_id}: {row['status']} order has no courier")
            if not AWB_RE.match(row["awb"]):
                checker.check(False, f"{order_id}: bad AWB {row['awb']!r}")


def _check_given_bytes(path: Path, given_path: Path, checker: Checker) -> None:
    """The assignment's rows must sit at the top of the file, byte for byte."""
    checker.check(
        path.read_bytes().startswith(given_path.read_bytes()),
        f"{path.name}: the given rows are no longer byte-identical at the top",
    )


def _check_tickets(
    tickets: list[dict[str, str]],
    orders: list[dict[str, str]],
    checker: Checker,
) -> None:
    order_phones = {row["customer_phone"] for row in orders}
    ids = [row["ticket_id"] for row in tickets]
    checker.check(len(set(ids)) == len(ids), "duplicate ticket_id values")

    for row in tickets:
        ticket_id = row["ticket_id"]
        if row["status"] not in TICKET_STATUSES:
            checker.check(False, f"{ticket_id}: unknown status {row['status']!r}")
        if row["channel"] not in CHANNELS:
            checker.check(False, f"{ticket_id}: unknown channel {row['channel']!r}")
        if row["customer_phone"] not in order_phones:
            checker.check(
                False,
                f"{ticket_id}: phone {row['customer_phone']} has no order to look up",
            )
        if not row["message"].strip():
            checker.check(False, f"{ticket_id}: empty message")

    given_ids = {row["ticket_id"] for row in _read_csv(GIVEN_DIR / "tickets.csv")}
    checker.check(given_ids <= set(ids), "given tickets are missing from the output")


def _check_flags(
    orders: list[dict[str, str]],
    tickets: list[dict[str, str]],
    checker: Checker,
) -> tuple[int, int]:
    stale = [
        row
        for row in orders
        if row["status"] == "shipped"
        # Compare durations, not truncated days: `.days > 7` would demand 8 full
        # days and disagree with the app, which flags anything older than exactly
        # 7 days. Keep this rule identical to ShipmentAge.cutoff().
        and ANCHOR - datetime.strptime(row["created_at"], TIMESTAMP) > timedelta(days=STALE_DAYS)
    ]
    open_counts = Counter(row["customer_phone"] for row in tickets if row["status"] == "open")
    multi = [phone for phone, count in open_counts.items() if count > 1]

    checker.check(len(stale) > 0, "flag 1 has no data: no shipped order older than 7 days")
    checker.check(len(multi) > 0, "flag 2 has no data: no customer with more than 1 open ticket")
    return len(stale), len(multi)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate the Part C dataset.")
    parser.add_argument("--orders", type=int, default=1000, help="expected order rows")
    parser.add_argument("--data", type=Path, default=DATA_DIR, help="directory holding the CSVs")
    args = parser.parse_args()

    checker = Checker()
    orders_path = args.data / "orders.csv"
    tickets_path = args.data / "tickets.csv"

    if not orders_path.exists() or not tickets_path.exists():
        print("run `python seed.py` first", file=sys.stderr)
        raise SystemExit(1)

    orders = _read_csv(orders_path)
    tickets = _read_csv(tickets_path)

    _check_orders(orders, checker, args.orders)
    _check_given_bytes(orders_path, GIVEN_DIR / "orders.csv", checker)
    _check_given_bytes(tickets_path, GIVEN_DIR / "tickets.csv", checker)
    _check_tickets(tickets, orders, checker)
    stale, multi = _check_flags(orders, tickets, checker)

    status_counts = Counter(row["status"] for row in orders)
    customer_count = len({row["customer_phone"] for row in orders})
    print(f"orders            : {len(orders)}")
    print(f"tickets           : {len(tickets)}")
    print(f"distinct customers: {customer_count}")
    print("status mix        : " + ", ".join(f"{k}={v}" for k, v in sorted(status_counts.items())))
    print(f"flag shipped >7d  : {stale}")
    print(f"flag >1 open tkt  : {multi}")
    raise SystemExit(checker.report())


if __name__ == "__main__":
    main()
