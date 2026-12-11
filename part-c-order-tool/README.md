# Daily Brew — Order Tool (Part C)

The internal "Where is my order?" tool for the Daily Brew support team.

A support agent pastes whatever the customer sent — a phone number, an order ID
or an AWB — and gets that customer's whole order history, newest first. The open
ticket queue shows each ticket next to the customer's latest order and a draft
reply that can be edited and copied. Two flags sit above the queue: orders that
were shipped more than 7 days ago and still are not delivered, and customers with
more than one open ticket.

**Stack:** Java 21, Spring Boot 3.5, SQLite, `JdbcTemplate`, one static
HTML/CSS/JS page. No Postgres, no Docker, no React, no npm, no build step.

---

## Run it

Needs **Java 21** (`java -version`) and **Python 3.10+** for the data scripts.
Maven does not need to be installed: the wrapper is committed and downloads
Maven 3.10.2 on first use.

```powershell
cd part-c-order-tool

python seed.py          # writes data/orders.csv and data/tickets.csv
python validate.py      # data gate; exits non-zero on failure

.\mvnw.cmd spring-boot:run     # Windows
./mvnw spring-boot:run         # macOS / Linux
```

Open **http://localhost:8080**.

```powershell
.\mvnw.cmd test         # 55 JUnit tests
python bench.py         # 1,00,000-row SQLite timing
```

The first boot seeds SQLite from the two CSVs. `data/` must exist before the app
starts — SQLite creates the database file but not its parent directory — and it
does, because the CSVs live there. The database itself is gitignored: it is
derived state, rebuilt on every boot.

---

## The data

| | |
|---|---|
| orders | 1,000 |
| tickets | 28 (20 open) |
| distinct customers | 478 |
| status mix | delivered 498, shipped 293, packed 155, returned 54 |
| given rows | the assignment's 4 orders and 2 tickets, copied byte-for-byte |
| generator | `seed.py`, fixed seed `20261205`, fixed anchor `2026-12-05` |

`seed.py` is deterministic: the same input produces byte-identical CSVs. The
given rows are copied as raw bytes rather than re-serialised, because Python's
`csv` writer silently drops their quoting and "the given data is unchanged" is a
claim worth being able to check byte-for-byte. `validate.py` verifies that
prefix, the row counts, `price × quantity == total`, unique AWBs, no courier/AWB
on packed rows, and that both flags have data.

`created_at` is stored as fixed-width `yyyy-MM-ddTHH:mm:ss` TEXT. That is
deliberate: newest-first and "older than N days" become plain string comparisons
that an index can serve, and a variable-width format would silently break them.

---

## The page

One HTML file, one stylesheet, one script. No router, no framework, no build.

- **Search** at the top. Results show the customer, how the query was interpreted
  (`matched by phone` / `order id` / `awb`), and every order newest first.
- **Flags** as two cards with counts and scrollable lists. A late order shows its
  age in days; a repeat customer shows how many tickets are open. Clicking a row
  runs the matching search.
- **Open tickets**, oldest first. Each card has the customer's message, their
  latest order, a late badge where it applies, and an editable `<textarea>` with
  the suggested reply plus a copy button.
- A footnote under the flags says the 7-day age comes from `created_at`, not a
  courier timestamp.

Everything from the CSVs is written with `textContent`, never `innerHTML`, so a
ticket message containing markup is displayed as text.

---

## API

| Method | Path | Returns |
|---|---|---|
| `GET` | `/api/search?q=…` | `SearchResult` |
| `GET` | `/api/tickets/open` | array of `OpenTicket` |
| `GET` | `/api/flags` | both flags plus the threshold |
| `GET` | `/` | the page |

```powershell
Invoke-RestMethod "http://localhost:8080/api/search?q=+91%2098765%2000011"
Invoke-RestMethod "http://localhost:8080/api/tickets/open"
Invoke-RestMethod "http://localhost:8080/api/flags"
```

