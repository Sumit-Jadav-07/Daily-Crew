-- Daily Brew — Part C schema.
--
-- SQLite. This file is the single source of truth for the schema: Spring runs
-- it on boot and nothing else creates tables. Every identifier is TEXT because
-- phone numbers like 9876500011 overflow int32, AWBs are alphanumeric, and a
-- pincode is an identifier, not a quantity.

CREATE TABLE IF NOT EXISTS orders (
    order_id       TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    customer_name  TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('packed', 'shipped', 'delivered', 'returned')),
    courier        TEXT,
    awb            TEXT,
    pincode        TEXT NOT NULL,
    items          TEXT NOT NULL,
    total          INTEGER NOT NULL CHECK (total >= 0),
    -- A packed order has not been handed to a courier yet, so it cannot have
    -- a tracking number. Enforcing it here stops the suggested reply from
    -- being built on impossible data.
    CHECK (status <> 'packed' OR (courier IS NULL AND awb IS NULL))
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id      TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    channel        TEXT NOT NULL CHECK (channel IN ('whatsapp', 'email', 'instagram', 'chat')),
    message        TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('open', 'closed'))
);

-- Search by phone, newest first: the index covers the equality lookup and the
-- created_at term. The order_id tiebreaker in the query still needs a small
-- temp sort, but that is over one customer's few rows, so it is negligible.
CREATE INDEX IF NOT EXISTS idx_orders_phone_created
    ON orders (customer_phone, created_at DESC);

-- Support types order IDs and AWBs by hand, so the lookup is case-insensitive.
-- The collation has to be declared on the index, not only in the query, or
-- SQLite cannot use it and falls back to a full scan. Verified with
-- EXPLAIN QUERY PLAN: "SEARCH orders USING INDEX idx_orders_id_nocase".
CREATE INDEX IF NOT EXISTS idx_orders_id_nocase
    ON orders (order_id COLLATE NOCASE);

-- An AWB belongs to exactly one order. Partial, so the NULL AWBs of packed
-- orders do not collide; NOCASE, so DL883201 and dl883201 are the same parcel.
CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_awb_nocase
    ON orders (awb COLLATE NOCASE) WHERE awb IS NOT NULL;

-- The "shipped more than 7 days ago and still not delivered" flag.
CREATE INDEX IF NOT EXISTS idx_orders_status_created
    ON orders (status, created_at);

-- Open-ticket queue and the "more than one open ticket" flag.
CREATE INDEX IF NOT EXISTS idx_tickets_phone_status
    ON tickets (customer_phone, status);

CREATE INDEX IF NOT EXISTS idx_tickets_status_created
    ON tickets (status, created_at);
