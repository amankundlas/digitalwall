import datetime as dt
import json

import pytest

from app import config, server
from app.store import aisle

SECRETS = {"OUT": "https://secret.example/private-abc.ics", "ALBUM": "https://photos.app.goo.gl/hidden", "FRAME_PIN": "4821", "GOOGLE_CLIENT_ID": "client-id-x", "GOOGLE_CLIENT_SECRET": "client-secret-x"}
CFG = """demo: false
photos: {folders: [], google_albums: [ALBUM]}
calendars:
  - {name: Family, type: local}
  - {name: Out, type: ical, url_env: OUT}
  - {name: G, type: google, account: mom}
people: [{name: Maya, stars: 2, reward: Movie}]
"""


@pytest.fixture
def app(make_cfg):
    return server.create_app(make_cfg(CFG, **SECRETS), background=False)


@pytest.fixture
def web(app):
    return app.test_client()


def event(**kw):
    return {"cal": "c0", "title": "Dinner", "date": "2026-03-04", "time": "18:00", "minutes": 60, "all_day": False, "repeat": "never", **kw}


def test_no_secret_in_anything_the_browser_can_ask_for(web):
    web.post("/api/pin", json={"pin": "4821"})
    pages = ["/", "/setup", "/api/state", "/api/events?start=2026-03-04&days=7", "/api/photos", "/api/lists", "/api/chores", "/api/meals?start=2026-03-04", "/api/setup", "/static/wall.js", "/static/common.js"]
    seen = "".join(r.text + str(r.headers) for r in map(web.get, pages))
    seen += web.post("/api/calendar/add", json=event(cal="c1")).text
    for value in ("secret.example", "private-abc", "photos.app.goo.gl/hidden", "4821", "client-secret-x", "client-id-x"):
        assert value not in seen


def test_calendar_changes_need_the_pin_but_lists_do_not(web):
    assert web.post("/api/calendar/add", json=event()).status_code == 401
    assert web.post("/api/lists/add", json={"list": "Groceries", "items": ["Milk, 2 gal"]}).status_code == 200
    assert web.post("/api/pin", json={"pin": "0000"}).status_code == 409
    assert web.post("/api/pin", json={"pin": "4821"}).status_code == 200
    assert web.post("/api/calendar/add", json=event()).status_code == 200
    assert web.get("/api/events?start=2026-03-04&days=1").json["2026-03-04"][0]["title"] == "Dinner"
    assert web.post("/api/calendar/add", json=event(cal="c1")).status_code == 409


def test_guessing_the_pin_locks_it(web):
    for _ in range(5):
        web.post("/api/pin", json={"pin": "0000"})
    r = web.post("/api/pin", json={"pin": "4821"})
    assert r.status_code == 409 and "Wait" in r.json["error"]


def test_the_pin_runs_out(web, monkeypatch):
    web.post("/api/pin", json={"pin": "4821"})
    later = server.time.monotonic() + 301
    monkeypatch.setattr(server.time, "monotonic", lambda: later)
    assert web.post("/api/calendar/add", json=event()).status_code == 401


def test_other_websites_cannot_use_the_frame(web):
    item = {"list": "Groceries", "items": ["x"]}
    assert web.post("/api/lists/add", json=item, headers={"Origin": "http://evil.example"}).status_code == 400
    assert web.post("/api/lists/add", data=json.dumps(item), content_type="text/plain").status_code == 400
    assert web.get("/api/state", headers={"Host": "evil.example"}).status_code == 403
    for host in ("192.168.1.20:8080", "frame.local", "minipc:8080", "[fd00::1]:8080"):
        assert web.get("/health", headers={"Host": host}).status_code == 200


def test_files_outside_the_cache_cannot_be_read(web):
    for path in ("/photo/../frame.db", "/photo/%2e%2e%2fframe.db", "/static/../config.py", "/static/%2e%2e/config.py"):
        assert web.get(path).status_code == 404


@pytest.mark.parametrize("bad", [{"title": " "}, {"date": "soon"}, {"time": "25:00"}, {"minutes": -5}, {"minutes": True}, {"cal": "c9"}])
def test_bad_events_are_refused(web, bad):
    web.post("/api/pin", json={"pin": "4821"})
    assert web.post("/api/calendar/add", json=event(**bad)).status_code in (400, 409)