`GET /api/search?q=db10231` (lowercase) and `?q=dl883201` (lowercase AWB) work
too. An unknown key is a **200 with `matchedBy: "NONE"`**, not a 404: "no
customer with that number" is a normal answer support needs to see. A missing
`q` is a 400.

```json
{
  "matchedBy": "PHONE",
  "query": "+91 98765 00011",
  "customerPhone": "9876500011",
  "customerName": "Asha R",
  "orders": [
    {
      "orderId": "DB10233",
      "customerPhone": "9876500011",
      "customerName": "Asha R",
      "createdAt": "2026-11-25T09:05:00",
      "status": "packed",
      "courier": null,
      "awb": null,
      "pincode": "560034",
      "items": "Instant Coffee x3",
      "total": 747
    }
  ]
}
```

An open ticket adds the derived fields:

```json
{
  "ticket": { "ticketId": "T507", "channel": "chat", "status": "open", "...": "..." },
  "latestOrder": { "orderId": "DB10721", "status": "shipped", "...": "..." },
  "late": true,
  "daysSinceCreated": 8,
  "suggestedReply": "Hi Yash, order DB10721 is on the way with Ekart. ..."
}
```

`daysSinceCreated` is deliberately not called "days since shipped": for a
delivered or returned order it is just the age of the order, and the CSV has no
shipped date to measure from. The flag list uses the same name for the same
reason.

```json
{
  "staleShipmentDays": 7,
  "lateShipments": [
    { "order": { "orderId": "DB10247", "...": "..." }, "daysSinceCreated": 74 }
  ],
  "multiTicketCustomers": [
    { "customerPhone": "8383620699", "customerName": "Kunal D", "openTickets": 3 }
  ]
}
```

`staleShipmentDays` is in the payload so the page prints the real threshold
instead of hard-coding "7" and lying if the property changes.

---

## How a query is resolved

One search box, three shapes, checked in this order:

| Shape | Rule | Example |
|---|---|---|
| order ID | `^DB\d{5,}$`, case-insensitive | `db10231` |
| AWB | `^[A-Z]{2}\d{6}$`, case-insensitive | `dl883201` |
| phone | strip non-digits, drop `+91` or a leading `0`, then exactly 10 digits starting 6–9 | `+91 98765 00011` |

Order ID and AWB are checked first because a phone number can never look like
either. All six of these resolve to `9876500011`:

```
"+91 98765 00011"   "+919876500011"   "098765-00011"
"91 98765 00011"    " 98765 00011 "   "98765-00011"
```

Anything that cannot be an Indian mobile (`12345`, `1234567890`, 11 digits)
returns nothing rather than guessing — a typo must never silently show someone
else's orders. Once a key resolves to a customer, the answer is that customer's
**whole history**, not just the matching order.

Case-insensitivity lives in SQL (`COLLATE NOCASE`), not in a Java
`toUpperCase()`, so the query still uses an index. The collation is declared on
the index itself for the same reason: a `NOCASE` query against a `BINARY` index
falls back to a full scan. `EXPLAIN QUERY PLAN` confirms the index is used, and
the bench below shows what happens without it.

---

## Suggested replies

Deterministic templates, no model call: the same order always produces the same
draft, it costs nothing, and support can trust what they see.

| Latest order status | What the draft says |
|---|---|
| `packed` | packed and waiting for courier pickup, out within 1–2 business days, AWB by SMS |
| `shipped` | on the way with the courier, AWB quoted, 3–7 business days |
| `delivered` | marked delivered, 48 hours to raise a courier investigation |
| `returned` | came back as a return, refund of the order total in 5–7 working days, offer to reship |

A **late** shipment gets one extra paragraph after the normal reply — an apology,
"past our 3–7 day window", and a priority check with the courier within 24 hours.
It is appended, not substituted, so the rest of the message stays recognisable.

