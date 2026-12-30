"""Existing Google calendars on two accounts, against a pretend Google."""
import datetime as dt
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from app import calendars, google_auth
from app.store import Store

SCHOOL = "school@group.calendar.google.com"
CFG = f"""demo: false
calendars:
  - {{name: Mom, type: google, account: mom}}
  - {{name: School, type: google, account: mom, calendar_id: "{SCHOOL}"}}
  - {{name: Dad, type: google, account: dad}}
"""


@pytest.fixture
def google(monkeypatch):
    today = dt.date.today()
    day = lambda n: (today + dt.timedelta(days=n)).isoformat()
    fake = type("Fake", (), {})()
    fake.down, fake.calls, fake.today, fake.expired = False, [], today, False
    fake.db = {
        ("mom", "primary"): [{"id": "a_1", "recurringEventId": "a", "summary": "Piano", "start": {"dateTime": day(1) + "T21:00:00Z"}, "end": {"dateTime": day(1) + "T22:00:00Z"}},
                             {"id": "b", "summary": "Trip", "start": {"date": day(0)}, "end": {"date": day(3)}},
                             {"id": "no", "summary": "Declined", "attendees": [{"self": True, "responseStatus": "declined"}], "start": {"date": day(0)}, "end": {"date": day(1)}}],
        ("mom", SCHOOL): [{"id": "s", "summary": "No school", "start": {"date": day(2)}, "end": {"date": day(3)}}],
        ("dad", "primary"): [{"id": "d", "summary": "Dentist", "start": {"dateTime": day(0) + "T15:00:00Z"}, "end": {"dateTime": day(0) + "T16:00:00Z"}}],
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def out(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def go(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            url = urlparse(self.path)
            fake.calls.append((self.command, url.path))
            if fake.down:
                return self.out(503, {})
            if url.path == "/token":
                q = parse_qs(body.decode())
                if fake.expired:
                    return self.out(400, {"error": "invalid_grant"})
                who = (q.get("code") or q["refresh_token"])[0].split("-")[0]
                return self.out(200, {"access_token": who, "refresh_token": who + "-r", "expires_in": 3600, "scope": google_auth.SCOPES})
            who = self.headers["Authorization"].split()[1]
            if url.path == "/list":
                return self.out(200, {"items": [{"id": c, "summary": c, "accessRole": "reader" if c == SCHOOL else "owner"} for w, c in fake.db if w == who]})
            parts = [unquote(x) for x in url.path.split("/")]
            events = fake.db.get((who, parts[2]))
            if events is None:
                return self.out(404, {})
            if self.command == "GET":
                return self.out(200, {"accessRole": "reader" if parts[2] == SCHOOL else "owner", "items": events})
            new = json.loads(body)
            if self.command == "POST":
                events.append({"id": "n", **new})
                return self.out(200, events[-1])
            event = next(x for x in events if x["id"] == parts[4])
            event.update({k: {a: b for a, b in v.items() if b is not None} if isinstance(v, dict) else v for k, v in new.items()})
            self.out(200, event)
        do_GET = do_POST = do_PATCH = go

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(google_auth.Accounts, "TOKEN", base + "/token")
    monkeypatch.setattr(google_auth.Accounts, "LIST", base + "/list")
    monkeypatch.setattr(calendars.Google, "API", base)
    yield fake
    server.shutdown()


@pytest.fixture
def ready(google, make_cfg):
    cfg = make_cfg(CFG, GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="shh")
    accounts = google_auth.Accounts(cfg)
    for who in accounts.names:
        state = parse_qs(urlparse(accounts.begin(who)).query)["state"][0]
        accounts.finish_url(f"http://127.0.0.1:8080/auth/google/callback?state={state}&code={who}-code")
    c = calendars.Calendars(cfg, Store(cfg["data"]), accounts)
    assert all(x.refresh() for x in c.all)
    return google, cfg, accounts, c


def new(today, **kw):
    return {"title": "Added", "date": today, "time": dt.time(9, 30), "minutes": 60, "all_day": False, "repeat": "never", **kw}


def titles(c, today):
    return sorted({e["title"] for es in c.days(today, 4).values() for e in es})


def test_existing_calendars_show_and_view_only_ones_stay_so(ready):
    google, _, accounts, c = ready
    assert titles(c, google.today) == ["Dentist", "No school", "Piano", "Trip"]
    assert [x["id"] for x in accounts.calendars("mom")] == ["primary", SCHOOL]
    assert [x.can_edit for x in c.all] == [True, False, True]


def test_add_and_change_reach_google_and_nothing_is_ever_deleted(ready):
    google, _, _, c = ready
    c.all[2].create(new(google.today, repeat="weekly"))
    made = google.db["dad", "primary"][-1]
    assert made["recurrence"] == ["RRULE:FREQ=WEEKLY"] and made["start"]["timeZone"] == "America/New_York"
    c.all[0].update("a_1", new(google.today, title="Piano moved"))
    assert "Piano moved" in titles(c, google.today)
    assert all(m != "DELETE" for m, _ in google.calls)


def test_offline_keeps_events_and_says_an_add_failed(ready):
    google, cfg, _, c = ready
    before, google.down = c.days(google.today, 4), True
    assert not c.all[0].refresh() and c.days(google.today, 4) == before
    again = calendars.Calendars(cfg, Store(cfg["data"]), google_auth.Accounts(cfg))
    assert again.days(google.today, 4) == before
    with pytest.raises(calendars.EditError):
        c.all[0].create(new(google.today))


def test_withdrawn_sign_in_asks_for_a_new_one(ready):
    google, cfg, _, _ = ready
    google.expired = True
    c = calendars.Calendars(cfg, Store(cfg["data"]), google_auth.Accounts(cfg))
    assert not c.all[0].refresh() and "sign in to Google again" in c.all[0].error


def test_sign_in_link_works_once_and_holds_no_secret(google, make_cfg):
    accounts = google_auth.Accounts(make_cfg(CFG, GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="shh"))
    url = accounts.begin("mom")
    assert "shh" not in url
    state = parse_qs(urlparse(url).query)["state"][0]
    accounts.finish(state, "mom-code")
    with pytest.raises(google_auth.FetchError):
        accounts.finish(state, "mom-code")


def test_an_account_is_added_by_nickname_on_the_setup_page(google, make_cfg):
    from app import server
    env = {"GOOGLE_CLIENT_ID": "id", "GOOGLE_CLIENT_SECRET": "shh", "FRAME_PIN": "4821"}
    web = server.create_app(make_cfg("demo: false", **env), background=False).test_client()
    assert web.post("/api/setup/begin", json={"name": "Mom"}).status_code == 401
    web.post("/api/pin", json={"pin": "4821"})
    names = lambda w: [(c["key"], c["name"]) for c in w.get("/api/state").json["calendars"]]

    def add(nick, code):
        url = web.post("/api/setup/begin", json={"name": nick}).json["url"]
        assert names(web) == before  # nothing is kept until Google says yes
        state = parse_qs(urlparse(url).query)["state"][0]
        return web.post("/api/setup/finish", json={"address": f"http://127.0.0.1:8080/auth/google/callback?state={state}&code={code}"})

    before = []
    assert add("Mom", "mom-code").status_code == 200
    before = [("g-mom", "Mom")]
    assert add("Dad’s work", "dad-code").status_code == 200
    assert names(web) == [("g-mom", "Mom"), ("g-dad-s-work", "Dad’s work")]
    assert web.post("/api/setup/begin", json={"name": "mom"}).status_code == 409
    rows = web.get("/api/setup").json["accounts"]
    assert {r["name"]: (r["account"], r["signed_in"], r["added"]) for r in rows} == {"Mom": ("mom", True, True), "Dad’s work": ("dad-s-work", True, True)}

    app = server.create_app(make_cfg("demo: false", **env), background=False)  # still there after a restart
    again = app.test_client()
    assert names(again) == [("g-mom", "Mom"), ("g-dad-s-work", "Dad’s work")]
    assert all(c.refresh() for c in app.frame["calendars"].all)
    assert titles(app.frame["calendars"], google.today) == ["Dentist", "Piano", "Trip"]

    assert again.post("/api/setup/remove", json={"account": "mom"}).status_code == 401
    again.post("/api/pin", json={"pin": "4821"})
    assert again.post("/api/setup/remove", json={"account": "mom"}).status_code == 200
    assert names(again) == [("g-dad-s-work", "Dad’s work")] and not app.frame["accounts"].signed_in("mom")
    assert all(m != "DELETE" for m, _ in google.calls)


def test_a_removed_calendar_stops_refreshing(monkeypatch):
    from app import server
    calls, done = [], threading.Event()

    def job():
        calls.append(1)
        if len(calls) == 2:
            done.set()
            raise server.Finished
        return True
    monkeypatch.setattr(server.time, "sleep", lambda s: None)
    server.every(1, job)
    assert done.wait(5)
    done.wait(0.05)
    assert len(calls) == 2
