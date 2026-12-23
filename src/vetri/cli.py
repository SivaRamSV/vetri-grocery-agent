"""The command line: vetri serve, vetri worker, vetri reset."""
from __future__ import annotations

import argparse
import logging
import signal
import socket
import sys
import threading
import webbrowser

from . import __version__
from .agent import Agent
from .auth import LOCAL, Auth
from .config import Settings
from .db import Database
from .models import GeminiModel, ModelError, SampleModel
from .shop import Shop
from .worker import Workers

log = logging.getLogger("vetri")


def choose_model(settings):
    if settings.mode not in ("auto", "live", "samples"):
        sys.exit("VETRI_MODE must be auto, live or samples")
    if settings.mode != "samples":
        try:
            return GeminiModel.from_gcloud(settings.project, settings.location, settings.model)
        except ModelError as e:
            if settings.mode == "live":
                sys.exit(f"Can't start live AI: {e}")
            log.warning("Live AI is off: %s", e)
            log.warning("Only the sample messages will work.")
    return SampleModel(settings.sample_delay)


def free_port(host, port):
    """The asked-for port, or the next free one."""
    for p in range(port, port + 20):
        with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    sys.exit(f"No free port between {port} and {port + 19}")


def serve(args, settings):
    import uvicorn

    from .api import create_app
    if args.host not in LOCAL:
        if not settings.password:
            sys.exit("Others can reach this address, so set VETRI_PASSWORD first.")
        if not settings.secret:
            log.warning("VETRI_SECRET is not set: everyone is signed out when the server restarts.")
    model = choose_model(settings)
    db = Database(settings.database_url)
    auth = Auth(settings.password, settings.secret, settings.secure_cookie)
    app = create_app(db, model, Agent(Shop(db), model), auth, 0 if args.no_worker else settings.workers)
    port = free_port(args.host, args.port) if args.host in LOCAL else args.port
    url = f"http://localhost:{port}"
    log.info("Vetri is running at %s (%s, %s)", url, model.name, "PostgreSQL" if db.postgres else "SQLite")
    if args.open:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(app, host=args.host, port=port, log_level="warning", timeout_graceful_shutdown=2)


def worker(_, settings):
    model = choose_model(settings)
    db = Database(settings.database_url)
    pool = Workers(Shop(db), Agent(Shop(db), model), settings.workers)
    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.set())
    pool.start()
    log.info("%d workers are waiting for messages (%s)", settings.workers, model.name)
    stop.wait()
    log.info("Finishing what's running...")
    pool.stop()
    db.close()


def reset(_, settings):
    db = Database(settings.database_url)
    db.reset()
    db.close()
    log.info("The sample shop is fresh again.")


def main():
    parser = argparse.ArgumentParser(prog="vetri", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    s = commands.add_parser("serve", help="run the web app, with workers inside it")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--no-worker", action="store_true", help="only the web app; run 'vetri worker' separately")
    s.add_argument("--open", action="store_true", help="open the browser")
    s.set_defaults(run=serve)
    commands.add_parser("worker", help="run only the workers").set_defaults(run=worker)
    commands.add_parser("reset", help="empty the shop and load the sample data again").set_defaults(run=reset)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args.run(args, Settings())
