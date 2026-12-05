"""Grow the assignment's sample data into a realistic Part C dataset.

Deterministic on purpose: the flags, the ticket queue and every number in the
README have to be reproducible, so this uses a fixed seed and a fixed anchor
date instead of "today". Running it again rewrites the two generated CSVs; it
never appends, so the output cannot drift.
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# Data is a snapshot taken on this date. Flags are still computed against the
# real clock at request time; this only fixes the generated rows.
ANCHOR = datetime(2026, 12, 5, 0, 0, 0)
RANDOM_SEED = 20261205

ORDER_COUNT = 1000
CUSTOMER_COUNT = 720
WINDOW_DAYS = 75

# The four given orders end at DB10234.
GENERATED_ID_START = 10235

# Guaranteed flag instances. Without these the flag lists would be whatever
# chance produced, and the demo would be at the mercy of the seed.
STALE_SHIPPED_COUNT = 22
STUCK_PACKED_COUNT = 4

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
GIVEN_DIR = DATA_DIR / "given"

ORDER_COLUMNS = (
    "order_id",
    "customer_phone",
    "customer_name",
    "created_at",
    "status",
    "courier",
    "awb",
    "pincode",
    "items",
    "total",
)
TICKET_COLUMNS = (
    "ticket_id",
    "customer_phone",
    "created_at",
    "channel",
    "message",
    "status",
)

TIMESTAMP = "%Y-%m-%dT%H:%M:%S"

CHANNELS = ("whatsapp", "email", "instagram", "chat")

PRODUCTS = (
    ("Cold Brew 6-pack", 540),
    ("Beans 250g", 399),
    ("Instant Coffee", 249),
)

COURIERS = (
    ("Delhivery", "DL"),
    ("BlueDart", "BD"),
    ("Ekart", "EK"),
    ("XpressBees", "XB"),
    ("Shadowfax", "SF"),
    ("DTDC", "DT"),
)

FIRST_NAMES = (
    "Asha", "Rohit", "Meera", "Vikram", "Sneha", "Arjun", "Priya", "Karthik",
    "Divya", "Rahul", "Ananya", "Nikhil", "Pooja", "Siddharth", "Kavya",
    "Aditya", "Neha", "Manish", "Ishita", "Ravi", "Tanya", "Harsh", "Shreya",
    "Varun", "Anjali", "Deepak", "Ritu", "Aman", "Lakshmi", "Gaurav",
    "Nandini", "Sameer", "Preeti", "Tarun", "Swati", "Vivek", "Aarti",
    "Rajesh", "Bhavna", "Kunal", "Megha", "Suresh", "Pallavi", "Yash",
    "Kritika", "Naveen", "Jyoti", "Abhishek", "Rupali", "Sandeep",
)

LAST_INITIALS = tuple("ABCDEFGHJKLMNPRSTV")

PINCODES = (
    "110017", "110001", "400050", "400001", "560034", "560001", "700001",
    "600001", "500081", "411001", "380015", "302001", "226001", "160017",
    "208001", "440001", "141001", "500034", "201301", "122001", "682001",
    "751001", "781001", "360001", "248001", "452001", "482001",
)

OPEN_MESSAGES = (
    "where is my order??",
    "Order still not delivered, it has been over a week",
    "AWB number shows no tracking updates at all",
    "App says delivered but nothing arrived at my flat",
    "mera order kahan hai? 5 din ho gaye",
    "Courier says address not found, please check the pincode",
    "I want a refund, the coffee never arrived",
    "Can you tell me when my order will reach Pune?",
    "Order is packed since last week, please ship it",
    "paise wapas chahiye, order nahi aaya",
    "Only 1 bottle came in the 6-pack, order says delivered",
    "Need this before Saturday, is that possible?",
)

CLOSED_MESSAGES = (
    "Thanks, got it",
    "Resolved on call",
    "Please ignore, my neighbour had it",
    "Refund received, thank you",
    "Wrong pincode, corrected now",
)


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read one of the assignment's given files without touching it."""
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_dataset(
    path: Path, given_path: Path, columns: tuple[str, ...], rows: list[dict]
) -> None:
    """Write the given file's bytes first, then the generated rows.

    Copying the given bytes instead of re-serialising them keeps the assignment's
    four orders and two tickets byte-identical in the output, which is what
    `validate.py` then proves. A round-trip through csv.writer would quietly drop
    their quoting.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    given_bytes = given_path.read_bytes()
    if not given_bytes.endswith(b"\n"):
        given_bytes += b"\n"
    path.write_bytes(given_bytes)

    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writerows(rows)


def _build_customers(rng: random.Random, count: int) -> list[tuple[str, str]]:
    """Create a customer pool that already contains the three given customers."""
    customers = [
        ("9876500011", "Asha R"),
        ("9876500022", "Rohit K"),
        ("9876500033", "Meera S"),
    ]
    taken = {phone for phone, _ in customers}
    while len(customers) < count:
        phone = str(rng.randint(6000000000, 9999999999))
        if phone in taken:
            continue
        taken.add(phone)
        customers.append((phone, f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"))
    return customers


def _status_for_age(rng: random.Random, age_days: int) -> str:
    """Keep status plausible for the order's age.

    A 60-day-old order that is still "packed" would be a data bug, not a
    support case, and it would make the flags meaningless.
    """
    if age_days <= 1:
        return rng.choices(("packed", "shipped"), weights=(70, 30))[0]
    if age_days <= 3:
        return rng.choices(("shipped", "packed", "delivered"), weights=(55, 15, 30))[0]
    if age_days <= 10:
        return rng.choices(("delivered", "shipped", "returned"), weights=(70, 25, 5))[0]
    return rng.choices(("delivered", "returned", "shipped"), weights=(78, 12, 10))[0]


def _items(rng: random.Random) -> tuple[str, int]:
    """Return the items cell and a total that matches the published prices."""
    line_count = rng.choices((1, 2, 3), weights=(60, 30, 10))[0]
    parts: list[str] = []
    total = 0
    for name, price in rng.sample(PRODUCTS, line_count):
        quantity = rng.choices((1, 2, 3), weights=(65, 25, 10))[0]
        parts.append(f"{name} x{quantity}")
        total += price * quantity
    return ", ".join(parts), total


def _build_orders(
    rng: random.Random, customers: list[tuple[str, str]], count: int
) -> list[dict]:
    # Repeat customers are the point: the search has to show several orders for
    # one phone, newest first. A lognormal weight gives a realistic long tail.
    weights = [rng.lognormvariate(0.0, 0.7) for _ in customers]

    rows: list[dict] = []
    for _ in range(count):
        phone, name = rng.choices(customers, weights=weights, k=1)[0]
        age_days = rng.choices(
            (0, 1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60, 74),
            weights=(6, 9, 9, 9, 8, 8, 7, 7, 6, 5, 4, 3, 2),
        )[0]
        created = ANCHOR - timedelta(
            days=age_days, hours=rng.randint(0, 23), minutes=rng.randint(0, 59)
        )
        rows.append(
            {
                "customer_phone": phone,
                "customer_name": name,
                "created_at": created,
                "status": _status_for_age(rng, age_days),
            }
        )

    # Guarantee the "shipped more than 7 days ago, still not delivered" flag.
    stale = rng.sample(range(len(rows)), STALE_SHIPPED_COUNT)
    for index in stale:
        rows[index]["status"] = "shipped"
        rows[index]["created_at"] = ANCHOR - timedelta(
            days=rng.randint(8, 30),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )

    # A handful of orders genuinely stuck in "packed" for over a week. The given
    # DB10233 is one of these, so the generated data matches that reality.
    stale_indices = set(stale)
    remaining = [index for index in range(len(rows)) if index not in stale_indices]
    for index in rng.sample(remaining, STUCK_PACKED_COUNT):
        rows[index]["status"] = "packed"
        rows[index]["created_at"] = ANCHOR - timedelta(
            days=rng.randint(6, 14), hours=rng.randint(0, 23)
        )

    rows.sort(key=lambda row: row["created_at"])

    used_awb: set[str] = set()
    for offset, row in enumerate(rows):
        status = row["status"]
        row["order_id"] = f"DB{GENERATED_ID_START + offset}"
        row["created_at"] = row["created_at"].strftime(TIMESTAMP)
        row["pincode"] = rng.choice(PINCODES)
        row["items"], row["total"] = _items(rng)

        if status == "packed":
            row["courier"] = ""
            row["awb"] = ""
            continue

        courier, prefix = rng.choice(COURIERS)
        while True:
            awb = f"{prefix}{rng.randint(100000, 999999)}"
            if awb not in used_awb:
                used_awb.add(awb)
                break
        row["courier"] = courier
        row["awb"] = awb

    return rows


def _build_tickets(rng: random.Random, orders: list[dict]) -> list[dict]:
    latest_order: dict[str, datetime] = {}
    for order in orders:
        phone = order["customer_phone"]
        created = datetime.strptime(order["created_at"], TIMESTAMP)
        if phone not in latest_order or created > latest_order[phone]:
            latest_order[phone] = created

    # Only ask customers whose latest order is already a couple of days old, so
    # a ticket never looks older than the order it is complaining about.
    cutoff = ANCHOR - timedelta(days=2)
    phones = sorted(phone for phone, when in latest_order.items() if when <= cutoff)

    tickets: list[dict] = []

    # Asha already has one open ticket in the given data; one more puts her over
    # the "more than one open ticket" line, so the flag is visible on day one.
    multi: list[tuple[str, int]] = [("9876500011", 1)]
    others = [phone for phone in phones if phone != "9876500011"]
    picked = rng.sample(others, 5)
    multi.extend((phone, 2) for phone in picked[:4])
    multi.append((picked[4], 3))

    busy = {phone for phone, _ in multi}
    singles = rng.sample([phone for phone in phones if phone not in busy], 6)

    plan: list[tuple[str, str]] = []
    for phone, count in multi:
        plan.extend((phone, "open") for _ in range(count))
    plan.extend((phone, "open") for phone in singles)
    plan.extend((phone, "closed") for phone in rng.sample(phones, 8))

    next_id = 503
    for phone, status in plan:
        created = latest_order[phone] + timedelta(hours=rng.randint(2, 120))
        created = min(created, ANCHOR - timedelta(minutes=rng.randint(5, 120)))
        tickets.append(
            {
                "ticket_id": f"T{next_id}",
                "customer_phone": phone,
                "created_at": created.strftime(TIMESTAMP),
                "channel": rng.choice(CHANNELS),
                "message": rng.choice(
                    OPEN_MESSAGES if status == "open" else CLOSED_MESSAGES
                ),
                "status": status,
            }
        )
        next_id += 1

    tickets.sort(key=lambda row: (row["created_at"], row["ticket_id"]))
    return tickets


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the Part C dataset.")
    parser.add_argument(
        "--orders", type=int, default=ORDER_COUNT, help="total order rows (given + generated)"
    )
    parser.add_argument(
        "--customers", type=int, default=CUSTOMER_COUNT, help="size of the customer pool"
    )
    parser.add_argument(
        "--out", type=Path, default=DATA_DIR, help="directory for the generated CSVs"
    )
    args = parser.parse_args()

    given_orders = _read_csv(GIVEN_DIR / "orders.csv")
    given_tickets = _read_csv(GIVEN_DIR / "tickets.csv")

    generated = args.orders - len(given_orders)
    if generated < STALE_SHIPPED_COUNT + STUCK_PACKED_COUNT + 1:
        raise SystemExit("--orders is too small to hold the guaranteed flag cases")

    rng = random.Random(RANDOM_SEED)
    customers = _build_customers(rng, args.customers)
    generated_orders = _build_orders(rng, customers, generated)

    # Given rows stay first and untouched; generated rows follow, oldest first.
    all_orders = [dict(row) for row in given_orders] + generated_orders
    generated_tickets = _build_tickets(rng, all_orders)
    tickets = [dict(row) for row in given_tickets] + generated_tickets

    _write_dataset(
        args.out / "orders.csv", GIVEN_DIR / "orders.csv", ORDER_COLUMNS, generated_orders
    )
    _write_dataset(
        args.out / "tickets.csv", GIVEN_DIR / "tickets.csv", TICKET_COLUMNS, generated_tickets
    )

    stale = sum(
        1
        for row in all_orders
        if row["status"] == "shipped"
        and (ANCHOR - datetime.strptime(row["created_at"], TIMESTAMP)).days > 7
    )
    open_counts: dict[str, int] = {}
    for row in tickets:
        if row["status"] == "open":
            open_counts[row["customer_phone"]] = open_counts.get(row["customer_phone"], 0) + 1

    print(f"orders  : {len(all_orders)} -> {args.out / 'orders.csv'}")
    print(f"tickets : {len(tickets)} -> {args.out / 'tickets.csv'}")
    print(f"customers: {len({row['customer_phone'] for row in all_orders})}")
    print(f"open tickets: {sum(1 for row in tickets if row['status'] == 'open')}")
    print(f"flag: shipped >7 days and not delivered: {stale}")
    print(f"flag: customers with >1 open ticket: {sum(1 for n in open_counts.values() if n > 1)}")


if __name__ == "__main__":
    main()
