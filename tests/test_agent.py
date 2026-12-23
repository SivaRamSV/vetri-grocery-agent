"""The agent loop and its guard rails, with a scripted model in place of Gemini."""
import pytest

from vetri.agent import MAX_ROUNDS, Agent
from vetri.models import Reply, SampleModel
from vetri.sample_data import SAMPLES
from vetri.shop import Shop


def call(name, **args):
    return {"functionCall": {"name": name, "args": args}}


class Script:
    """Plays back a fixed list of replies and remembers what the agent sent."""
    live, name = True, "script"

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def generate(self, system, contents, tools=None):
        self.seen.append([c for c in contents])
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply, 10, 5)

    def last_result(self):
        return self.seen[-1][-1]["parts"][0]["functionResponse"]["response"]


DONE = [{"text": "Done."}]


def handle(shop, job, *replies):
    model = Script(*replies)
    Agent(shop, model).handle(job)
    return model


def job_of(shop):
    return shop.floor()["jobs"][0]


def test_order_in_three_rounds(shop, new_job):
    handle(shop, new_job(), [{"text": "Wants rice."}, call("search_inventory", queries=["ponni rice"])],
           [call("create_order", items=[{"item_id": "R1", "qty": 2}], when="urgent")], DONE)
    job = job_of(shop)
    assert job["status"] == "done" and job["understood"] == "Wants rice."
    assert [s["tool"] for s in job["steps"]] == ["search_inventory", "create_order"]
    assert shop.floor()["orders"][0]["total"] == "₹96"
    assert shop.report()["agent"]["tokens"] == 45


@pytest.mark.parametrize("args, words", [
    ({"items": []}, "items"),
    ({"items": [{"item_id": "R1", "qty": -5}]}, "items.0.qty"),
    ({"items": [{"item_id": "R1", "qty": 5000}]}, "items.0.qty"),
    ({"items": [{"item_id": "NOPE", "qty": 1}]}, "Unknown item"),
    ({"items": [{"item_id": "R1", "qty": 1}], "when": "now"}, "when"),
    ({"items": [{"item_id": "R1", "qty": 1}], "price": 1}, "price"),
    ({"items": [{"item_id": "R1", "qty": 1}], "customer_id": "C02"}, "customer_id"),
])
def test_bad_calls_get_an_error_the_model_can_read(shop, new_job, args, words):
    model = handle(shop, new_job(), [call("create_order", **args)], [call("send_whatsapp_reply", text="Sorry")], DONE)
    assert words in model.seen[1][-1]["parts"][0]["functionResponse"]["response"]["error"]
    assert shop.floor()["orders"] == []


def test_the_model_cannot_reach_another_customer(shop, new_job):
    model = handle(shop, new_job("C02"), [call("get_customer", customer_id="C01")], [call("get_customer")], DONE)
    answers = [m[-1]["parts"][0]["functionResponse"]["response"] for m in model.seen[1:]]
    assert "error" in answers[0] and answers[1]["name"] == "Ravi"
    assert "phone" not in answers[1] and "address" not in answers[1]


def test_an_unknown_tool_is_refused(shop, new_job):
    model = handle(shop, new_job(), [call("give_discount", percent=90)], DONE)
    assert "no tool" in model.last_result()["error"]


def test_asking_the_owner_waits_for_the_owner(shop, new_job):
    handle(shop, new_job(), [call("ask_owner", note="5 L oil?")], DONE)
    job = job_of(shop)
    assert job["status"] == "needs_owner"
    shop.owner_done(job["alerts"][0]["id"])
    assert job_of(shop)["status"] == "done"


@pytest.mark.parametrize("replies, words", [
    ([RuntimeError("model is down")], "could not finish"),
    ([DONE], "did nothing"),
    ([[call("get_customer")]], f"after {MAX_ROUNDS} rounds"),
])
def test_when_things_go_wrong_a_person_is_told(shop, new_job, replies, words):
    handle(shop, new_job(), *replies)
    job = job_of(shop)
    assert job["status"] == "needs_owner" and words in job["alerts"][0]["note"]


def test_a_failure_after_billing_does_not_lose_the_order(shop, new_job):
    handle(shop, new_job(), [call("create_order", items=[{"item_id": "R1", "qty": 1}])], RuntimeError("down"))
    assert job_of(shop)["status"] == "needs_owner" and len(shop.floor()["orders"]) == 1


def test_all_six_samples(db):
    shop = Shop(db)
    agent = Agent(shop, SampleModel())
    for customer, text in SAMPLES.items():
        shop.receive(customer, text)
        agent.handle(shop.claim_job())
    floor = shop.floor()
    assert [(o["customer_id"], o["total"], o["status"]) for o in floor["orders"]] == [
        ("C01", "₹170", "packing"), ("C02", "₹301", "packing"), ("C03", "₹147.50", "packing"),
        ("C04", "₹470", "packing"), ("C05", "₹190", "packing"), ("C05", "₹56", "scheduled")]
    assert [j["customer_id"] for j in floor["jobs"] if j["status"] == "needs_owner"] == ["C06"]


def test_free_text_in_sample_mode_gets_an_honest_reply(shop, new_job):
    Agent(shop, SampleModel()).handle(new_job(text="1 kg rice"))
    assert "Sample mode" in shop.chat("C01")["messages"][-1]["text"]
