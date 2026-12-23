-- {id} and {time} are filled in for the database in use (see db.py).
-- Money is in paise and quantities are in thousandths, so there is no rounding error anywhere.
CREATE TABLE customers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, area TEXT NOT NULL, address TEXT NOT NULL,
    landmark TEXT NOT NULL, phone TEXT NOT NULL, color TEXT NOT NULL,
    usual TEXT NOT NULL, last_week TEXT NOT NULL
);
CREATE TABLE products (
    id TEXT PRIMARY KEY, position INTEGER NOT NULL, name TEXT NOT NULL, unit TEXT NOT NULL, shelf TEXT NOT NULL,
    price_paise INTEGER NOT NULL CHECK (price_paise > 0),
    stock_milli INTEGER NOT NULL CHECK (stock_milli >= 0)
);
CREATE TABLE messages (
    id {id}, external_id TEXT UNIQUE,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    sender TEXT NOT NULL CHECK (sender IN ('customer', 'shop')),
    text TEXT NOT NULL, at {time} NOT NULL
);
CREATE INDEX messages_by_customer ON messages (customer_id, id);

-- The queue. One row for each message the agent has to handle.
CREATE TABLE jobs (
    id {id}, message_id BIGINT NOT NULL UNIQUE REFERENCES messages(id),
    customer_id TEXT NOT NULL REFERENCES customers(id),
    status TEXT NOT NULL CHECK (status IN ('queued', 'working', 'done', 'needs_owner')),
    understood TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '',
    lease_until BIGINT NOT NULL DEFAULT 0,
    model TEXT NOT NULL DEFAULT '', tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0,
    at {time} NOT NULL, finished_at {time}
);
CREATE INDEX jobs_by_status ON jobs (status, id);
CREATE UNIQUE INDEX one_job_at_a_time ON jobs (customer_id) WHERE status = 'working';

-- What the agent did, step by step, with the exact arguments and results.
CREATE TABLE steps (
    id {id}, job_id BIGINT NOT NULL REFERENCES jobs(id),
    text TEXT NOT NULL, tool TEXT, args TEXT, result TEXT, ms INTEGER, at {time} NOT NULL
);
CREATE INDEX steps_by_job ON steps (job_id, id);

CREATE TABLE orders (
    id {id}, job_id BIGINT NOT NULL REFERENCES jobs(id),
    customer_id TEXT NOT NULL REFERENCES customers(id),
    fingerprint TEXT NOT NULL, deliver_when TEXT NOT NULL, due_on TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('scheduled', 'packing', 'confirm', 'ready', 'out', 'delivered', 'cancelled')),
    being_packed INTEGER NOT NULL DEFAULT 0, total_paise INTEGER NOT NULL,
    at {time} NOT NULL, out_at {time},
    UNIQUE (job_id, fingerprint)
);
CREATE INDEX orders_by_status ON orders (status, id);
CREATE INDEX orders_by_customer ON orders (customer_id, id);

CREATE TABLE order_lines (
    order_id BIGINT NOT NULL REFERENCES orders(id), position INTEGER NOT NULL,
    product_id TEXT NOT NULL REFERENCES products(id), name TEXT NOT NULL, unit TEXT NOT NULL, shelf TEXT NOT NULL,
    qty_milli INTEGER NOT NULL CHECK (qty_milli > 0), amount_paise INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'todo' CHECK (state IN ('todo', 'packed', 'missing')),
    PRIMARY KEY (order_id, position)
);
CREATE TABLE alerts (
    id {id}, job_id BIGINT NOT NULL REFERENCES jobs(id),
    note TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX alerts_by_job ON alerts (job_id);

-- Last year's sales, for the owner's page.
CREATE TABLE past_sales (
    id {id}, day TEXT NOT NULL, bill TEXT NOT NULL, customer TEXT NOT NULL, area TEXT NOT NULL,
    product TEXT NOT NULL, unit TEXT NOT NULL, qty_milli INTEGER NOT NULL, amount_paise INTEGER NOT NULL
);
CREATE INDEX past_sales_by_day ON past_sales (day);

-- One row for each change, so every server knows when to refresh its screens.
CREATE TABLE changes (id {id}, at BIGINT NOT NULL);
