"""Many workers, one queue."""
import threading
import time

from vetri.agent import Agent
from vetri.models import SampleModel
from vetri.sample_data import SAMPLES
from vetri.shop import Shop
from vetri.worker import Workers


def wait_for(check, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def test_one_customer_is_handled_in_order(shop):
    first, second = shop.receive("C01", "one"), shop.receive("C01", "two")
    other = shop.receive("C02", "three")
    assert shop.claim_job()["id"] == first
    assert shop.claim_job()["id"] == other  # not "two": this customer's first message is still being handled
    assert shop.claim_job() is None
    shop.reply(first, "ok")
    shop.finish(first, "")
    assert shop.claim_job()["id"] == second


def test_no_job_is_taken_twice(shop):
    jobs = {shop.receive(c, "hi") for c in SAMPLES}
    taken, start = [], threading.Barrier(12)

    def take():
        start.wait()
        for _ in range(4):
            job = shop.claim_job()
            if job:
                taken.append(job["id"])

    threads = [threading.Thread(target=take) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    while (job := shop.claim_job()):
        taken.append(job["id"])
    assert sorted(taken) == sorted(jobs)


def test_two_customers_cannot_buy_the_same_last_bottles(shop, stock):
    for customer in SAMPLES:
        shop.receive(customer, "oil")
    jobs, start, results = [shop.claim_job()["id"] for _ in SAMPLES], threading.Barrier(6), []

    def buy(job_id):
        start.wait()
        try:
            shop.create_order(job_id, [("O1", 1000), ("R1", 1000)], "today")
            results.append("sold")
        except Exception as e:
            results.append(str(e))

    threads = [threading.Thread(target=buy, args=(j,)) for j in jobs]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count("sold") == 3 and stock("O1") == 0 and stock("R1") == 37
    assert all("Not enough" in r for r in results if r != "sold")


def test_a_dead_workers_job_goes_to_the_owner(shop, db):
    job_id = shop.receive("C01", "hello")
    shop.claim_job()
    assert shop.rescue_jobs() == 0
    with db.write() as c:
        c.run("UPDATE jobs SET lease_until = 1 WHERE id = ?", job_id)
    assert shop.rescue_jobs() == 1
    assert shop.floor()["jobs"][0]["status"] == "needs_owner"
    try:  # the old worker wakes up: it must not be able to do anything
        shop.create_order(job_id, [("R1", 1000)], "today")
        raise AssertionError("a lost worker made a bill")
    except Exception as e:
        assert "no longer being handled" in str(e)


def test_workers_clear_a_rush_and_stop(db):
    shop = Shop(db)
    workers = Workers(shop, Agent(shop, SampleModel()), count=4, idle=0.02)
    workers.start()
    for _ in range(3):
        for customer, text in SAMPLES.items():
            shop.receive(customer, text)
    assert wait_for(lambda: all(j["status"] in ("done", "needs_owner") for j in shop.floor()["jobs"]))
    workers.stop()
    assert len(shop.floor()["jobs"]) == 18
    assert not any(t.is_alive() for t in workers._threads)


def test_resetting_during_a_rush_leaves_a_clean_shop(db):
    shop = Shop(db)
    workers = Workers(shop, Agent(shop, SampleModel(delay=0.05)), count=4, idle=0.02)
    workers.start()
    for customer, text in SAMPLES.items():
        shop.receive(customer, text)
    time.sleep(0.12)
    db.reset()
    time.sleep(0.5)
    workers.stop()
    floor = shop.floor()
    assert floor["jobs"] == [] and floor["orders"] == [] and floor["products"][0]["stock"] == "40 kg"
