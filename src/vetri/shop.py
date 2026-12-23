"""The shop's rules: stock, bills, packing and delivery. There is no AI in this file.

The agent reaches the shop only through tools.py, and tools.py can only do what this file allows.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta

from .db import IST

WHEN = {"urgent": "Urgent", "today_before_6pm": "Before 6 pm", "today": "Today evening",
        "tomorrow_morning": "Tomorrow 7 am"}
OWNER_LIMIT_PAISE = 5000 * 100  # bigger bills need the owner's okay
LEASE_SECONDS = 300             # how long a worker may be silent before its job goes to the owner
MAX_WAITING = 5                 # messages one customer can have in the queue

YES = re.compile(r"\b(ok|okay|sari|seri|yes|anuppu\w*|podunga|send|fine|parava\w*)\b", re.IGNORECASE)
NO = re.compile(r"\b(no|vendam|vendaam|venaam|cancel|stop)\b", re.IGNORECASE)


class ShopError(Exception):
    """A rule said no. The text is safe to show to people and to the model."""


class NotFound(ShopError):
    pass


class TooMany(ShopError):
    pass


def now():
    return datetime.now(IST)


def stamp():
    return now().isoformat(timespec="seconds")


def order_no(order_id):
    return f"O{order_id}"


def rupees(paise):
    whole, part = divmod(int(paise), 100)
    text = str(whole)
    if len(text) > 3:  # Indian commas: 1,23,456
        head, tail = text[:-3], text[-3:]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        text = ",".join(groups + [tail])
    return f"₹{text}.{part:02d}" if part else f"₹{text}"


def amount(milli, unit):
    if unit == "kg" and 0 < milli < 1000:
        return f"{milli} g"
    plural = "s" if milli > 1000 and unit != "kg" else ""
    return f"{milli / 1000:g} {unit}{plural}"


class Shop:
    def __init__(self, db):
        self.db = db

    # ---------- what the agent can look up ----------
    def order_history(self, customer_id):
        """No address or phone number: the agent doesn't need them."""
        with self.db.read() as c:
            person = c.one("SELECT name, area, usual, last_week FROM customers WHERE id = ?", customer_id)
            if not person:
                raise NotFound("No such customer")
            products = {p["id"]: p for p in c.all("SELECT id, name, unit FROM products")}
            recent = []
            for o in c.all("SELECT id FROM orders WHERE customer_id = ? AND status != 'cancelled' "
                           "ORDER BY id DESC LIMIT 3", customer_id):
                lines = c.all("SELECT product_id, name, qty_milli FROM order_lines WHERE order_id = ? ORDER BY position",
                              o["id"])
                recent.append({"order": order_no(o["id"]), "items": [
                    {"item_id": x["product_id"], "name": x["name"], "qty": x["qty_milli"] / 1000} for x in lines]})

        def items(raw):
            return [{"item_id": i, "name": products[i]["name"], "qty": q, "unit": products[i]["unit"]}
                    for i, q in json.loads(raw)]

        return {"name": person["name"], "area": person["area"], "usual_order": items(person["usual"]),
                "last_week_order": items(person["last_week"]), "recent_orders": recent}

    def search(self, query):
        words = query.lower().split()
        with self.db.read() as c:
            products = c.all("SELECT * FROM products ORDER BY position")
        exact = [p for p in products if words and all(w in p["name"].lower() for w in words)]
        loose = [p for p in products if any(len(w) > 3 and w in p["name"].lower() for w in words)]
        return [{"item_id": p["id"], "name": p["name"], "price_rupees": p["price_paise"] / 100, "unit": p["unit"],
                 "in_stock": p["stock_milli"] / 1000} for p in (exact or loose)]

    # ---------- messages in and out ----------
    def receive(self, customer_id, text, external_id=None):
        """Save a customer's message and queue it for the agent. Returns the job's id.

        WhatsApp can deliver the same message twice. The second copy finds the first one and changes nothing.
        The id is None when no agent is needed, for example when the customer answers a yes/no question.
        """
        with self.db.write() as c:
            if not c.one("SELECT id FROM customers WHERE id = ?" + c.for_update, customer_id):
                raise NotFound("No such customer")
            if external_id:
                seen = c.one("SELECT m.id, j.id AS job_id FROM messages m LEFT JOIN jobs j ON j.message_id = m.id "
                             "WHERE m.external_id = ?", external_id)
                if seen:
                    return seen["job_id"]
            waiting = c.one("SELECT count(*) AS n FROM jobs WHERE customer_id = ? AND status = 'queued'", customer_id)
            if waiting["n"] >= MAX_WAITING:
                raise TooMany("Too many messages at once. Please wait a moment")
            message_id = c.insert("messages", external_id=external_id, customer_id=customer_id, sender="customer",
                                  text=text, at=stamp())
            if self._answer_to_question(c, customer_id, text):
                return None
            return c.insert("jobs", message_id=message_id, customer_id=customer_id, status="queued", at=stamp())

    @staticmethod
    def _say(c, customer_id, text):
        c.insert("messages", customer_id=customer_id, sender="shop", text=text, at=stamp())

    # ---------- the queue ----------
    def claim_job(self):
        """Take the oldest waiting job. Safe with many workers: no job is taken twice, and one customer's
        messages are handled one at a time, in order."""
        with self.db.read() as c:  # look first, so idle workers don't write
            if not c.one("SELECT id FROM jobs WHERE status = 'queued' LIMIT 1"):
                return None
        lock = " FOR UPDATE OF j SKIP LOCKED" if self.db.postgres else ""
        with self.db.write() as c:
            job = c.one(
                "SELECT j.id FROM jobs j WHERE j.status = 'queued' AND NOT EXISTS ("
                "  SELECT 1 FROM jobs b WHERE b.customer_id = j.customer_id AND "
                "  (b.status = 'working' OR (b.status = 'queued' AND b.id < j.id))"
                ") ORDER BY j.id LIMIT 1" + lock)
            if not job:
                return None
            c.run("UPDATE jobs SET status = 'working', lease_until = ? WHERE id = ?",
                  int(time.time()) + LEASE_SECONDS, job["id"])
            return c.one("SELECT j.id, j.customer_id, cu.name, cu.area, m.text FROM jobs j "
                         "JOIN messages m ON m.id = j.message_id JOIN customers cu ON cu.id = j.customer_id "
                         "WHERE j.id = ?", job["id"])

    def rescue_jobs(self):
        """A worker died in the middle of a job. Give it to the owner: running it again could send things twice."""
        with self.db.read() as c:
            lost = c.all("SELECT id FROM jobs WHERE status = 'working' AND lease_until < ?", int(time.time()))
        for job in lost:
            self.hand_over(job["id"], "The system stopped while handling this message. Please check it.")
        return len(lost)

    @staticmethod
    def _working_job(c, job_id):
        """Every change the agent makes comes through here, so a worker that lost its job can't change anything."""
        job = c.one("SELECT id, customer_id, status FROM jobs WHERE id = ?" + c.for_update, job_id)
        if not job or job["status"] != "working":
            raise ShopError("This message is no longer being handled here")
        return job

    def progress(self, job_id, understood=None, model="", tokens_in=0, tokens_out=0):
        with self.db.write() as c:
            self._working_job(c, job_id)
            c.run("UPDATE jobs SET lease_until = ?, model = ?, tokens_in = tokens_in + ?, tokens_out = tokens_out + ? "
                  "WHERE id = ?", int(time.time()) + LEASE_SECONDS, model, tokens_in, tokens_out, job_id)
            if understood:
                c.run("UPDATE jobs SET understood = ? WHERE id = ? AND understood = ''", understood, job_id)

    def note(self, job_id, text, tool=None, args=None, result=None, ms=None):
        def dump(x):
            return None if x is None else json.dumps(x, ensure_ascii=False)

        with self.db.write() as c:
            c.insert("steps", job_id=job_id, text=text, tool=tool, args=dump(args), result=dump(result), ms=ms,
                     at=stamp())

    def finish(self, job_id, summary):
        with self.db.write() as c:
            self._working_job(c, job_id)
            open_question = c.one("SELECT id FROM alerts WHERE job_id = ? AND done = 0 LIMIT 1", job_id)
            c.run("UPDATE jobs SET status = ?, summary = ?, finished_at = ? WHERE id = ?",
                  "needs_owner" if open_question else "done", summary, stamp(), job_id)

    def hand_over(self, job_id, why):
        """Stop the agent on this job and put a person on it."""
        with self.db.write() as c:
            changed = c.run("UPDATE jobs SET status = 'needs_owner', finished_at = ? WHERE id = ? AND status = 'working'",
                            stamp(), job_id)
            if changed:
                c.insert("alerts", job_id=job_id, note=why)
                self._step(c, job_id, f"⚠️ {why}")

    def owner_done(self, alert_id):
        with self.db.write() as c:
            alert = c.one("SELECT job_id FROM alerts WHERE id = ?" + c.for_update, alert_id)
            if not alert:
                raise NotFound("No such alert")
            c.run("UPDATE alerts SET done = 1 WHERE id = ?", alert_id)
            if not c.one("SELECT id FROM alerts WHERE job_id = ? AND done = 0 LIMIT 1", alert["job_id"]):
                c.run("UPDATE jobs SET status = 'done' WHERE id = ? AND status = 'needs_owner'", alert["job_id"])

    # ---------- what the agent can change ----------
    def reply(self, job_id, text):
        with self.db.write() as c:
            self._say(c, self._working_job(c, job_id)["customer_id"], text)

    def ask_owner(self, job_id, note):
        with self.db.write() as c:
            self._working_job(c, job_id)
            c.insert("alerts", job_id=job_id, note=note)

    def create_order(self, job_id, items, when):
        """Make the bill and reserve the stock, together or not at all. items is a list of (product_id, thousandths)."""
        wanted = {}
        for product_id, milli in items:
            wanted[product_id] = wanted.get(product_id, 0) + milli
        if not wanted:
            raise ShopError("The order has no items")
        fingerprint = json.dumps([when, sorted(wanted.items())])
        with self.db.write() as c:
            job = self._working_job(c, job_id)
            # The model may repeat a call. The same order for the same message is billed once.
            same = c.one("SELECT id, total_paise FROM orders WHERE job_id = ? AND fingerprint = ?", job_id, fingerprint)
            if same:
                return {"order": order_no(same["id"]), "total": rupees(same["total_paise"]), "when": WHEN[when],
                        "note": "already created"}
            products = {}
            for product_id in sorted(wanted):  # always the same order, so two bills can't block each other
                products[product_id] = c.one("SELECT * FROM products WHERE id = ?" + c.for_update, product_id)
            lines, total = [], 0
            for product_id, milli in wanted.items():
                p = products[product_id]
                if not p:
                    raise ShopError(f"Unknown item {product_id}")
                if p["unit"] != "kg" and milli % 1000:
                    raise ShopError(f"{p['name']} is sold in whole {p['unit']}s")
                if p["stock_milli"] < milli:
                    raise ShopError(f"Not enough {p['name']}: only {amount(p['stock_milli'], p['unit'])} left")
                cost = (p["price_paise"] * milli + 500) // 1000
                total += cost
                lines.append((p, milli, cost))
            if total > OWNER_LIMIT_PAISE:
                raise ShopError(f"This bill is {rupees(total)}. Anything above {rupees(OWNER_LIMIT_PAISE)} "
                                "needs the owner's okay")
            later = when == "tomorrow_morning"
            order_id = c.insert(
                "orders", job_id=job_id, customer_id=job["customer_id"], fingerprint=fingerprint, deliver_when=when,
                due_on=str(now().date() + timedelta(days=int(later))), status="scheduled" if later else "packing",
                total_paise=total, at=stamp())
            for p, milli, _ in lines:
                c.run("UPDATE products SET stock_milli = stock_milli - ? WHERE id = ?", milli, p["id"])
            c.many("order_lines", ("order_id", "position", "product_id", "name", "unit", "shelf", "qty_milli",
                                   "amount_paise"),
                   [(order_id, n, p["id"], p["name"], p["unit"], p["shelf"], milli, cost)
                    for n, (p, milli, cost) in enumerate(lines)])
        return {"order": order_no(order_id), "total": rupees(total), "when": WHEN[when],
                "note": "The customer gets the final bill on WhatsApp once it is packed"}

    # ---------- packing and delivery ----------
    @staticmethod
    def _order(c, order_id, status):
        o = c.one("SELECT * FROM orders WHERE id = ?" + c.for_update, order_id)
        if not o:
            raise NotFound("No such order")
        if o["status"] != status:
            raise ShopError(f"{order_no(order_id)} has already moved on ({o['status']})")
        return o

    @staticmethod
    def _step(c, job_id, text):
        c.insert("steps", job_id=job_id, text=text, at=stamp())

    def start_due_orders(self):
        """Orders for a later day join the packing queue when that day comes."""
        today = str(now().date())
        with self.db.read() as c:
            due = c.one("SELECT id FROM orders WHERE status = 'scheduled' AND due_on <= ? LIMIT 1", today)
        if due:
            with self.db.write() as c:
                c.run("UPDATE orders SET status = 'packing' WHERE status = 'scheduled' AND due_on <= ?", today)

    def take_to_pack(self, order_id):
        with self.db.write() as c:
            if self._order(c, order_id, "packing")["being_packed"]:
                raise ShopError("Someone is already packing this")
            c.run("UPDATE orders SET being_packed = 1 WHERE id = ?", order_id)

    def mark_line(self, order_id, position, state):
        with self.db.write() as c:
            self._order(c, order_id, "packing")
            if not c.run("UPDATE order_lines SET state = ? WHERE order_id = ? AND position = ?",
                         state, order_id, position):
                raise NotFound("No such item on this order")

    def packed(self, order_id):
        """Tell the customer exactly what was packed. If something is missing, ask before sending the rest."""
        with self.db.write() as c:
            o = self._order(c, order_id, "packing")
            name = c.one("SELECT name FROM customers WHERE id = ?", o["customer_id"])["name"]
            lines = c.all("SELECT * FROM order_lines WHERE order_id = ? ORDER BY position", order_id)
            if any(x["state"] == "todo" for x in lines):
                raise ShopError("Tick every item first")
            have = [x for x in lines if x["state"] == "packed"]
            missing = [x for x in lines if x["state"] == "missing"]
            for x in sorted(missing, key=lambda x: x["product_id"]):  # the shelf is empty, whatever the records say
                c.run("UPDATE products SET stock_milli = 0 WHERE id = ?", x["product_id"])
            total = sum(x["amount_paise"] for x in have)
            bill, gone = rupees(total), ", ".join(x["name"] for x in missing)
            packed_list = "\n".join(f"{x['name']} {amount(x['qty_milli'], x['unit'])}" for x in have)
            if missing:
                self._step(c, o["job_id"], f"⚠️ Not on the shelf: {gone}. Stock set to 0")
            if not missing:
                status = "ready"
                text = f"{name}, unga order pack aayiduchu ✅\n{packed_list}\nBill {bill}. Seekiram veetuku varum 🛵"
                self._step(c, o["job_id"], f"💬 Packed. Sent {name} the bill ({bill})")
            elif have:
                status = "confirm"
                text = (f"{name}, {gone} inniku illa 🙏\nMatha ellaam pack aayiduchu:\n{packed_list}\n"
                        f"Bill {bill}. Anuppalaamaa?")
                self._step(c, o["job_id"], f"💬 Asked {name}: send the rest for {bill}?")
            else:
                status = "cancelled"
                text = f"{name}, sorry 🙏 {gone} inniku kadaila illa. Vandha udane solrom."
                self._step(c, o["job_id"], f"💬 Nothing was available. Told {name}")
            c.run("UPDATE orders SET status = ?, total_paise = ? WHERE id = ?", status, total, order_id)
            self._say(c, o["customer_id"], text)

    def _answer_to_question(self, c, customer_id, text):
        """'Send the rest?' only needs a yes or a no, so it is handled here without the AI."""
        no = bool(NO.search(text))
        yes = bool(YES.search(text)) and not no
        o = c.one("SELECT * FROM orders WHERE customer_id = ? AND status = 'confirm' ORDER BY id LIMIT 1"
                  + c.for_update, customer_id) if yes or no else None
        if not o:
            return False
        if yes:
            c.run("UPDATE orders SET status = 'ready' WHERE id = ?", o["id"])
            self._say(c, customer_id, f"Sari! Anuppurom. Bill {rupees(o['total_paise'])} 🛵")
            self._step(c, o["job_id"], "💬 Customer said yes. Moved to delivery")
        else:
            c.run("UPDATE orders SET status = 'cancelled' WHERE id = ?", o["id"])
            for x in c.all("SELECT product_id, qty_milli FROM order_lines WHERE order_id = ? AND state = 'packed' "
                           "ORDER BY product_id", o["id"]):
                c.run("UPDATE products SET stock_milli = stock_milli + ? WHERE id = ?", x["qty_milli"], x["product_id"])
            self._say(c, customer_id, "Sari, cancel panniten. Vera edhaavadhu venumna sollunga 🙏")
            self._step(c, o["job_id"], "💬 Customer said no. Cancelled, items back in stock")
        return True

    def send_out(self, order_id):
        with self.db.write() as c:
            o = self._order(c, order_id, "ready")
            c.run("UPDATE orders SET status = 'out', out_at = ? WHERE id = ?", stamp(), order_id)
            self._say(c, o["customer_id"], f"Unga order kelambiduchu 🛵 {rupees(o['total_paise'])} ready-aa vechikonga.")
            self._step(c, o["job_id"], "🛵 Out for delivery")

    def delivered(self, order_id):
        with self.db.write() as c:
            o = self._order(c, order_id, "out")
            c.run("UPDATE orders SET status = 'delivered' WHERE id = ?", order_id)
            self._say(c, o["customer_id"], "Delivered ✓ Nandri! 🙏")
            self._step(c, o["job_id"], "✅ Delivered")

    # ---------- what the screens show ----------
    def floor(self):
        """The counter, packing and delivery screens: recent messages, open orders, today's orders and stock."""
        with self.db.read() as c:
            jobs = c.all("SELECT j.id, j.customer_id, j.status, j.understood, j.at, m.text AS message FROM jobs j "
                         "JOIN messages m ON m.id = j.message_id ORDER BY j.id DESC LIMIT 50")
            orders = c.all("SELECT id, job_id, customer_id, deliver_when, status, being_packed, total_paise, at, out_at "
                           "FROM orders WHERE status IN ('scheduled', 'packing', 'confirm', 'ready', 'out') OR at >= ? "
                           "ORDER BY id", f"{now().date()}T00:00:00+05:30")
            steps = self._grouped(c, "SELECT job_id, id, text, tool, args, result, ms FROM steps "
                                     "WHERE job_id IN ({}) ORDER BY id", "job_id", [j["id"] for j in jobs])
            alerts = self._grouped(c, "SELECT job_id, id, note FROM alerts WHERE done = 0 AND job_id IN ({}) ORDER BY id",
                                   "job_id", [j["id"] for j in jobs])
            lines = self._grouped(c, "SELECT order_id, position, name, unit, shelf, qty_milli, state FROM order_lines "
                                     "WHERE order_id IN ({}) ORDER BY order_id, position", "order_id",
                                  [o["id"] for o in orders])
            products = c.all("SELECT id, name, unit, shelf, stock_milli FROM products ORDER BY position")
            customers = c.all("SELECT id, name, area, address, landmark, phone, color, (SELECT text FROM messages m "
                              "WHERE m.customer_id = customers.id ORDER BY m.id DESC LIMIT 1) AS last_message "
                              "FROM customers ORDER BY id")
        for j in jobs:
            j["alerts"], j["steps"] = alerts.get(j["id"], []), steps.get(j["id"], [])
            for s in j["steps"]:
                s["args"], s["result"] = (json.loads(s[k]) if s[k] else None for k in ("args", "result"))
        for o in orders:
            o.update(number=order_no(o["id"]), when=WHEN[o["deliver_when"]], total=rupees(o["total_paise"]),
                     being_packed=bool(o["being_packed"]), lines=lines.get(o["id"], []))
            for x in o["lines"]:
                x["amount"] = amount(x.pop("qty_milli"), x["unit"])
        for p in products:
            p["low"] = p["stock_milli"] <= 3000
            p["stock"] = amount(p.pop("stock_milli"), p["unit"])
        billed = [o for o in orders if o["status"] != "cancelled"]
        today = {"bills": rupees(sum(o["total_paise"] for o in billed)), "orders": len(billed),
                 "delivered": sum(o["status"] == "delivered" for o in orders),
                 "cash": rupees(sum(o["total_paise"] for o in orders if o["status"] == "delivered"))}
        return {"jobs": jobs, "orders": orders, "products": products, "customers": customers, "today": today}

    @staticmethod
    def _grouped(c, sql, key, ids):
        groups = {}
        if ids:
            for row in c.all(sql.format(", ".join("?" * len(ids))), *ids):
                groups.setdefault(row.pop(key), []).append(row)
        return groups

    def chat(self, customer_id):
        with self.db.read() as c:
            messages = c.all("SELECT id, sender, text, at FROM messages WHERE customer_id = ? ORDER BY id DESC LIMIT 50",
                             customer_id)
            busy = c.one("SELECT id FROM jobs WHERE customer_id = ? AND status IN ('queued', 'working') LIMIT 1",
                         customer_id)
        return {"messages": messages[::-1], "typing": bool(busy)}

    def report(self):
        """The owner's page. Last year comes from past_sales, today's agent numbers from the jobs table."""
        today = now().date()
        month_ago, two_ago = str(today - timedelta(days=30)), str(today - timedelta(days=60))
        with self.db.read() as c:
            months = c.all("SELECT substr(day, 1, 7) AS month, sum(amount_paise) AS paise FROM past_sales "
                           "GROUP BY substr(day, 1, 7) ORDER BY month DESC LIMIT 12")[::-1]
            year = c.one("SELECT sum(amount_paise) AS paise, count(DISTINCT customer) AS customers FROM past_sales")
            recent = c.one("SELECT sum(amount_paise) AS paise FROM past_sales WHERE day >= ?", month_ago)["paise"] or 0
            before = c.one("SELECT sum(amount_paise) AS paise FROM past_sales WHERE day >= ? AND day < ?",
                           two_ago, month_ago)["paise"] or 0
            top = c.all("SELECT product, unit, sum(qty_milli) AS milli, sum(amount_paise) AS paise FROM past_sales "
                        "WHERE day >= ? GROUP BY product, unit ORDER BY paise DESC LIMIT 6", month_ago)
            people = c.all("SELECT customer, area, count(DISTINCT bill) AS orders, sum(amount_paise) AS paise, "
                           "max(day) AS last_day FROM past_sales GROUP BY customer, area ORDER BY paise DESC LIMIT 30")
            jobs = c.all("SELECT status, tokens_in, tokens_out, at, finished_at FROM jobs WHERE at >= ?",
                         f"{today}T00:00:00+05:30")
            asked = c.one("SELECT count(DISTINCT a.job_id) AS n FROM alerts a JOIN jobs j ON j.id = a.job_id "
                          "WHERE j.at >= ?", f"{today}T00:00:00+05:30")["n"]
            low = c.all("SELECT name, unit, stock_milli FROM products WHERE stock_milli <= 6000 ORDER BY stock_milli")
        took = [(datetime.fromisoformat(j["finished_at"]) - datetime.fromisoformat(j["at"])).total_seconds()
                for j in jobs if j["finished_at"]]
        return {
            "months": [{"month": m["month"], "paise": m["paise"], "sales": rupees(m["paise"])} for m in months],
            "year": rupees(year["paise"] or 0), "customer_count": year["customers"], "last_30_days": rupees(recent),
            "growth": round((recent / before - 1) * 100) if before else 0,
            "top": [{"name": t["product"], "sold": amount(t["milli"], t["unit"]), "paise": t["paise"],
                     "sales": rupees(t["paise"])} for t in top],
            "customers": [{"name": p["customer"], "area": p["area"], "orders": p["orders"], "spent": rupees(p["paise"]),
                           "last_order": p["last_day"]} for p in people],
            "low_stock": [{"name": p["name"], "left": amount(p["stock_milli"], p["unit"])} for p in low],
            "agent": {"messages": len(jobs), "finished": len(took), "asked_owner": asked,
                      "seconds": round(sum(took) / len(took), 1) if took else None,
                      "tokens": sum(j["tokens_in"] + j["tokens_out"] for j in jobs)},
        }
