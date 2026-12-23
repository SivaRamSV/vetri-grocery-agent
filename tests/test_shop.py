"""The shop's rules."""
from datetime import timedelta

import pytest

from vetri import shop as rules
from vetri.shop import ShopError, TooMany, amount, rupees


def order_of(shop, number=-1):
    return shop.floor()["orders"][number]


def pack(shop, order_id, states):
    for position, state in enumerate(states):
        shop.mark_line(order_id, position, state)
    shop.packed(order_id)


def test_money_and_amounts_read_well():
    assert [rupees(x) for x in (17000, 14750, 12345600)] == ["₹170", "₹147.50", "₹1,23,456"]
    assert [amount(*x) for x in ((500, "kg"), (2000, "kg"), (1000, "bottle"), (2000, "bottle"))] == \
        ["500 g", "2 kg", "1 bottle", "2 bottles"]


def test_a_bill_takes_the_stock(shop, new_job, stock):
    bill = shop.create_order(new_job()["id"], [("R1", 2000), ("S1", 500)], "today")
    assert bill["order"] == "O101" and bill["total"] == "₹118.50"
    assert stock("R1") == 38 and stock("S1") == 19.5


def test_short_stock_changes_nothing(shop, new_job, stock):
    with pytest.raises(ShopError, match="only 3 bottles left"):
        shop.create_order(new_job()["id"], [("R1", 2000), ("O1", 5000)], "today")
    assert stock("R1") == 40 and stock("O1") == 3 and shop.floor()["orders"] == []


def test_the_same_item_twice_is_checked_together(shop, new_job):
    with pytest.raises(ShopError, match="Not enough"):
        shop.create_order(new_job()["id"], [("O1", 2000), ("O1", 2000)], "today")


def test_a_repeated_call_is_billed_once(shop, new_job, stock):
    job = new_job()["id"]
    first = shop.create_order(job, [("R1", 1000), ("S1", 1000)], "today")
    again = shop.create_order(job, [("S1", 1000), ("R1", 1000)], "today")
    assert first["order"] == again["order"] and stock("R1") == 39


def test_half_a_soap_is_not_for_sale(shop, new_job):
    with pytest.raises(ShopError, match="whole pieces"):
        shop.create_order(new_job()["id"], [("P1", 500)], "today")


def test_big_bills_need_the_owner(shop, new_job, stock):
    with pytest.raises(ShopError, match="owner's okay"):
        shop.create_order(new_job()["id"], [("R1", 40000), ("R2", 25000), ("D1", 12000), ("T1", 6000)], "today")
    assert stock("R1") == 40


def test_the_same_whatsapp_message_twice_is_one_job(shop):
    first = shop.receive("C01", "2 kg rice", "wa-1")
    assert shop.receive("C01", "2 kg rice", "wa-1") == first
    assert len(shop.chat("C01")["messages"]) == 1


def test_one_customer_cannot_flood_the_queue(shop):
    for n in range(rules.MAX_WAITING):
        shop.receive("C01", f"message {n}")
    with pytest.raises(TooMany):
        shop.receive("C01", "one more")
    assert shop.receive("C02", "someone else is fine")


def test_packing_everything_sends_the_bill(shop, new_job):
    shop.create_order(new_job()["id"], [("R1", 2000), ("P1", 1000)], "today")
    pack(shop, 101, ["packed", "packed"])
    assert order_of(shop)["status"] == "ready"
    assert "Bill ₹114" in shop.chat("C01")["messages"][-1]["text"]


def test_missing_item_asks_first_then_yes(shop, new_job, stock):
    shop.create_order(new_job()["id"], [("R1", 2000), ("P1", 1000)], "today")
    pack(shop, 101, ["packed", "missing"])
    assert order_of(shop)["status"] == "confirm" and order_of(shop)["total"] == "₹96" and stock("P1") == 0
    assert shop.receive("C01", "seri anuppunga") is None  # answered without the AI
    assert order_of(shop)["status"] == "ready"


def test_missing_item_then_no_puts_the_rest_back(shop, new_job, stock):
    shop.create_order(new_job()["id"], [("R1", 2000), ("P1", 1000)], "today")
    pack(shop, 101, ["packed", "missing"])
    assert shop.receive("C01", "illa vendam") is None
    assert order_of(shop)["status"] == "cancelled" and stock("R1") == 40


def test_steps_cannot_be_skipped(shop, new_job):
    shop.create_order(new_job()["id"], [("R1", 1000)], "today")
    with pytest.raises(ShopError, match="Tick every item"):
        shop.packed(101)
    with pytest.raises(ShopError):
        shop.delivered(101)
    pack(shop, 101, ["packed"])
    shop.send_out(101)
    shop.delivered(101)
    with pytest.raises(ShopError):
        shop.delivered(101)
    assert shop.floor()["today"] == {"bills": "₹48", "orders": 1, "delivered": 1, "cash": "₹48"}


def test_tomorrows_order_waits_for_tomorrow(shop, new_job, monkeypatch):
    shop.create_order(new_job()["id"], [("M1", 2000)], "tomorrow_morning")
    shop.start_due_orders()
    assert order_of(shop)["status"] == "scheduled"
    tomorrow = rules.now() + timedelta(days=1)
    monkeypatch.setattr(rules, "now", lambda: tomorrow)
    shop.start_due_orders()
    assert order_of(shop)["status"] == "packing"


def test_the_owner_report_adds_up(shop, new_job, db):
    job = new_job()["id"]
    shop.ask_owner(job, "Order more oil?")
    shop.finish(job, "Asked.")
    report = shop.report()
    assert len(report["months"]) == 12 and len(report["top"]) == 6
    assert report["agent"]["messages"] == 1 and report["agent"]["asked_owner"] == 1
    with db.read() as c:
        total = c.one("SELECT sum(amount_paise) AS p FROM past_sales")["p"]
    assert report["year"] == rupees(total)


def test_starting_again_keeps_the_data(shop, new_job, tmp_path):
    from vetri.db import Database
    url = f"sqlite:///{tmp_path}/keep.db"
    first = Database(url)
    rules.Shop(first).receive("C01", "hello")
    first.close()
    again = Database(url)
    assert len(rules.Shop(again).chat("C01")["messages"]) == 1
    again.close()
