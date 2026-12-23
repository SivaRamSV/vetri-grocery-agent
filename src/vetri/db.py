"""The database: PostgreSQL in production, SQLite on a laptop. The rest of the code can't tell which one it is.

Every change runs in one transaction. A bill and the stock behind it are saved together or not at all.
"""
from __future__ import annotations

import json
import logging
import queue
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from importlib import resources
from pathlib import Path

from . import history, sample_data

log = logging.getLogger("vetri")
IST = timezone(timedelta(hours=5, minutes=30))
FIRST_ORDER = 101
TABLES = ("alerts", "order_lines", "orders", "steps", "jobs", "messages", "products", "customers", "past_sales")


def _plain(value):
    if isinstance(value, datetime):
        return value.astimezone(IST).isoformat(timespec="seconds")
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    return value


class Conn:
    """The few database calls this app needs, the same for both databases."""

    def __init__(self, raw, postgres):
        self._raw, self._postgres = raw, postgres
        self.for_update = " FOR UPDATE" if postgres else ""  # SQLite already locks the whole file for a write

    def _execute(self, sql, params):
        return self._raw.execute(sql.replace("?", "%s") if self._postgres else sql, params)

    def all(self, sql, *params):
        return [{k: _plain(v) for k, v in dict(row).items()} for row in self._execute(sql, params).fetchall()]

    def one(self, sql, *params):
        row = self._execute(sql, params).fetchone()
        return {k: _plain(v) for k, v in dict(row).items()} if row is not None else None

    def run(self, sql, *params):
        """Returns how many rows changed."""
        return self._execute(sql, params).rowcount

    def insert(self, table, **values):
        """Returns the new row's id, or None if a row like it already exists."""
        columns, marks = ", ".join(values), ", ".join("?" * len(values))
        row = self.one(f"INSERT INTO {table} ({columns}) VALUES ({marks}) ON CONFLICT DO NOTHING RETURNING id",
                       *values.values())
        return row["id"] if row else None

    def many(self, table, columns, rows):
        for start in range(0, len(rows), 100):
            part = rows[start:start + 100]
            marks = ", ".join("(" + ", ".join("?" * len(columns)) + ")" for _ in part)
            self._execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES {marks}", [v for r in part for v in r])


class _Sqlite:
    postgres = False

    def __init__(self, path):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._idle = queue.LifoQueue()
        with self.connection() as raw:
            raw.execute("PRAGMA journal_mode = WAL")

    @contextmanager
    def connection(self):
        try:
            raw = self._idle.get_nowait()
        except queue.Empty:
            raw = sqlite3.connect(self.path, timeout=15, isolation_level=None, check_same_thread=False)
            raw.row_factory = sqlite3.Row
            raw.execute("PRAGMA foreign_keys = ON")
        yield raw
        self._idle.put(raw)  # after an error the connection is dropped, not reused

    @contextmanager
    def transaction(self, write):
        with self.connection() as raw:
            raw.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield raw
            except BaseException:
                raw.execute("ROLLBACK")
                raise
            raw.execute("COMMIT")

    def close(self):
        while not self._idle.empty():
            self._idle.get_nowait().close()


class _Postgres:
    postgres = True

    def __init__(self, url):
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as e:
            raise SystemExit('PostgreSQL needs one more package. Run: pip install "vetri[postgres]"') from e
        self._pool = ConnectionPool(url, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=True)
        self._pool.wait(timeout=30)

    @contextmanager
    def transaction(self, write):
        with self._pool.connection() as raw:  # commits at the end, or rolls back after an error
            if not write:
                raw.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield raw

    def close(self):
        self._pool.close()