def test_chores_stars_and_reward(web):
    web.post("/api/chores/add", json={"who": "Maya", "part": "Morning", "name": "Bed", "repeat": "daily"})
    web.post("/api/chores/add", json={"who": "Maya", "part": "Morning", "name": "Dog", "repeat": "once"})
    ids = [c["id"] for c in web.get("/api/chores").json["chores"]]
    for _ in range(2):  # a double tap must not give two stars
        web.post(f"/api/chores/{ids[0]}", json={"done": True})
    assert web.get("/api/chores").json["stars"] == {"Maya": 1}
    assert web.post("/api/stars/use", json={"who": "Maya"}).status_code == 409
    web.post(f"/api/chores/{ids[1]}", json={"done": True})
    assert web.post("/api/stars/use", json={"who": "Maya"}).status_code == 200
    assert web.get("/api/chores").json["stars"] == {"Maya": 0}
    web.post(f"/api/chores/{ids[0]}/remove", json={})
    assert len(web.get("/api/chores").json["chores"]) == 1


def test_chore_repeats(app):
    store, mon = app.frame["store"], dt.date(2026, 3, 2)
    for name, rep in (("d", "daily"), ("w", "weekdays"), ("k", "weekly"), ("o", "once")):
        store.x("INSERT INTO chores(who,part,name,repeat,start) VALUES('Maya','Morning',?,?,?)", name, rep, mon.isoformat())
    names = lambda day: "".join(c["name"] for c in store.chores(day, [])["chores"])
    assert names(mon) == "dwko" and names(mon + dt.timedelta(5)) == "do" and names(mon + dt.timedelta(7)) == "dwko"
    store.tick_chore(4, mon, True)
    assert names(mon) == "dwko" and names(mon + dt.timedelta(1)) == "dw"


def test_meals_and_shopping(web):
    web.post("/api/meals", json={"day": "2026-03-04", "slot": "dinner", "name": "Tacos"})
    web.post("/api/meals/ingredients", json={"name": "Tacos", "items": ["Salsa", "", "Beef"]})
    m = web.get("/api/meals?start=2026-03-04").json
    assert m["days"]["2026-03-04"] == {"dinner": "Tacos"} and m["dishes"]["Tacos"] == ["Salsa", "Beef"]
    for _ in range(2):  # no doubles on the list
        web.post("/api/lists/add", json={"list": "Groceries", "items": m["dishes"]["Tacos"]})
    assert [i["name"] for i in web.get("/api/lists").json[0]["items"]] == ["Beef", "Salsa"]


def test_aisles():
    assert [aisle(x) for x in ("Bananas", "Chicken broth", "Ice cream", "Paper towels", "Peanut butter", "Whatsit")] == ["Produce", "Pantry", "Frozen", "Household", "Pantry", "Other"]


def test_backups_are_kept_for_two_weeks(app):
    store = app.frame["store"]
    store.add_item("Groceries", "Milk")
    for i in range(20):
        store.backup(dt.date(2026, 3, 1) + dt.timedelta(i))
    files = sorted((store.folder / "backups").iterdir())
    assert len(files) == 14 and files[-1].name == "frame-2026-03-20.db"
    import sqlite3
    assert sqlite3.connect(files[-1]).execute("SELECT name FROM items").fetchall() == [("Milk",)]


def test_weather_is_right_offline_and_on_the_change_day(app):
    w, tz = app.frame["weather"], app.frame["weather"].cfg["tz"]
    at = lambda *a: int(dt.datetime(*a, tzinfo=tz).timestamp())
    days = [at(2026, 3, 7), at(2026, 3, 8), at(2026, 3, 9)]
    w.data = {"fetched": 1, "hourly": {"time": [at(2026, 3, 8, 9), at(2026, 3, 8, 10)], "temperature_2m": [41.2, 44.6], "weather_code": [0, 61], "is_day": [1, 1]},
              "daily": {"time": days, "weather_code": [0, 1, 71], "temperature_2m_max": [50, 51, 52], "temperature_2m_min": [30, 31, 32], "sunrise": [t + 7 * 3600 for t in days], "sunset": [t + 17 * 3600 for t in days]}}
    v = w.view(at(2026, 3, 8, 10, 10))
    assert v["now"] == {"temp": 45, "kind": "rain", "day": True} and list(v["days"]) == ["2026-03-07", "2026-03-08", "2026-03-09"]
    assert w.view(at(2026, 3, 9, 23))["now"] is None  # too old to call it "now"


@pytest.mark.parametrize("text,hint", [("nite: {}", "nite"), ("timezone: Mars/Base", "timezone"), ("calendars: [{name: A, type: ical, url_env: 'https://x'}]", "url_env"), ("demo: [", "spacing"), ("clock: 13", "clock")])
def test_mistakes_in_the_settings_are_explained(make_cfg, text, hint):
    with pytest.raises(config.ConfigError) as e:
        make_cfg(text)
    assert hint in str(e.value)


