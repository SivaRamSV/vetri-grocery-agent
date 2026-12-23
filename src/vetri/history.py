"""A made-up year of sales, so the owner's page has something to show. Same numbers every time."""
from __future__ import annotations

import random
from datetime import timedelta

from .sample_data import CUSTOMERS, PRODUCTS

COLUMNS = ("day", "bill", "customer", "area", "product", "unit", "qty_milli", "amount_paise")
_NAMES = [
    "Murali", "Kavitha", "Arun", "Priya", "Suresh", "Anitha", "Bala", "Deepa",
    "Ganesh", "Jaya", "Karthik", "Mala", "Mohan", "Nithya", "Prakash", "Revathi",
    "Sundar", "Uma", "Vijay", "Banu", "Chitra", "Dinesh", "Hari", "Indira",
    "Kannan", "Latha", "Manoj", "Nalini", "Raja", "Saranya",
]
_AREAS = ("Vadasery", "Kottar", "Ramanputhur", "Vetturnimadam", "Parvathipuram")
_WEIGHTS = {"R1": 9, "M1": 10, "S1": 5, "P1": 5, "D1": 4, "R2": 4, "O1": 4, "O2": 2, "V1": 3, "C1": 4, "T1": 3,
            "P2": 2, "P3": 3}


def sample_year(today):
    rnd = random.Random(20261221)
    people = [(c["name"], c["area"]) for c in CUSTOMERS]
    people += [(f"{name} {'KSM'[i]}.", _AREAS[(n + i) % 5]) for i in range(3) for n, name in enumerate(_NAMES)]
    products = {p[0]: p for p in PRODUCTS}
    ids, weights = list(_WEIGHTS), list(_WEIGHTS.values())
    rows = []
    for ago in range(364, 0, -1):
        day = today - timedelta(days=ago)
        busy = 5 + (4 if day.weekday() == 6 else 0) + (3 if day.month in (10, 11) else 0) + rnd.randrange(4)
        for n in range(busy):
            name, area = rnd.choice(people)
            for product_id in sorted(set(rnd.choices(ids, weights, k=rnd.randint(1, 4)))):
                _, product, unit, price, _, _ = products[product_id]
                milli = rnd.choice((500, 1000, 2000) if unit == "kg" else (1000, 1000, 2000))
                rows.append((str(day), f"{day}-{n}", name, area, product, unit, milli, price * 100 * milli // 1000))
    return rows