class Database:
    def __init__(self, url):
        self.postgres = url.startswith(("postgres://", "postgresql://"))
        self._engine = _Postgres(url) if self.postgres else _Sqlite(url.replace("sqlite:///", "", 1))
        self._migrate()

    @contextmanager
    def read(self):
        """One steady view of the shop, even while others are changing it."""
        with self._engine.transaction(write=False) as raw:
            yield Conn(raw, self.postgres)

    @contextmanager
    def write(self):
        """All or nothing."""
        with self._engine.transaction(write=True) as raw:
            c = Conn(raw, self.postgres)
            yield c
            c.insert("changes", at=int(time.time()))

    def last_change(self):
        with self.read() as c:
            return c.one("SELECT max(id) AS id FROM changes")["id"] or 0

    def close(self):
        self._engine.close()

    def _migrate(self):
        fill = {"id": "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY", "time": "TIMESTAMPTZ"} if self.postgres \
            else {"id": "INTEGER PRIMARY KEY AUTOINCREMENT", "time": "TEXT"}
        files = sorted((f for f in resources.files("vetri.migrations").iterdir() if f.name.endswith(".sql")),
                       key=lambda f: f.name)
        with self._engine.transaction(write=True) as raw:
            c = Conn(raw, self.postgres)
            if self.postgres:  # several servers may start at the same moment
                c.one("SELECT pg_advisory_xact_lock(720501)")
            c.run("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
            done = {r["name"] for r in c.all("SELECT name FROM schema_migrations")}
            for f in files:
                if f.name in done:
                    continue
                sql = "\n".join(line.split("--")[0] for line in f.read_text(encoding="utf-8").splitlines())
                for name, value in fill.items():
                    sql = sql.replace("{" + name + "}", value)
                for statement in filter(str.strip, sql.split(";")):
                    c.run(statement)
                c.run("INSERT INTO schema_migrations (name) VALUES (?)", f.name)
            if not c.one("SELECT 1 AS yes FROM products LIMIT 1"):
                self._seed(c)

    def reset(self):
        """Start the made-up shop again. Job ids keep counting, so late work can't land in someone else's job."""
        for attempt in range(5):
            try:
                with self.write() as c:
                    if self.postgres:  # waits for running changes and keeps new ones out until it's done
                        c.run(f"TRUNCATE {', '.join(TABLES)}")
                    else:
                        for table in TABLES:
                            c.run(f"DELETE FROM {table}")
                    self._seed(c)
                return
            except Exception:  # PostgreSQL may pick this one to give way when two changes block each other
                if not self.postgres or attempt == 4:
                    raise
                time.sleep(0.1 * (attempt + 1))

    def _seed(self, c):
        c.many("products", ("id", "position", "name", "unit", "price_paise", "stock_milli", "shelf"),
               [(i, n, name, unit, price * 100, stock * 1000, shelf)
                for n, (i, name, unit, price, stock, shelf) in enumerate(sample_data.PRODUCTS)])
        columns = ("id", "name", "area", "address", "landmark", "phone", "color", "usual", "last_week")
        c.many("customers", columns, [
            tuple(json.dumps(x[k]) if k in ("usual", "last_week") else x[k] for k in columns)
            for x in sample_data.CUSTOMERS])
        c.many("past_sales", history.COLUMNS, history.sample_year(datetime.now(IST).date()))
        if self.postgres:
            c.run(f"ALTER TABLE orders ALTER COLUMN id RESTART WITH {FIRST_ORDER}")
        else:
            c.run("DELETE FROM sqlite_sequence WHERE name = 'orders'")
            c.run("INSERT INTO sqlite_sequence (name, seq) VALUES ('orders', ?)", FIRST_ORDER - 1)


class Watcher:
    """Looks for changes once for the whole server, however many screens are open."""

    def __init__(self, db, every=0.3):
        self.db, self.every, self.latest = db, every, db.last_change()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="watcher", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self):
        while not self._stop.wait(self.every):
            try:
                self.latest = self.db.last_change()
            except Exception:  # keep going; the database may be restarting
                log.warning("Could not check the database for changes", exc_info=True)
                self._stop.wait(2)
