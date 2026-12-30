"""The web server. Everything the browser can see passes through here, so no link, key or token does."""
import datetime as dt
import hashlib
import hmac
import ipaddress
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, request, send_from_directory

from . import config, sample
from .calendars import Calendars, EditError
from .google_auth import Accounts
from .home import Home, HomeError, SampleHome
from .net import FetchError
from .photos import ORDERS, Photos
from .store import Store
from .weather import Weather

log = logging.getLogger("frame")
STATIC = Path(__file__).parent / "static"
GAMES = Path(__file__).parent / "games"
# Games run on their own: no reading or changing anything on the wall, no storage and no other addresses.
GAME_RULES = "sandbox allow-scripts; default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
HOME_NAMES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain")
UNLOCK = 300
SECONDS = (15, 30, 60, 300)


class Pin:
    """Checked here, not in the browser. Five wrong tries lock it for five minutes."""

    def __init__(self, pin):
        self.pin, self.tokens, self.misses, self.until, self.lock = pin, {}, 0, 0, threading.Lock()

    def open(self, text):
        with self.lock:
            now = time.monotonic()
            if now < self.until:
                raise EditError("Too many wrong tries. Wait 5 minutes.")
            if not self.pin:
                raise EditError("Set FRAME_PIN in .env first.")
            if not hmac.compare_digest(str(text).encode(), self.pin.encode()):
                self.misses += 1
                if self.misses >= 5:
                    self.misses, self.until = 0, now + UNLOCK
                raise EditError("That PIN is not right.")
            self.misses = 0
            token = secrets.token_urlsafe(24)
            self.tokens = {t: e for t, e in self.tokens.items() if e > now}
            self.tokens[token] = now + UNLOCK
            return token

    def left(self, token, touch=False):
        with self.lock:
            left = self.tokens.get(token or "", 0) - time.monotonic()
            if left > 0 and touch:
                self.tokens[token], left = time.monotonic() + UNLOCK, UNLOCK
            return max(0, round(left))


def host_ok(host, allowed):
    """Blocks web pages elsewhere that point their own name at this machine (DNS rebinding)."""
    name = (urlparse("//" + host).hostname or "").lower()
    if name in allowed or "." not in name and ":" not in name and name or name.endswith(HOME_NAMES):
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def text(data, key, limit=120, need=True):
    value = data.get(key, "")
    if not isinstance(value, str):
        abort(400)
    value = " ".join(value.split())[:limit]
    if need and not value:
        raise ValueError("Type a name first.")
    return value


def day(value):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        abort(400)


def new_event(data):
    all_day = data.get("all_day") is True
    minutes = data.get("minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 0 <= minutes <= 60 * 24 * 60:
        abort(400)
    clock = None
    if not all_day:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(data.get("time"))):
            abort(400)
        clock = dt.time.fromisoformat(data["time"])
    return {"title": text(data, "title", 200), "date": day(data.get("date")), "time": clock, "minutes": minutes, "all_day": all_day, "repeat": data.get("repeat", "never")}


