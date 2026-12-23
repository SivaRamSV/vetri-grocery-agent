"""Workers take messages from the queue and run the agent on them. Run as many as you need."""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("vetri")


class Workers:
    def __init__(self, shop, agent, count=4, idle=0.3):
        self.shop, self.agent, self.idle = shop, agent, idle
        self._stop = threading.Event()
        self._threads = [threading.Thread(target=self._work, name=f"worker-{n + 1}", daemon=True) for n in range(count)]
        self._threads.append(threading.Thread(target=self._housekeeping, name="housekeeping", daemon=True))

    def start(self):
        for t in self._threads:
            t.start()

    def stop(self, wait=20):
        """Take no new work, and give running jobs a moment to finish."""
        self._stop.set()
        deadline = time.monotonic() + wait
        for t in self._threads:
            t.join(timeout=max(0, deadline - time.monotonic()))

    def _work(self):
        while not self._stop.is_set():
            try:
                job = self.shop.claim_job()
                if job:
                    started = time.monotonic()
                    self.agent.handle(job)
                    log.info("job %s handled in %.1fs", job["id"], time.monotonic() - started)
                else:
                    self._stop.wait(self.idle)
            except Exception:  # e.g. the database is restarting
                log.exception("worker problem, trying again")
                self._stop.wait(2)

    def _housekeeping(self):
        while not self._stop.is_set():
            try:
                if self.shop.rescue_jobs():
                    log.warning("gave unfinished jobs to the owner")
                self.shop.start_due_orders()
                with self.shop.db.read() as c:
                    old = c.one("SELECT id FROM changes WHERE at < ? LIMIT 1", int(time.time()) - 86400)
                if old:
                    with self.shop.db.write() as c:
                        c.run("DELETE FROM changes WHERE at < ?", int(time.time()) - 3600)
            except Exception:
                log.exception("housekeeping problem, trying again")
            self._stop.wait(15)
