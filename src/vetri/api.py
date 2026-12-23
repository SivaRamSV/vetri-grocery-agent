"""The web API, and the one page the React app lives on."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from importlib import resources
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .auth import COOKIE, LAST_FOR, Auth
from .db import Watcher
from .sample_data import SAMPLES
from .shop import NotFound, Shop, ShopError, TooMany
from .worker import Workers

log = logging.getLogger("vetri")
STATIC = Path(str(resources.files("vetri") / "static"))
OWNER_PROMPT = ("You are Vetri, the AI assistant of Annachi Kadai, a grocery shop in Nagercoil. Answer the owner's "
                "question using only this shop data. If the data doesn't say, say so. Be short (under 70 words) and "
                "specific, with numbers and names. Plain text.\n\nSHOP DATA:\n")


class Login(BaseModel):
    password: str = Field(max_length=200)


class NewMessage(BaseModel):
    customer_id: str = Field(max_length=40)
    text: str = Field(min_length=1, max_length=2000)
    external_id: Optional[str] = Field(default=None, max_length=200)  # the sender's own id, to spot duplicates


class LineState(BaseModel):
    state: Literal["todo", "packed", "missing"]


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def create_app(db, model, agent, auth: Auth, workers=4):
    shop = Shop(db)
    watcher = Watcher(db)
    pool = Workers(shop, agent, workers) if workers else None

    @asynccontextmanager
    async def lifespan(_):
        watcher.start()
        if pool:
            pool.start()
        yield
        if pool:
            await asyncio.to_thread(pool.stop)
        watcher.stop()
        db.close()

    app = FastAPI(title="Vetri", description="The API behind the grocery store's screens.", lifespan=lifespan,
                  docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

    @app.exception_handler(ShopError)
    def shop_said_no(_: Request, e: ShopError):
        code = 404 if isinstance(e, NotFound) else 429 if isinstance(e, TooMany) else 409
        return JSONResponse({"detail": str(e)}, status_code=code)

    # ---------- health checks and login ----------
    @app.get("/healthz", include_in_schema=False)
    def healthy():
        return {"ok": True}

    @app.get("/readyz", include_in_schema=False)
    def ready():
        try:
            db.last_change()
        except Exception:
            log.exception("database check failed")
            raise HTTPException(503, "The database is not reachable")
        return {"ok": True}

    @app.get("/api/session")
    def session(request: Request):
        auth.same_site(request)
        return {"signed_in": auth.signed_in(request), "password_needed": bool(auth.password), "live": model.live,
                "model": model.name}

    @app.post("/api/session")
    def sign_in(login: Login, request: Request, response: Response):
        auth.same_site(request)
        cookie = auth.login(login.password)
        if not cookie:
            raise HTTPException(401, "Wrong password")
        response.set_cookie(COOKIE, cookie, max_age=LAST_FOR, httponly=True, samesite="strict", secure=auth.secure)
        return {"ok": True}

    # ---------- the shop: staff only ----------
    api = APIRouter(prefix="/api", dependencies=[Depends(auth.staff_only)])

    @api.get("/floor")
    def floor():
        return shop.floor()

    @api.get("/customers/{customer_id}/messages")
    def chat(customer_id: str):
        return shop.chat(customer_id)

    @api.post("/messages", status_code=202)
    def new_message(message: NewMessage):
        return {"job_id": shop.receive(message.customer_id, message.text.strip(), message.external_id)}

    @api.post("/orders/{order_id}/take")
    def take(order_id: int):
        shop.take_to_pack(order_id)
        return {"ok": True}

    @api.post("/orders/{order_id}/lines/{position}")
    def mark(order_id: int, position: int, line: LineState):
        shop.mark_line(order_id, position, line.state)
        return {"ok": True}

    @api.post("/orders/{order_id}/packed")
    def packed(order_id: int):
        shop.packed(order_id)
        return {"ok": True}

    @api.post("/orders/{order_id}/send")
    def send(order_id: int):
        shop.send_out(order_id)
        return {"ok": True}

    @api.post("/orders/{order_id}/delivered")
    def delivered(order_id: int):
        shop.delivered(order_id)
        return {"ok": True}

    @api.post("/alerts/{alert_id}/done")
    def alert_done(alert_id: int):
        shop.owner_done(alert_id)
        return {"ok": True}

    @api.get("/report")
    def report():
        return shop.report()

    @api.post("/ask")
    def ask(q: Question):
        if not model.live:
            return {"answer": "Live AI is not connected, so I can't answer questions right now."}
        data = json.dumps(shop.report(), ensure_ascii=False)
        try:
            reply = model.generate(OWNER_PROMPT + data, [{"role": "user", "parts": [{"text": q.question}]}])
        except Exception:
            log.exception("owner question failed")
            raise HTTPException(502, "The AI did not answer. Please try again")
        return {"answer": " ".join(p["text"] for p in reply.parts if p.get("text") and not p.get("thought")).strip()}

    @api.get("/changes")
    async def changes(request: Request):
        """Tells open screens when to refresh (server-sent events)."""
        async def stream():
            sent, quiet_since = None, time.monotonic()
            while not await request.is_disconnected():
                if watcher.latest != sent:
                    sent, quiet_since = watcher.latest, time.monotonic()
                    yield f"data: {sent}\n\n"
                elif time.monotonic() - quiet_since > 20:
                    quiet_since = time.monotonic()
                    yield ": still here\n\n"  # keeps proxies from closing the line
                await asyncio.sleep(0.2)
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"cache-control": "no-cache", "x-accel-buffering": "no"})

    # ---------- for filming and trying it out ----------
    rush_lock = threading.Lock()

    @api.get("/demo")
    def samples():
        return {"samples": SAMPLES}

    @api.post("/demo/rush")
    def rush():
        def send():
            with rush_lock:
                for customer_id, text in SAMPLES.items():
                    try:
                        shop.receive(customer_id, text)
                    except ShopError as e:
                        log.info("rush: %s", e)
                    time.sleep(1.2)
        threading.Thread(target=send, name="rush", daemon=True).start()
        return {"ok": True}

    @api.post("/demo/reset")
    def reset():
        db.reset()
        return {"ok": True}

    app.include_router(api)

    # ---------- the React app ----------
    app.mount("/assets", StaticFiles(directory=STATIC / "assets", check_dir=False), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        return FileResponse(STATIC / "index.html", headers={
            "cache-control": "no-cache", "x-content-type-options": "nosniff", "x-frame-options": "DENY",
            "referrer-policy": "same-origin",
            "content-security-policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"})

    return app