The delivered reply deliberately states **no delivery date**. The export has no
`delivered_at`, and `created_at` is the order date, so any date there would be
invented. Editing is client-side only; nothing is persisted, and there is no
"close ticket" action.

---

## The two flags

1. **Shipped, not delivered.** `status = 'shipped'` and `created_at` older than
   the threshold (7 days by default). "Not delivered" is implied by the status,
   so there is no second condition that could disagree with the first.
2. **Repeat tickets.** `GROUP BY customer_phone HAVING COUNT(*) > 1` over open
   tickets.

As of **2026-12-05**: **108** late shipments and **6** customers with more than
one open ticket. `python validate.py` and `GET /api/flags` agree on those numbers,
because the validator and `ShipmentAge` now share one definition (an earlier
validator used `(anchor - created).days > 7`, which means 8 full days and
reported 79 — the one-day gap was 29 shipped orders). They only agree on the
anchor date: the validator is pinned to 2026-12-05, while the app uses the real
clock unless `dailybrew.now` is set (see below).

`created_at` is the proxy for "shipped at": the CSV has no `shipped_at` column.
Both the flag and the "Shipped N days ago" badge measure from the order's
creation, so they should be read as "days since the order was created", not as
an exact courier timestamp. The UI says this under the flags.

Two properties make this testable and demo-able:

```properties
dailybrew.stale-shipment-days=7     # the threshold
dailybrew.now=2026-12-05T00:00:00   # optional; pins the clock
```

Without `dailybrew.now` the real clock is used, so the counts move as time passes.

---

## Scaling to 1,00,000 orders

`python bench.py` builds a throwaway database with the **same `schema.sql` the
app runs**, generates 100,000 orders (40,000 customers), and times each real
query twice: once with the indexes and once with `NOT INDEXED`, which forces a
table scan. Same connection, same data, same result rows — only the access path
changes. The rows are compared, so a fast plan that returned different data
would fail the bench.

One run on this machine (Windows 11, SQLite 3.50.4, Python 3.14.7, warm page
cache; median of 200 runs for the three point lookups, 100 for the flag queries,
and 10 for scans, including `fetchall()`):

| Query | Indexed | Full scan | Speedup |
|---|---:|---:|---:|
| Phone → that customer's 4 orders, newest first | **0.030 ms** | 16.342 ms | **552×** |
| Order ID, case-insensitive | **0.020 ms** | 16.203 ms | **827×** |
| AWB, case-insensitive | **0.019 ms** | 16.306 ms | **867×** |
| Stale flag → all 28,308 rows | 251.6 ms | **126.0 ms** | **0.5×** |
| Stale flag → `COUNT(*)` | **2.0 ms** | 25.2 ms | **12.5×** |

Database: 25.5 MB with 6 indexes; build (schema + 100,000 inserts) 3.9 s.
Three runs on this machine moved the absolute figures a lot — point-lookup
scans 16–36 ms, the flag row list 251–301 ms indexed vs 126–171 ms scanned, the
count 2.0–2.9 ms vs 23–33 ms. What stayed stable is the shape: point lookups
are hundreds of times faster with the index, the flag row list is about 0.5×,
and the count is 11–13×. Treat the milliseconds as orders of magnitude, not
laboratory constants. The bench runs on Python's SQLite 3.50.4; the app runs
`sqlite-jdbc` 3.54.1.0. Same schema and SQL, slightly different SQLite builds.

### What the plans say

```
phone     SEARCH orders USING INDEX idx_orders_phone_created (customer_phone=?)
          USE TEMP B-TREE FOR LAST TERM OF ORDER BY
order ID  SEARCH orders USING INDEX idx_orders_id_nocase (order_id=?)
AWB       SEARCH orders USING INDEX idx_orders_awb_nocase (awb=?)
flag rows SEARCH orders USING INDEX idx_orders_status_created (status=? AND created_at<?)
          USE TEMP B-TREE FOR LAST TERM OF ORDER BY
flag count SEARCH orders USING COVERING INDEX idx_orders_status_created (status=? AND created_at<?)
scan      SCAN orders
```

