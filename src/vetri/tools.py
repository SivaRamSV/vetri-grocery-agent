"""The only things the agent can do.

Two rules matter here:
1. The customer is set by the server, from the number the message came from. The model never gets to
   choose it, so a clever message can't place an order or read history for someone else.
2. Arguments from the model are checked like any other outside input. A bad call gets an error back,
   which the model can read and correct.
"""
from __future__ import annotations

import time
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .shop import Shop, ShopError, amount


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class SearchArgs(Args):
    queries: list[str] = Field(min_length=1, max_length=20)


class Item(Args):
    item_id: str
    qty: float = Field(ge=0.001, le=100)


class OrderArgs(Args):
    items: list[Item] = Field(min_length=1, max_length=30)
    when: Literal["urgent", "today_before_6pm", "today", "tomorrow_morning"] = "today"


class NoteArgs(Args):
    note: str = Field(min_length=1, max_length=500)


class ReplyArgs(Args):
    text: str = Field(min_length=1, max_length=1000)


def _object(required=(), **properties):
    return {"type": "object", "properties": properties, "required": list(required)}


_TEXT = {"type": "string"}
DECLARATIONS = [
    {"name": "get_customer",
     "description": "This customer's usual order, last week's order and recent orders."},
    {"name": "search_inventory",
     "description": "Search the stock by simple English item names. Returns item ids, prices and stock.",
     "parameters": _object(["queries"], queries={"type": "array", "items": _TEXT})},
    {"name": "create_order",
     "description": "Make the bill, reserve stock and put the order in the packing queue. qty is in the item's unit; "
                    "500 g = 0.5 kg. Fails if there isn't enough stock.",
     "parameters": _object(
         ["items"],
         items={"type": "array", "items": _object(["item_id", "qty"], item_id=_TEXT, qty={"type": "number"})},
         when={"type": "string", "enum": ["urgent", "today_before_6pm", "today", "tomorrow_morning"]})},
    {"name": "ask_owner",
     "description": "Ask Annachi, the shop owner, to decide something: a stock shortage, a very big order, anything unclear.",
     "parameters": _object(["note"], note=_TEXT)},
    {"name": "send_whatsapp_reply",
     "description": "Send this customer a short, friendly WhatsApp reply in Tanglish.",
     "parameters": _object(["text"], text=_TEXT)},
]


class Toolbox:
    """The tools for one message from one customer."""

    ARGS: ClassVar = {"get_customer": NoArgs, "search_inventory": SearchArgs, "create_order": OrderArgs,
                      "ask_owner": NoteArgs, "send_whatsapp_reply": ReplyArgs}

    def __init__(self, shop: Shop, job_id: int, customer_id: str):
        self.shop, self.job_id, self.customer_id = shop, job_id, customer_id
        self.acted = False  # did the customer get an order, a reply or a person looking at it?

    def call(self, name, raw_args):
        start = time.perf_counter()
        try:
            if name not in self.ARGS:
                raise ShopError(f"There is no tool called {name}")
            args = self.ARGS[name].model_validate(raw_args or {})
            result = getattr(self, "_" + name)(args)
        except ValidationError as e:
            first = e.errors()[0]
            where = ".".join(str(x) for x in first["loc"]) or "arguments"
            result = {"error": f"{where}: {first['msg']}"}
        except ShopError as e:
            result = {"error": str(e)}
        ms = round((time.perf_counter() - start) * 1000)
        self.shop.note(self.job_id, self._describe(name, raw_args or {}, result), name, raw_args or {}, result, ms)
        return result

    def _get_customer(self, _):
        return self.shop.order_history(self.customer_id)

    def _search_inventory(self, args):
        return {"results": [{"query": q, "matches": self.shop.search(q)} for q in args.queries]}

    def _create_order(self, args):
        result = self.shop.create_order(self.job_id, [(i.item_id, round(i.qty * 1000)) for i in args.items], args.when)
        self.acted = True
        return result

    def _ask_owner(self, args):
        self.shop.ask_owner(self.job_id, args.note)
        self.acted = True
        return {"ok": True}

    def _send_whatsapp_reply(self, args):
        self.shop.reply(self.job_id, args.text)
        self.acted = True
        return {"sent": True}

    @staticmethod
    def _describe(name, args, result):
        if "error" in result:
            return f"⚠️ {result['error']}"
        if name == "get_customer":
            known = result["usual_order"] or result["last_week_order"]
            return "👤 Looked up past orders" + (
                ": " + ", ".join(f"{x['name']} {amount(round(x['qty'] * 1000), x['unit'])}" for x in known) if known else "")
        if name == "search_inventory":
            found = [f"{m['name']} {amount(round(m['in_stock'] * 1000), m['unit'])}" for r in result["results"] for m in r["matches"]]
            lost = [f"{r['query']} not found" for r in result["results"] if not r["matches"]]
            return "🔎 Checked stock: " + ", ".join(found + lost)
        if name == "create_order":
            return f"🧾 Bill {result['order']} · {result['total']} · {result['when']}"
        if name == "ask_owner":
            return f"🙋 Asked Annachi: {args['note']}"
        return "💬 Replied on WhatsApp"
