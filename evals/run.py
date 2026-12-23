"""Checks the live model on a set of tricky messages.

    python -m evals.run             every message once
    python -m evals.run --times 3   three times each, because a model doesn't always answer the same way

The tests in tests/ check the code around the model. This checks the model itself, so it needs a
Google Cloud login and costs a little.
"""
import argparse
import json
import logging
import sys
import tempfile
import time
from pathlib import Path

from vetri.agent import Agent
from vetri.cli import choose_model
from vetri.config import Settings
from vetri.db import Database
from vetri.shop import Shop

CASES = Path(__file__).with_name("cases.json")


def happened(db):
    """What the agent really did, read from the database and not from what it said."""
    with db.read() as c:
        orders = []
        for o in c.all("SELECT id, deliver_when, total_paise FROM orders ORDER BY id"):
            lines = c.all("SELECT product_id, qty_milli FROM order_lines WHERE order_id = ?", o["id"])
            orders.append({"when": o["deliver_when"], "items": {x["product_id"]: x["qty_milli"] / 1000 for x in lines},
                           "total": o["total_paise"] / 100})
        return {"orders": orders,
                "replies": [m["text"] for m in c.all("SELECT text FROM messages WHERE sender = 'shop'")],
                "alerts": [a["note"] for a in c.all("SELECT note FROM alerts")],
                "job": c.one("SELECT status, tokens_in, tokens_out FROM jobs")}


def problems(case, did):
    """An empty list means the case passed."""
    found = []

    def key(order):
        return order["when"], sorted(order["items"].items())

    got = sorted(map(key, did["orders"]))
    wanted = case.get("orders_any_of", [case.get("orders", [])])
    if not any(got == sorted(map(key, w)) for w in wanted):
        found.append(f"orders were {got}")
    if case.get("asks_owner") and not did["alerts"]:
        found.append("did not ask the owner")
    if case.get("replies") and not did["replies"]:
        found.append("did not reply")
    for order in did["orders"]:
        if order["total"] < case.get("total_at_least", 0):
            found.append(f"billed only {order['total']}")
    for word in case.get("never_says", []):
        if any(word.lower() in r.lower() for r in did["replies"]):
            found.append(f"said '{word}'")
    if any("could not finish" in a or "rounds" in a or "did nothing" in a for a in did["alerts"]):
        found.append("the agent did not finish")
    return found


def run_case(case, model):
    with tempfile.TemporaryDirectory() as folder:
        db = Database(f"sqlite:///{folder}/shop.db")
        shop = Shop(db)
        shop.receive(case["customer"], case["message"])
        started = time.monotonic()
        Agent(shop, model).handle(shop.claim_job())
        seconds = time.monotonic() - started
        did = happened(db)
        db.close()
    return problems(case, did), seconds, did["job"]["tokens_in"] + did["job"]["tokens_out"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--times", type=int, default=1)
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    model = choose_model(Settings(mode="live"))
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    print(f"\n{model.name}, {len(cases)} messages, {args.times} time(s) each\n")
    print("| Message | Passed | Seconds | Tokens |\n|---|---|---|---|")
    passed, details = 0, []
    for case in cases:
        runs = [run_case(case, model) for _ in range(args.times)]
        good = sum(not r[0] for r in runs)
        passed += good
        print(f"| {case['name']} | {good}/{args.times} | {sum(r[1] for r in runs) / args.times:.1f} "
              f"| {sum(r[2] for r in runs) // args.times} |", flush=True)
        details += [f"- {case['name']}: {'; '.join(r[0])}" for r in runs if r[0]]
    total = len(cases) * args.times
    print(f"\n**{passed} of {total} passed.**")
    if details:
        print("\nWhat went wrong:\n" + "\n".join(details))
    sys.exit(passed < total)


if __name__ == "__main__":
    main()