def create_app(cfg, background=True):
    if cfg["demo"]:
        # Samples are placed around today, so a day-old set is replaced. Real data lives elsewhere.
        mark = cfg["data"] / "seeded"
        today = dt.datetime.now(cfg["tz"]).date()
        if not mark.exists() or mark.read_text() != today.isoformat():
            for f in ("frame.db", "frame.db-wal", "frame.db-shm"):
                (cfg["data"] / f).unlink(missing_ok=True)
            store = Store(cfg["data"])
            sample.fill(store, today)
            mark.write_text(today.isoformat())
        else:
            store = Store(cfg["data"])
    else:
        store = Store(cfg["data"])
    accounts = Accounts(cfg)
    calendars, photos, weather, pin = Calendars(cfg, store, accounts), Photos(cfg, store), Weather(cfg, store), Pin(cfg["pin"])
    house = (SampleHome if cfg["demo"] and not cfg["home_assistant"]["url"] else Home)(cfg, store)
    boot = secrets.token_hex(4)
    version = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(STATIC.glob("*.*")))).hexdigest()[:10]
    allowed = {str(h).lower() for h in cfg["allowed_hosts"]}
    set_people = [{"name": p["name"], "color": p["color"], "goal": p.get("stars") or 0, "reward": p.get("reward") or "", "added": False} for p in cfg["people"]]
    set_lists = [str(n) for n in cfg["lists"]]

    # People, lists and Google accounts come from config.yaml, plus any added on the frame itself.
    def extra(key):
        return store.settings().get(key, [])

    def people():
        have = {p["name"].lower() for p in set_people}
        return set_people + [{**p, "added": True} for p in extra("people") if p["name"].lower() not in have]

    def lists():
        have = {n.lower() for n in set_lists}
        return set_lists + [n for n in extra("lists") if n.lower() not in have]

    def free_color(used):
        return next((c for c in config.PALETTE if c not in used), config.PALETTE[len(used) % len(config.PALETTE)])

    def new_name(data, taken, what):
        name = text(data, "name", 30)
        if name.lower() in {t.lower() for t in taken}:
            raise EditError(f"There is already a {what} called {name}.")
        return name

    for a in [] if cfg["demo"] else extra("google"):
        calendars.add_google(a["account"], a["name"], a["color"])
        accounts.names = sorted({*accounts.names, a["account"]})

    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.frame = {"store": store, "calendars": calendars, "photos": photos, "weather": weather, "accounts": accounts, "pin": pin, "home": house}
    local_now = lambda: dt.datetime.now(cfg["tz"])

    @app.before_request
    def guard():
        if not host_ok(request.host, allowed):
            return "This address is not allowed. Add it to allowed_hosts in config.yaml.", 403
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("Origin")
            if not request.is_json or (origin and urlparse(origin).netloc != request.host) or not isinstance(request.get_json(silent=True), dict):
                abort(400)

    @app.after_request
    def headers(r):
        r.headers["Content-Security-Policy"] = GAME_RULES if request.path.startswith("/games/") else "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers.setdefault("Cache-Control", "no-store")
        return r

    @app.errorhandler(EditError)
    @app.errorhandler(HomeError)
    @app.errorhandler(FetchError)
    @app.errorhandler(ValueError)
    def friendly(e):
        if type(e) is ValueError and str(e) != "Type a name first.":
            log.error("Unexpected value problem at %s", request.path, exc_info=e)
            return jsonify(error="That did not work. Try again."), 400
        return jsonify(error=str(e)), 409

    @app.errorhandler(LookupError)
    def missing(e):
        return jsonify(error="That is no longer there."), 404

    def unlocked(touch=True):
        if not pin.left(request.cookies.get("frame_pin"), touch=touch):
            abort(401)

    def may_watch(eid):
        if house.locked(eid):
            unlocked(touch=False)  # pictures refresh by themselves, so they must not keep it unlocked

    # --- pages and files
    def page(name):
        html = (STATIC / name).read_text("utf-8").replace("{v}", version)
        return app.response_class(html, mimetype="text/html")

    app.add_url_rule("/", "home", lambda: page("index.html"))
    app.add_url_rule("/setup", "setup", lambda: page("setup.html"))
    app.add_url_rule("/health", "health", lambda: jsonify(ok=True))

    @app.get("/games/<path:name>")
    def game_file(name):
        r = send_from_directory(GAMES, name)
        r.headers["Cache-Control"] = "no-cache"
        if name.endswith(".woff2"):
            r.headers["Access-Control-Allow-Origin"] = "*"  # a sandboxed page counts as another site, and fonts need this
        return r

    @app.get("/static/<path:name>")
    def static_file(name):
        r = send_from_directory(STATIC, name)
        r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if request.args.get("v") == version or name.startswith("fonts/") else "no-cache"
        if name.startswith("fonts/"):
            r.headers["Access-Control-Allow-Origin"] = "*"
        return r

    @app.get("/photo/<name>")
    def photo(name):
        if not re.fullmatch(r"[0-9a-f]{24}(-blur)?\.jpg", name):
            abort(404)
        r = send_from_directory(photos.cache, name)
        r.headers["Cache-Control"] = "public, max-age=604800, immutable"
        return r

    # --- reading
    @app.get("/api/state")
    def state():
        saved, now = store.settings(), local_now()
        google = [c.status() for c in calendars.all if c.spec["type"] == "google"]
        sync = [c.status() for c in calendars.all if c.spec["type"] == "ical"]
        if google:
            bad = [g for g in google if g["error"]]
            sync.insert(0, {"name": "Google calendars", "fetched": min((g["fetched"] or 0 for g in bad or google), default=0) or None, "error": bad[0]["error"] if bad else None})
        return jsonify(
            boot=boot, version=version, now=round(time.time() * 1000), today=now.date().isoformat(), tz=cfg["timezone"], clock=cfg["clock"], demo=cfg["demo"],
            revs=store.revs, theme=saved.get("theme", cfg["display"]["theme"]), seconds=saved.get("seconds", cfg["photos"]["seconds"]), order=saved.get("order", "mixed"),
            night=cfg["night"], idle=cfg["display"]["idle_minutes"], crossfade=cfg["display"]["crossfade"], hide_mouse=cfg["display"]["hide_mouse"],
            weather=weather.view(), sync=[*sync, *photos.status(), weather.status(), *([house.status()] if house.on else [])], devices=house.on, alerts=bool(house.on and house.alerts), people=people(), lists=lists(),
            calendars=[{"key": c.key, "name": c.name, "color": c.spec["color"], "edit": bool(c.can_edit)} for c in calendars.all],
            pin_set=bool(cfg["pin"]), unlocked=pin.left(request.cookies.get("frame_pin")))

    @app.get("/api/events")
    def events():
        count = request.args.get("days", 7, int)
        if not 1 <= count <= 62:
            abort(400)
        return jsonify(calendars.days(day(request.args.get("start")), count))

    app.add_url_rule("/api/photos", "slides", lambda: jsonify(photos.slides(local_now().date(), store.settings().get("order", "mixed"))))
    app.add_url_rule("/api/lists", "lists", lambda: jsonify([{**l, "added": l["name"] not in set_lists} for l in store.lists(lists())]))
    app.add_url_rule("/api/chores", "chores", lambda: jsonify(store.chores(local_now().date(), people())))
    app.add_url_rule("/api/meals", "meals", lambda: jsonify(store.meals(day(request.args.get("start")))))

    # --- open to anyone at home
    @app.post("/api/settings")
    def settings():
        data = request.json
        if data.get("theme") in ("auto", "light", "dark"):
            store.set("theme", data["theme"])
        if data.get("seconds") in SECONDS:
            store.set("seconds", data["seconds"])
        if data.get("order") in ORDERS:
            store.set("order", data["order"])
            store.bump("photos")
        return jsonify(ok=True)

    @app.post("/api/lists/add")
    def add_items():
        name, items = request.json.get("list"), request.json.get("items")
        if name not in lists() or not isinstance(items, list) or not 0 < len(items) <= 100:
            abort(400)
        for item in items:
            store.add_item(name, text({"x": item}, "x"))
        return jsonify(ok=True)

    @app.post("/api/lists/new")
    def new_list():
        with store.lock:
            name = new_name(request.json, lists(), "list")
            if len(lists()) >= 20:
                raise EditError("There is no room for more lists.")
            store.set("lists", [*extra("lists"), name])
            store.bump("lists")
        return jsonify(ok=True)

    @app.post("/api/lists/remove")
    def remove_list():  # only lists added here; the others belong to config.yaml
        name = request.json.get("name")
        with store.lock:
            if name in set_lists or name not in extra("lists"):
                raise LookupError
            store.set("lists", [n for n in extra("lists") if n != name])
            store.x("DELETE FROM history WHERE list=?", name)
            store.x("DELETE FROM items WHERE list=?", name, rev="lists")
        return jsonify(ok=True)

    @app.post("/api/people/new")
    def new_person():
        d = request.json
        goal = d.get("stars", 0)
        if not isinstance(goal, int) or isinstance(goal, bool) or not 0 <= goal <= 1000:
            abort(400)
        with store.lock:
            now = people()
            name = new_name(d, [p["name"] for p in now], "person")
            if len(now) >= 20:
                raise EditError("There is no room for more people.")
            store.set("people", [*extra("people"), {"name": name, "color": free_color([p["color"] for p in now]), "goal": goal, "reward": text(d, "reward", 60, need=False)}])
            store.bump("chores")
        return jsonify(ok=True)

    @app.post("/api/people/remove")
    def remove_person():
        name = request.json.get("name")
        with store.lock:
            if not any(p["name"] == name and p["added"] for p in people()):
                raise LookupError
            store.set("people", [p for p in extra("people") if p["name"] != name])
            store.x("UPDATE chores SET removed=1 WHERE who=?", name, rev="chores")
        return jsonify(ok=True)

    @app.post("/api/lists/item/<int:n>")
    def tick_item(n):
        if not store.x("UPDATE items SET done=? WHERE id=?", int(request.json.get("done") is True), n, rev="lists").rowcount:
            raise LookupError
        return jsonify(ok=True)

    @app.post("/api/lists/clear")
    def clear_items():
        store.x("DELETE FROM items WHERE done=1", rev="lists")
        return jsonify(ok=True)

    @app.post("/api/chores/add")
    def add_chore():
        d = request.json
        if d.get("who") not in {p["name"] for p in people()} or d.get("part") not in ("Morning", "Afternoon", "Evening") or d.get("repeat") not in ("once", "daily", "weekdays", "weekly"):
            abort(400)
        store.x("INSERT INTO chores(who,part,name,repeat,start) VALUES(?,?,?,?,?)", d["who"], d["part"], text(d, "name"), d["repeat"], (day(d["start"]) if d.get("start") else local_now().date()).isoformat(), rev="chores")
        return jsonify(ok=True)

    @app.post("/api/chores/<int:n>")
    def tick_chore(n):
        store.tick_chore(n, local_now().date(), request.json.get("done") is True)
        return jsonify(ok=True)

    @app.post("/api/chores/<int:n>/remove")
    def remove_chore(n):
        store.x("UPDATE chores SET removed=1 WHERE id=?", n, rev="chores")  # stars already earned stay
        return jsonify(ok=True)

    @app.post("/api/stars/use")
    def use_stars():
        person = next((p for p in people() if p["name"] == request.json.get("who") and p["goal"]), None)
        if not person:
            abort(400)
        with store.lock:
            if store.chores(local_now().date(), people())["stars"][person["name"]] < person["goal"]:
                return jsonify(error="Not enough stars yet."), 409
            store.x("INSERT INTO redeemed(who,stars,day) VALUES(?,?,?)", person["name"], person["goal"], local_now().date().isoformat(), rev="chores")
        return jsonify(ok=True)

    @app.post("/api/meals")
    def set_meal():
        d = request.json
        if d.get("slot") not in ("breakfast", "lunch", "dinner"):
            abort(400)
        store.set_meal(day(d.get("day")).isoformat(), d["slot"], text(d, "name", need=False))
        return jsonify(ok=True)

    @app.post("/api/meals/ingredients")
    def ingredients():
        d = request.json
        if not isinstance(d.get("items"), list) or len(d["items"]) > 60:
            abort(400)
        store.set_ingredients(text(d, "name"), [t for i in d["items"] if (t := text({"x": i}, "x", need=False))])
        return jsonify(ok=True)

    # --- lights, thermostats, locks and cameras
    @app.get("/api/home")
    def home_devices():
        house.refresh(age=3)
        return jsonify(house.view())

    app.add_url_rule("/api/home/alert", "home_alert", lambda: jsonify(house.latest()))

    @app.post("/api/home/act")
    def home_act():
        d = request.json
        eid, action = str(d.get("id")), str(d.get("action"))
        if house.needs_pin(eid, action):
            unlocked()
        house.act(eid, action, d.get("value"))
        return jsonify(house.view())

    @app.get("/api/home/picture/<eid>")
    def home_picture(eid):
        may_watch(eid)
        try:
            body, kind = house.picture(eid)
        except FetchError:
            abort(404)
        return app.response_class(body, mimetype=kind)

    @app.get("/api/home/live/<eid>")
    def live_options(eid):
        may_watch(eid)
        return jsonify(house.live_options(eid))

    @app.post("/api/home/live/<eid>")
    def live_start(eid):
        may_watch(eid)
        offer = request.json.get("offer")
        if not isinstance(offer, str) or not offer.startswith("v=0"):
            abort(400)
        return jsonify(house.live_start(eid, offer))

    @app.post("/api/home/live/stop")
    def live_stop():
        house.live_stop(str(request.json.get("live")))
        return jsonify(ok=True)

    # --- PIN: calendar changes and sign-in
    @app.post("/api/pin")
    def unlock():
        r = jsonify(ok=True)
        r.set_cookie("frame_pin", pin.open(request.json.get("pin", "")), max_age=86400, httponly=True, samesite="Strict")
        return r

    def writable(key):
        cal = calendars.by_key.get(key)
        if not cal or not cal.can_edit:
            raise EditError("That calendar is view-only here.")
        return cal

    @app.post("/api/calendar/add")
    def add_event():
        unlocked()
        writable(request.json.get("cal")).create(new_event(request.json))
        return jsonify(ok=True)

    @app.post("/api/calendar/change")
    def change_event():
        unlocked()
        key, _, eid = str(request.json.get("id")).partition("|")
        cal, target, new = writable(key), writable(request.json.get("cal")), new_event(request.json)
        if cal is not target:
            if request.json.get("repeats"):
                raise EditError("A repeating event cannot change calendar here.")
            eid = cal.move(eid, target)
        target.update(eid, new)
        return jsonify(ok=True)

    @app.get("/api/setup")
    def setup_info():
        unlocked()
        out = []
        for name in accounts.names:
            nick = next((a["name"] for a in extra("google") if a["account"] == name), None)
            row = {"name": nick or name, "account": name, "added": bool(nick), "signed_in": accounts.signed_in(name), "calendars": [], "error": None}
            if row["signed_in"]:
                try:
                    row["calendars"] = accounts.calendars(name)
                except FetchError as e:
                    row["error"] = str(e)
            out.append(row)
        found, ringers, trouble = [], [], None
        if cfg["home_assistant"]["url"]:
            try:
                found, ringers = house.everything()
            except (FetchError, ValueError, KeyError) as e:
                trouble = str(e) if isinstance(e, FetchError) else "Home Assistant's answer could not be read"
        return jsonify(ready=accounts.ready, demo=cfg["demo"], accounts=out, home={"on": bool(cfg["home_assistant"]["url"]), "devices": found, "alerts": ringers, "error": trouble})

    @app.post("/api/setup/begin")
    def begin():
        unlocked()
        if "name" not in request.json:
            return jsonify(url=accounts.begin(request.json.get("account")))
        if cfg["demo"]:
            raise EditError("Set demo: false in config.yaml first. Sample data is replaced every day.")
        return jsonify(url=accounts.begin(accounts.propose(new_name(request.json, [c.name for c in calendars.all], "calendar"))))

    @app.post("/api/setup/remove")
    def remove_account():
        unlocked()
        name = request.json.get("account")
        with store.lock:
            if not any(a["account"] == name for a in extra("google")):
                raise LookupError
            store.set("google", [a for a in extra("google") if a["account"] != name])
            calendars.drop(f"g-{name}")
            if not any(c.spec.get("account") == name for c in calendars.all):  # config.yaml may use it too
                accounts.forget(name)
        return jsonify(ok=True)

    def signed_in(name):
        nick = accounts.adding.pop(name, None)
        if nick and name not in accounts.names:
            with store.lock:
                color = free_color([c.spec["color"] for c in calendars.all])
                store.set("google", [*extra("google"), {"account": name, "name": nick, "color": color}])
                accounts.names = sorted([*accounts.names, name])
                c = calendars.add_google(name, nick, color)
            if background:
                keep_fresh(c)
                return
        for c in calendars.all:
            if c.spec.get("account") == name:
                threading.Thread(target=c.refresh, daemon=True).start()

    @app.post("/api/setup/finish")
    def finish():
        unlocked()
        signed_in(accounts.finish_url(str(request.json.get("address", ""))))
        return jsonify(ok=True)

    @app.get("/auth/google/callback")
    def callback():  # reached only when the browser runs on the frame's own machine; the one-time state protects it
        try:
            signed_in(accounts.finish(request.args.get("state", ""), request.args.get("code", "")))
        except FetchError as e:
            log.warning("Google sign-in did not finish: %s", e)
        return redirect("/setup")

    def keep_fresh(c):
        def job():
            if c not in calendars.all:
                raise Finished
            return c.refresh()
        every(cfg["calendar_refresh_minutes"] * 60, job)

    if background:
        for c in calendars.all:
            if c.spec["type"] != "local":
                keep_fresh(c)
        every(900, weather.refresh)
        every(300, photos.scan_folders)
        if house.on:
            every(300, house.refresh)
            if house.alerts:
                every(5, house.listen)
        if photos.albums:
            every(3600, photos.scan_albums)
        every(3600, lambda: store.backup(local_now().date()) or True)
    return app


class Finished(Exception):
    """Raised by a background job that is no longer needed."""


def every(seconds, *jobs):
    """Each job gets its own thread, so one slow feed never holds up another. Failures are retried sooner."""
    def loop(job):
        wait = 60
        while True:
            try:
                ok = job()
            except Finished:
                return
            except Exception:
                log.exception("A background job failed; it will be tried again.")
                ok = False
            wait = 60 if ok else min(wait * 2, 900)
            time.sleep(seconds if ok else min(wait, seconds))
    for job in jobs:
        threading.Thread(target=loop, args=(job,), daemon=True).start()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = config.load()
    except config.ConfigError as e:
        raise SystemExit(f"\nPlease fix this setting:\n  {e}\n")
    from waitress import serve
    log.info("Family frame is ready on port %s%s.", cfg["port"], " with sample data" if cfg["demo"] else "")
    serve(create_app(cfg), host="0.0.0.0", port=cfg["port"], threads=8, ident=None)


if __name__ == "__main__":
    main()
