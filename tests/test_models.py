"""The Gemini client, against a small server that answers like Vertex AI does."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from vetri.models import GeminiModel, ModelError
from vetri.tools import DECLARATIONS, Toolbox

GOOD = {"candidates": [{"content": {"role": "model", "parts": [
    {"text": "Hi", "thoughtSignature": "abc"}]}}],
    "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2, "thoughtsTokenCount": 3}}


class Login:
    valid, token = False, None


@pytest.fixture
def gemini():
    answers, seen = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            seen.append((self.path, self.headers["authorization"], body))
            code, answer = answers.pop(0)
            data = json.dumps(answer).encode()
            self.send_response(code)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    login = Login()

    def refresh():
        login.valid, login.token = True, "token-1"

    model = GeminiModel("shop", "global", "gemini-x", login, refresh, f"http://127.0.0.1:{server.server_port}", 0.01)
    yield model, answers, seen
    server.shutdown()


def ask(model):
    return model.generate("rules", [{"role": "user", "parts": [{"text": "hi"}]}], DECLARATIONS)


def test_it_asks_and_counts_tokens(gemini):
    model, answers, seen = gemini
    answers.append((200, GOOD))
    reply = ask(model)
    assert reply.parts[0]["thoughtSignature"] == "abc"  # must go back to Gemini unchanged
    assert (reply.tokens_in, reply.tokens_out) == (7, 5)
    path, token, body = seen[0]
    assert path == "/v1/projects/shop/locations/global/publishers/google/models/gemini-x:generateContent"
    assert token == "Bearer token-1" and body["systemInstruction"]["parts"][0]["text"] == "rules"


def test_it_tries_again_when_gemini_is_busy(gemini):
    model, answers, seen = gemini
    answers += [(429, {}), (503, {}), (200, GOOD)]
    assert ask(model).parts and len(seen) == 3


def test_it_does_not_repeat_a_bad_request(gemini):
    model, answers, seen = gemini
    answers.append((400, {"error": "bad"}))
    with pytest.raises(ModelError, match="400"):
        ask(model)
    assert len(seen) == 1


def test_an_empty_answer_is_an_error(gemini):
    model, answers, _ = gemini
    answers.append((200, {"candidates": [{"finishReason": "SAFETY"}]}))
    with pytest.raises(ModelError, match="empty"):
        ask(model)


def test_what_the_model_is_told_matches_what_is_checked():
    assert {d["name"] for d in DECLARATIONS} == set(Toolbox.ARGS)
    for d in DECLARATIONS:
        told = d.get("parameters", {"properties": {}, "required": []})
        checked = Toolbox.ARGS[d["name"]].model_json_schema()
        assert set(told["properties"]) == set(checked.get("properties", {}))
        assert set(told["required"]) == set(checked.get("required", []))