- **Point lookups are index-bound.** ~0.02–0.03 ms at 1 lakh, and the full scan
  grows linearly with the table. That is the difference that matters: the tool
  stays fast as the order table grows, without changing a query.
- **The phone query's small sort is the `order_id` tiebreaker.** The index gives
  `(customer_phone, created_at DESC)`; ordering the 4 matching rows by
  `order_id` as well needs a tiny temp B-tree. That is why it is 0.030 ms rather
  than 0.020 ms — and why the index still wins by 552×.
- **The flag row list is the honest exception.** It returns every match —
  28,308 rows here — and the index path does one random table lookup per row,
  while a sequential scan reads the table once. A scan genuinely wins for
  "give me tens of thousands of full rows". The count form, which is what a
  dashboard badge would use, is a covering-index range scan and is **12.5× faster**
  than the scan.
- **The fix at this size is pagination, not another index.** The current flag
  endpoint returns every late order; at 1 lakh that is 28k rows and ~250 ms, and
  the browser would have to render them. A `LIMIT`/keyset page would cut both.
  The same applies to the ticket queue if it ever grows.

### Why these indexes

| Query | Index | Why |
|---|---|---|
| phone history | `(customer_phone, created_at DESC)` | equality and newest-first in one index |
| order ID | `(order_id COLLATE NOCASE)` | case-insensitive lookup without `UPPER()` |
| AWB | `UNIQUE (awb COLLATE NOCASE) WHERE awb IS NOT NULL` | one parcel per AWB; partial so packed rows' NULLs do not collide |
| stale flag | `(status, created_at)` | range scan on status + date; covering for the count |
| open queue | `(status, created_at)` on tickets | oldest-first open tickets |
| repeat flag | `(customer_phone, status)` on tickets | count open tickets per phone |

`COLLATE NOCASE` on the index is not decoration. A `NOCASE` query against a
`BINARY` index cannot use it and silently scans; declaring the collation on the
index is what keeps `db10231` and `DL883201` both correct and fast.

### At 10 lakh (not built)

1. Paginate the flag list and the ticket queue — the bench says the row list is
   the bottleneck, not the lookup.
2. Keyset pagination (`created_at < last_seen`) rather than `OFFSET`, which gets
   slower the deeper the page.
3. WAL mode and a `busy_timeout` if more than one process ever writes.
4. FTS5 only if support wants partial-text search. The tool only does exact keys
   today, so a `LIKE '%…%'` index would be solving a problem it does not have.
5. Archive or partition old orders if the table keeps growing.

---

## Tests

`.\mvnw.cmd test` — **55 tests, all green.**

| Class | Tests | Covers |
|---|---:|---|
| `SearchServiceTest` | 13 | phone normalisation, order ID/AWB case, unknown/blank/garbage input |
| `ApiTest` | 8 | all three endpoints over real HTTP and real SQLite, JSON shape, ISO timestamps, 400 on missing `q` |
| `ReplyTemplatesTest` | 8 | all four statuses, late apology, missing name, no invented delivery date |
| `TicketServiceTest` | 7 | queue order, latest order per ticket, draft reply, late badge, repeat flag |
| `CsvTest` | 6 | quoted commas, doubled quotes, CRLF, no trailing newline, unclosed quote |
| `RealDatasetTest` | 6 | the real 1,000-row dataset loads; both flags have data; badge agrees with flag list |
| `CsvSeederTest` | 4 | blank courier/AWB → `NULL`; re-seeding replaces, never duplicates |
| `FlagServiceTest` | 3 | only shipped + older than 7 days; delivered/returned/packed/recent excluded |

`ApiTest` is a full-stack test (`RANDOM_PORT` + `TestRestTemplate`): real
controller, real service, real SQLite, real JSON. Test databases live under
`target/` and are removed by `mvn clean`.

---

## Honest notes

