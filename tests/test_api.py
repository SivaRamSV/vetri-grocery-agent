"""The web API, over real HTTP."""
import http.client
import json
import threading
import time

import pytest
import uvicorn

from vetri.agent import Agent
from vetri.api import create_app
from vetri.auth import Auth
from vetri.models import SampleModel
from vetri.sample_data import SAMPLES
from vetri.shop import Shop


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def __call__(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        headers.setdefault("host", f"localhost:{self.port}")
        if self.cookie:
            headers["cookie"] = self.cookie
        if body is not None:
            headers.setdefault("content-type", "application/json")
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        data = r.read()
        if r.getheader("set-cookie"):
            self.cookie = r.getheader("set-cookie").split(";")[0]
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data.decode()


@pytest.fixture
def run(db):
    servers = []

    def start(password=""):
        shop, model = Shop(db), SampleModel()
        config = uvicorn.Config(create_app(db, model, Agent(shop, model), Auth(password)), port=0, log_level="error",
                                timeout_graceful_shutdown=1)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        servers.append((server, thread))
        while not server.started:
            time.sleep(0.01)
        return Client(server.servers[0].sockets[0].getsockname()[1])

    yield start
    for server, thread in servers:
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive()


def test_an_order_from_message_to_doorstep(run):
    api = run()
    assert api("POST", "/api/messages", {"customer_id": "C01", "text": SAMPLES["C01"]})[0] == 202
    for _ in range(100):
        floor = api("GET", "/api/floor")[1]
        if floor["jobs"][0]["status"] == "done":
            break
        time.sleep(0.05)
    order = floor["orders"][0]
    assert order["total"] == "₹170"
    base = f"/api/orders/{order['id']}"
    assert api("POST", f"{base}/take")[0] == 200
    assert api("POST", f"{base}/take")[0] == 409  # a second person can't take the same one
    for line in order["lines"]:
        assert api("POST", f"{base}/lines/{line['position']}", {"state": "packed"})[0] == 200
    for step in ("packed", "send", "delivered"):
        assert api("POST", f"{base}/{step}")[0] == 200
    chat = api("GET", "/api/customers/C01/messages")[1]["messages"]
    assert [m["sender"] for m in chat] == ["customer", "shop", "shop", "shop"] and "Delivered" in chat[-1]["text"]
    assert api("GET", "/api/report")[1]["agent"]["messages"] == 1


def test_bad_requests_are_refused(run):
    api = run()
    assert api("POST", "/api/messages", {"customer_id": "nobody", "text": "hi"})[0] == 404
    assert api("POST", "/api/messages", {"customer_id": "C01", "text": ""})[0] == 422
    assert api("POST", "/api/messages", {"customer_id": "C01", "text": "x" * 2001})[0] == 422
    assert api("POST", "/api/orders/999/packed")[0] == 404
    assert api("POST", "/api/orders/1/lines/0", {"state": "stolen"})[0] == 422


def test_other_websites_are_kept_out(run):
    api = run()
    assert api("GET", "/api/floor", host="evil.example")[0] == 403
    assert api("POST", "/api/demo/reset", origin="http://evil.example")[0] == 403
    assert api("POST", "/api/demo/reset", origin=f"http://localhost:{api.port}")[0] == 200


def test_the_password_guards_everything(run):
    api = run("open sesame")
    assert api("GET", "/api/session")[1]["signed_in"] is False
    for method, path in (("GET", "/api/floor"), ("GET", "/api/report"), ("GET", "/api/changes"),
                         ("POST", "/api/demo/reset")):
        assert api(method, path)[0] == 401
    assert api("POST", "/api/session", {"password": "wrong"})[0] == 401
    api.cookie = "vetri_session=9999999999.forged"
    assert api("GET", "/api/floor")[0] == 401
    assert api("POST", "/api/session", {"password": "open sesame"})[0] == 200
    assert api("GET", "/api/floor", host="shop.example")[0] == 200
    assert api("POST", "/api/demo/reset", origin="http://evil.example")[0] == 403


def test_guessing_the_password_is_slowed_down(run):
    api = run("open sesame")
    codes = [api("POST", "/api/session", {"password": str(n)})[0] for n in range(11)]
    assert codes == [401] * 10 + [429]


def test_every_screen_has_its_own_address(run):
    api = run()
    for path in ("/", "/packing", "/owner"):
        assert '<div id="root">' in api("GET", path)[1]
    assert api("GET", "/assets/app.js")[0] == 200
    assert api("GET", "/api/nothing")[0] == 404
    assert api("GET", "/healthz")[0] == api("GET", "/readyz")[0] == 200


def test_screens_hear_about_changes(run):
    api = run()
    c = http.client.HTTPConnection("127.0.0.1", api.port, timeout=10)
    c.request("GET", "/api/changes", headers={"host": "localhost"})
    stream = c.getresponse()
    first = int(stream.readline().split()[1])
    stream.readline()
    api("POST", "/api/messages", {"customer_id": "C01", "text": SAMPLES["C01"]})
    assert int(stream.readline().split()[1]) > first
    c.close()
