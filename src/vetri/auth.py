"""Staff login: one password and a signed cookie. With no password set, only this computer may connect."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

COOKIE = "vetri_session"
LAST_FOR = 12 * 3600
LOCAL = {"localhost", "127.0.0.1", "::1"}


class Auth:
    def __init__(self, password="", secret="", secure=False):
        self.password, self.secure = password, secure
        self._secret = (secret or secrets.token_hex(32)).encode()
        self._wrong, self._lock = [], threading.Lock()

    def _sign(self, expires):
        return hmac.new(self._secret, f"{expires}:{self.password}".encode(), hashlib.sha256).hexdigest()

    def login(self, password):
        """Returns a cookie, or None. Ten wrong tries in a minute locks the door for the rest of that minute."""
        with self._lock:
            self._wrong = [t for t in self._wrong if t > time.time() - 60]
            if len(self._wrong) >= 10:
                raise HTTPException(429, "Too many wrong tries. Wait a minute")
            if not hmac.compare_digest(password.encode(), self.password.encode()):
                self._wrong.append(time.time())
                return None
        expires = int(time.time()) + LAST_FOR
        return f"{expires}.{self._sign(expires)}"

    def signed_in(self, request: Request):
        if not self.password:
            return True
        expires, _, mark = request.cookies.get(COOKIE, "").partition(".")
        return expires.isdigit() and int(expires) > time.time() and hmac.compare_digest(mark, self._sign(int(expires)))

    def same_site(self, request: Request):
        """Other websites open in the same browser must not be able to use this app."""
        host = urlsplit("//" + request.headers.get("host", "")).hostname
        if not self.password and host not in LOCAL:
            raise HTTPException(403, "Open the app from http://localhost")
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403, "This request came from another website")

    def staff_only(self, request: Request):
        self.same_site(request)
        if not self.signed_in(request):
            raise HTTPException(401, "Please sign in")