def test_unquoted_times_work(make_cfg):
    assert make_cfg("night: {start: 22:00, end: 06:30}")["night"] == {"enabled": True, "start": "22:00", "end": "06:30"}


def test_sample_mode_starts(make_cfg):
    app = server.create_app(make_cfg("demo: true"), background=False)
    today = dt.datetime.now(app.frame["calendars"].cfg["tz"]).date()
    got = app.test_client().get(f"/api/events?start={today}&days=7").json
    assert sum(map(len, got.values())) > 8


def test_a_person_can_be_added_with_their_own_chores(web, app, make_cfg):
    assert web.post("/api/people/new", json={"name": " Sam ", "stars": 1, "reward": "Park"}).status_code == 200
    sam = web.get("/api/state").json["people"][1]
    assert (sam["name"], sam["goal"], sam["reward"], sam["added"]) == ("Sam", 1, "Park", True)
    assert web.post("/api/chores/add", json={"who": "Sam", "part": "Morning", "name": "Bed", "repeat": "daily"}).status_code == 200
    cid = web.get("/api/chores").json["chores"][0]["id"]
    web.post(f"/api/chores/{cid}", json={"done": True})
    assert web.post("/api/stars/use", json={"who": "Sam"}).status_code == 200
    again = server.create_app(make_cfg(CFG, **SECRETS), background=False).test_client()  # still there after a restart
    assert [p["name"] for p in again.get("/api/state").json["people"]] == ["Maya", "Sam"]
    assert web.post("/api/people/remove", json={"name": "Maya"}).status_code == 404  # belongs to config.yaml
    assert web.post("/api/people/remove", json={"name": "Sam"}).status_code == 200
    assert web.get("/api/chores").json == {**web.get("/api/chores").json, "chores": [], "stars": {"Maya": 0}}


@pytest.mark.parametrize("bad", [{"name": ""}, {"name": "maya"}, {"name": 5}, {"name": "A", "stars": -1}, {"name": "A", "stars": True}, {"name": "A", "stars": "9"}])
def test_bad_people_are_refused(web, bad):
    assert web.post("/api/people/new", json=bad).status_code in (400, 409)
    assert len(web.get("/api/state").json["people"]) == 1


def test_a_list_can_be_added_and_removed(web):
    revs = web.get("/api/state").json["revs"].get("lists", 0)
    assert web.post("/api/lists/new", json={"name": "Camping"}).status_code == 200
    assert web.get("/api/state").json["revs"]["lists"] > revs  # so other screens fetch it
    assert web.post("/api/lists/new", json={"name": "camping"}).status_code == 409
    assert web.post("/api/lists/new", json={"name": "groceries"}).status_code == 409
    assert web.post("/api/lists/add", json={"list": "Camping", "items": ["Tent"]}).status_code == 200
    got = web.get("/api/lists").json
    assert [(x["name"], x["added"], len(x["items"])) for x in got] == [("Groceries", False, 0), ("To-do", False, 0), ("Camping", True, 1)]
    assert web.post("/api/lists/remove", json={"name": "Groceries"}).status_code == 404
    assert web.post("/api/lists/remove", json={"name": "Camping"}).status_code == 200
    web.post("/api/lists/new", json={"name": "Camping"})
    assert web.get("/api/lists").json[2]["items"] == []


def test_sample_mode_does_not_take_google_accounts(make_cfg):
    web = server.create_app(make_cfg("demo: true", GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="shh"), background=False).test_client()
    web.post("/api/pin", json={"pin": "1234"})
    r = web.post("/api/setup/begin", json={"name": "Mom"})
    assert r.status_code == 409 and "demo" in r.json["error"]


def test_games_run_in_a_locked_box(make_cfg):
    import re
    from app.server import GAMES
    c = server.create_app(make_cfg("demo: true\n"), background=False).test_client()
    names = re.findall(r"\['(\w+)', '[^']+', '[^']+', '#\w{6}'\]", (GAMES.parent / "static" / "wall.js").read_text("utf-8"))
    assert len(names) == 8
    for name in names:
        page = c.get("/games/2048/index.html" if name == "2048" else f"/games/{name}.html")
        rules = page.headers["Content-Security-Policy"]
        assert page.status_code == 200 and "sandbox allow-scripts;" in rules and "default-src 'none'" in rules and "connect-src" not in rules and "allow-same-origin" not in rules
        assert c.get(f"/games/art/{name}.svg").status_code == 200
        assert not re.search(r"https?://", page.get_data(as_text=True))
    assert c.get("/games/../config.py").status_code == 404 and c.get("/games/%2e%2e/config.py").status_code == 404
    assert "sandbox" not in c.get("/").headers["Content-Security-Policy"]
