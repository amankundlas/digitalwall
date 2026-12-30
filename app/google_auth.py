"""Google sign-in. Keys and tokens stay on the server; the browser only ever sees Google's own sign-in address."""
import base64
import hashlib
import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import parse_qs, urlencode, urlparse

from .net import FetchError, fetch, load_json, save

log = logging.getLogger("frame.google")
SCOPES = "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/calendar.calendarlist.readonly https://www.googleapis.com/auth/calendar.calendars.readonly"


class Accounts:
    AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN = "https://oauth2.googleapis.com/token"
    LIST = "https://www.googleapis.com/calendar/v3/users/me/calendarList"

    def __init__(self, cfg):
        self.cfg, self.folder = cfg, cfg["data"] / "google"
        self.names = sorted({c["account"] for c in cfg["calendars"] if c["type"] == "google"})
        self.lock, self.access, self.pending = threading.RLock(), {}, {}
        self.adding = {}  # accounts being added on the setup page: {account: nickname}, until sign-in finishes

    @property
    def ready(self):
        return bool(self.cfg["google_client_id"] and self.cfg["google_client_secret"])

    @property
    def redirect(self):
        return f"http://127.0.0.1:{self.cfg['port']}/auth/google/callback"

    def signed_in(self, name):
        return bool((load_json(self.folder / f"{name}.json") or {}).get("refresh_token"))

    def propose(self, nickname):
        """A short account name for a nickname typed on the setup page. Nothing is kept until sign-in works."""
        base = re.sub(r"[^a-z0-9]+", "-", nickname.lower()).strip("-")[:30] or "account"
        with self.lock:
            name, n = base, 2
            while name in self.names or self.adding.get(name, nickname) != nickname:
                name, n = f"{base}-{n}", n + 1
            self.adding[name] = nickname
        return name

    def forget(self, name):
        with self.lock:
            self.names = [n for n in self.names if n != name]
            self.access.pop(name, None)
            (self.folder / f"{name}.json").unlink(missing_ok=True)

    def begin(self, name):
        if name not in self.names and name not in self.adding:
            raise FetchError("that account is not in config.yaml")
        if not self.ready:
            raise FetchError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are missing from .env")
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v[2] > time.time()}
            self.pending[state] = (name, verifier, time.time() + 900)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return self.AUTH + "?" + urlencode({"client_id": self.cfg["google_client_id"], "redirect_uri": self.redirect, "response_type": "code", "scope": SCOPES, "access_type": "offline",
                                            "prompt": "consent select_account", "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})

    def finish_url(self, address):
        query = parse_qs(urlparse(address.strip()).query)
        return self.finish(query.get("state", [""])[0], query.get("code", [""])[0])

    def finish(self, state, code):
        with self.lock:
            name, verifier, expires = self.pending.pop(state, (None, None, 0))
        if not name or expires < time.time():
            raise FetchError("this sign-in has expired; start again")
        if not code:
            raise FetchError("Google did not approve the sign-in; start again")
        got = self._token({"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect, "code_verifier": verifier})
        if not got.get("refresh_token"):
            raise FetchError("Google sent no lasting key; start again")
        if "calendar.events" not in got.get("scope", ""):
            raise FetchError("calendar access was not ticked on Google's page; start again and tick every box")
        save(self.folder / f"{name}.json", json.dumps({"refresh_token": got["refresh_token"]}).encode())
        with self.lock:
            self.access[name] = (got["access_token"], time.time() + got.get("expires_in", 3600) - 120)
        log.info("Google account '%s' is signed in.", name)
        return name

    def _token(self, data):
        body, r = fetch(self.TOKEN, "POST", ok=(200, 400, 401), data={**data, "client_id": self.cfg["google_client_id"], "client_secret": self.cfg["google_client_secret"]})
        try:
            got = json.loads(body)
        except ValueError:
            raise FetchError("Google's answer could not be read") from None
        if r.status_code != 200:
            raise FetchError({"invalid_grant": "sign in to Google again on the setup page", "invalid_client": "the Google client ID or secret in .env is wrong"}.get(got.get("error"), "Google refused the sign-in"))
        return got

    def _bearer(self, name, fresh=False):
        with self.lock:
            token, expires = self.access.get(name, (None, 0))
            if token and expires > time.time() and not fresh:
                return token
            saved = load_json(self.folder / f"{name}.json")
            if not saved:
                raise FetchError("not signed in to Google yet; open the setup page")
            got = self._token({"grant_type": "refresh_token", "refresh_token": saved["refresh_token"]})
            self.access[name] = (got["access_token"], time.time() + got.get("expires_in", 3600) - 120)
            return got["access_token"]

    def call(self, name, method, url, **kw):
        for attempt in (0, 1):
            headers = {"Authorization": "Bearer " + self._bearer(name, fresh=attempt == 1)}
            body, r = fetch(url, method, ok=(200, 204, 400, 401, 403, 404, 410), headers=headers, **kw)
            if r.status_code == 401 and attempt == 0:
                continue
            if r.status_code in (200, 204):
                try:
                    return json.loads(body) if body else {}
                except ValueError:
                    raise FetchError("Google's answer could not be read") from None
            raise FetchError({401: "sign in to Google again on the setup page", 403: "Google says this account may not do that", 404: "Google could not find that calendar or event", 410: "that event was already removed"}.get(r.status_code, "Google did not accept the request"))

    def calendars(self, name):
        got = self.call(name, "GET", self.LIST, params={"maxResults": 250})
        return [{"id": c["id"], "name": c.get("summaryOverride") or c.get("summary", ""), "editable": c.get("accessRole") in ("owner", "writer")} for c in got.get("items", [])]
