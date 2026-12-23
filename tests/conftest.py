"""Every test runs on SQLite. Set TEST_POSTGRES_URL and it also runs on PostgreSQL."""
import os

import pytest

from vetri.db import Database
from vetri.shop import Shop

POSTGRES = os.environ.get("TEST_POSTGRES_URL")


@pytest.fixture(params=["sqlite"] + (["postgres"] if POSTGRES else []))
def db(request, tmp_path):
    database = Database(POSTGRES if request.param == "postgres" else f"sqlite:///{tmp_path}/shop.db")
    if request.param == "postgres":
        database.reset()
    yield database
    database.close()


@pytest.fixture
def shop(db):
    return Shop(db)


@pytest.fixture
def new_job(shop):
    """Send a message and claim it, like a worker does."""
    def make(customer="C01", text="hello"):
        job_id = shop.receive(customer, text)
        job = shop.claim_job()
        assert job["id"] == job_id
        return job
    return make


@pytest.fixture
def stock(db):
    def read(product_id):
        with db.read() as c:
            return c.one("SELECT stock_milli FROM products WHERE id = ?", product_id)["stock_milli"] / 1000
    return read