- **`created_at` is the proxy for "shipped at".** There is no `shipped_at` in the
  export. The 7-day flag, the "Shipped N days ago" badge and the late apology all
  use it. A real courier feed would replace one method (`ShipmentAge`).
- **The numbers are dated.** 108 late / 6 repeat is the state on 2026-12-05. The
  clock moves, so `GET /api/flags` counts more every day. `validate.py` is pinned
  to the anchor and always prints 108. To show 108 in the UI, pin the app with
  `--dailybrew.now=2026-12-05T00:00:00`; without the pin you are seeing today's
  count, which is a different (also correct) number.
- **The draft is about the latest order, and the message may be about another
  one.** Ticket T511 says "App says delivered but nothing arrived at my flat"
  while the latest order is still `shipped`, so the draft talks about it being on
  the way. That is the data disagreeing with the customer, not a template bug —
  support edits the textarea.
- **No delivery date is stored or invented.** The delivered template says
  "marked delivered" and offers an investigation; it never states a date.
- **Replies are not persisted.** Editing and copying happen in the browser. There
  is no close-ticket action and no audit trail; the queue is read-only apart
  from the textarea. The brief asked for an editable suggested reply, not a
  ticketing system.
- **The seeder reloads on every boot** (`dailybrew.seed.reload=true`). A stale
  database that disagrees with the CSVs would make a correct query look wrong,
  and 1,028 rows take milliseconds. Set it to `false` if you ever want to keep
  hand-edits.
- **`schema.sql` does not migrate.** It is all `CREATE … IF NOT EXISTS`. After
  editing it, delete `data/dailybrew.db`; for tests, `mvn clean`.
- **No auth.** This is an internal tool on localhost; there is no login, no CSRF
  protection and no rate limiting. Do not expose it as-is.
- **SQLite is single-writer.** Hikari is capped at one connection, which removes
  "database is locked" entirely and is fine for a one-person tool. It is not a
  concurrency story.
- **The generated data is synthetic.** The 4 orders and 2 tickets from the
  assignment are verbatim; everything else is generated to be plausible
  (repeat customers, statuses that fit the order's age, packed rows with no
  tracking), not real.

---

## A second market (Dubai)

Same rule as Part B: **one code path, per-market data.** This is a design, not
built.

A market config would carry `currency: AED`, a 2–5 day delivery window instead
of 3–7, Emirates instead of a 6-digit pincode, and `languages: [en, ar]`. Orders
gain a `market` column; the reply templates gain Arabic variants and the page
needs RTL; the 7-day flag reads its threshold from the market. The lookup
queries, indexes, schema shape and tests stay identical — if adding a country
changes `SearchService`, the split was not real.

---

## Layout

```
part-c-order-tool/
  pom.xml, mvnw, mvnw.cmd, .mvn/          Maven wrapper, committed
  seed.py                                 deterministic CSV generator
  validate.py                             data gate
  bench.py                                1,00,000-row SQLite bench
  data/
    given/orders.csv, given/tickets.csv   the assignment's rows, verbatim
    orders.csv, tickets.csv               generated (gitignored DB lives here too)
  src/main/java/com/dailybrew/ordertool/
    OrderToolApplication.java
    config/AppConfig.java                 the Clock bean
    domain/                               records: Order, Ticket, SearchResult,
                                          OpenTicket, FlaggedOrder, MultiTicketCustomer
    repository/                           OrderRepository, TicketRepository (JdbcTemplate)
    service/                              SearchService, TicketService, FlagService,
                                          ReplyTemplates, ShipmentAge
    seed/                                 Csv (RFC 4180 reader), CsvSeeder
    web/                                  SearchController, TicketController, FlagController
  src/main/resources/
    schema.sql                            the schema, run on every boot
    application.properties
    static/                               index.html, styles.css, app.js
  src/test/
    java/…                                8 test classes, 55 tests
    resources/fixtures/                   the small hand-checkable dataset
```
