"""The two models the agent can run on. Both have one method: generate(system, contents, tools)."""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .sample_data import SAMPLES

log = logging.getLogger("vetri")


class ModelError(Exception):
    pass


@dataclass
class Reply:
    parts: list
    tokens_in: int = 0
    tokens_out: int = 0


class GeminiModel:
    """Gemini on Vertex AI, using your own gcloud login. There is no API key."""

    live = True

    def __init__(self, project, location, model, credentials, refresh, base_url=None, pause=1.0):
        host = "aiplatform.googleapis.com" if location == "global" else f"{location}-aiplatform.googleapis.com"
        self.url = (f"{base_url or 'https://' + host}/v1/projects/{project}/locations/{location}"
                    f"/publishers/google/models/{model}:generateContent")
        self.name, self.credentials, self.refresh, self.pause = model, credentials, refresh, pause
        self.config = None   # optional generationConfig, e.g. a cap on reply length for a public demo
        self._login = threading.Lock()

    @classmethod
    def from_gcloud(cls, project, location, model):
        try:
            import google.auth
            from google.auth.transport.requests import Request
        except ImportError as e:
            raise ModelError("google-auth is not installed. Run: pip install -e .") from e
        try:
            credentials, found = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        except google.auth.exceptions.DefaultCredentialsError as e:
            raise ModelError("not signed in. Run: gcloud auth application-default login") from e
        project = project or found
        if not project:
            raise ModelError("no Google Cloud project. Add --project YOUR_PROJECT_ID")
        return cls(project, location, model, credentials, lambda: credentials.refresh(Request()))

    def generate(self, system, contents, tools=None):
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents}
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
        if self.config:
            body["generationConfig"] = self.config
        data = json.dumps(body).encode()
        for attempt in range(3):
            try:
                return self._send(data)
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:500]
                if e.code != 429 and e.code < 500 or attempt == 2:
                    raise ModelError(f"Gemini said {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 2:
                    raise ModelError(f"Could not reach Gemini: {e}") from e
            log.warning("Gemini is busy, trying again")
            time.sleep(self.pause * 2 ** attempt)

    def _send(self, data):
        with self._login:
            if not self.credentials.valid:
                self.refresh()
            token = self.credentials.token
        req = urllib.request.Request(self.url, data=data, method="POST", headers={
            "authorization": f"Bearer {token}", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            answer = json.loads(r.read())
        content = (answer.get("candidates") or [{}])[0].get("content") or {}
        if not content.get("parts"):
            raise ModelError("Gemini gave an empty answer")
        used = answer.get("usageMetadata") or {}
        return Reply(content["parts"], used.get("promptTokenCount", 0),
                     used.get("candidatesTokenCount", 0) + used.get("thoughtsTokenCount", 0))


def _call(name, **args):
    return {"functionCall": {"name": name, "args": args}}


def _order(when, **items):
    return _call("create_order", when=when, items=[{"item_id": k, "qty": v} for k, v in items.items()])


_SCRIPTS = {
    "C01": ("Wants her usual order, but 2 milk packets this time.",
            [[_call("get_customer")], [_order("today", R1=2, M1=2, P1=1)]]),
    "C02": ("2 kg ponni rice, 1 kg sugar and 1 L sunflower oil, before 6 pm.",
            [[_call("search_inventory", queries=["ponni rice", "sugar", "sunflower oil"])],
             [_order("today_before_6pm", R1=2, S1=1, O1=1)]]),
    "C03": ("Guests are coming: 1 kg rava, 500 g sugar and 2 coconuts. Urgent.",
            [[_call("search_inventory", queries=["rava", "sugar", "coconut"])], [_order("urgent", V1=1, S1=0.5, C1=2)]]),
    "C04": ("Wants the same as last week.",
            [[_call("get_customer")], [_order("today", R2=5, D1=1, T1=1)]]),
    "C05": ("3 Dettol soaps and 1 Colgate today, 2 milk packets tomorrow morning.",
            [[_call("search_inventory", queries=["dettol soap", "colgate", "milk"])],
             [_order("today", P2=3, P3=1), _order("tomorrow_morning", M1=2)]]),
    "C06": ("Needs 5 L sunflower oil for a function.",
            [[_call("search_inventory", queries=["sunflower oil", "groundnut oil"])],
             [_call("ask_owner", note="Kumar wants 5 L sunflower oil and we don't have enough. Order more tonight?"),
              _call("send_whatsapp_reply", text="Kumar anna, sunflower oil 5 litre ippo illa. Groundnut oil 5 litre "
                                                "irukku, adhu paravaillaiya? Illa naalaiku varavazhaikkattuma?")]]),
}


class SampleModel:
    """Plays back recorded choices for the sample messages. No AI and no account needed.

    It goes through the same agent loop, tools and database as Gemini does.
    """

    live = False
    name = "samples"

    def __init__(self, delay=0.0):
        self.delay = delay

    def generate(self, system, contents, tools=None):
        time.sleep(self.delay)
        message = contents[0]["parts"][0]["text"].split("\n", 1)[-1].strip()
        script = next((_SCRIPTS[k] for k, text in SAMPLES.items() if text == message), None)
        if not script:
            if len(contents) > 1:
                return Reply([{"text": "Told the customer that only samples work here."}])
            return Reply([_call("send_whatsapp_reply", text="(Sample mode: only the sample messages work. "
                                                            "Sign in to Google Cloud for live AI.)")])
        understood, rounds = script
        done = sum(c["role"] == "model" for c in contents)
        if done >= len(rounds):
            return Reply([{"text": "Done."}])
        first = [{"text": understood}] if done == 0 else []
        return Reply(first + rounds[done])
