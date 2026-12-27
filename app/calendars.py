"""One class per kind of calendar. Each keeps its last good copy on disk and serves that when a feed fails."""
import datetime as dt
import hashlib
import json
import logging
import threading
import time
import uuid

import icalendar

from . import ical
from .net import FetchError, fetch, load_json, save

log = logging.getLogger("frame.calendars")
RULES = {"daily": "FREQ=DAILY", "weekly": "FREQ=WEEKLY", "monthly": "FREQ=MONTHLY"}


class EditError(Exception):
    """A message for the person at the screen."""


class Base:
    can_edit = False

    def __init__(self, spec, cfg, store):
        self.spec, self.cfg, self.store = spec, cfg, store
        self.key, self.name, self.tz = spec["key"], spec["name"], cfg["tz"]
        self.lock = threading.RLock()
        self.error, self.fetched, self.version, self.memo = None, None, 0, {}

    def refresh(self):
        """Fetch, check and only then replace what we have. True if it worked."""
        try:
            self._fetch()
            self.error, self.fetched = None, time.time()
            return True
        except (FetchError, ValueError) as e:
            self.error = str(e) if isinstance(e, FetchError) else "the answer was not a calendar"
            log.warning("Calendar '%s' not updated: %s. Showing the last good copy.", self.name, self.error)
            return False

    def _changed(self):
        with self.lock:
            self.version, self.memo = self.version + 1, {}
        self.store.bump("events")

    def events(self, start, end):
        with self.lock:
            if (start, end) not in self.memo:
                if len(self.memo) > 8:
                    self.memo.clear()
                self.memo[start, end] = self._events(start, end)
            return self.memo[start, end]

    def status(self):
        return {"name": self.name, "fetched": self.fetched, "error": self.error}


class ICal(Base):
    """Read-only private link: iCloud, Outlook, Google's secret address, schools, sports."""

    def __init__(self, *a):
        super().__init__(*a)
        self.url = self.spec.get("url", "")
        if self.url.lower().startswith("webcal://"):
            self.url = "https://" + self.url[9:]
        # A new link must not show the old link's events, so the file name follows the link.
        tag = hashlib.sha256(self.url.encode()).hexdigest()[:16]
        self.file = self.cfg["data"] / "cache" / f"ical-{tag}.ics"
        self.calendar = None
        try:
            self.calendar = ical.parse(self.file.read_bytes())
            self.fetched = self.file.stat().st_mtime
        except (OSError, ValueError):
            pass

    def _fetch(self):
        if not self.url:
            raise FetchError(f"{self.spec['url_env']} is empty in .env")
        if not self.url.lower().startswith(("https://", "http://")):
            raise FetchError(f"{self.spec['url_env']} in .env is not a web link")
        data, _ = fetch(self.url)
        calendar = ical.parse(data)
        # Expanding once proves the file is usable before it replaces the good copy.
        today = dt.datetime.now(self.tz).date()
        try:
            ical.expand(calendar, today, today + dt.timedelta(days=7), self.tz)
        except Exception:
            raise ValueError("unusable") from None
        try:
            same = self.file.read_bytes() == data
        except OSError:
            same = False
        save(self.file, data)
        if not same or self.calendar is None:
            self.calendar = calendar
            self._changed()

    def _events(self, start, end):
        if self.calendar is None:
            return []
        return [{**e, "id": f"{e['uid']}/{e['start'].isoformat()}", "repeats": bool(e["rid"])} for e in ical.expand(self.calendar, start, end, self.tz)]


class Local(Base):
    """Kept on the frame itself. Used by the samples, and for events that should stay off your phones."""

    def __init__(self, *a):
        super().__init__(*a)
        self.can_edit = self.spec.get("edit", True)
        self.fetched = time.time()

    def _fetch(self):
        pass

    def _rows(self):
        return self.store.q("SELECT * FROM events WHERE cal=? ORDER BY id", self.name)

    def _ics(self):
        cal = icalendar.Calendar()
        for r in self._rows():
            ev = icalendar.Event()
            ev.add("uid", r["uid"])
            ev.add("summary", r["title"])
            first, last = self._span(r["start"], r["minutes"], r["all_day"])
            ev.add("dtstart", first)
            ev.add("dtend", last)
            if r["rrule"]:
                ev.add("rrule", icalendar.vRecur.from_ical(r["rrule"]))
            if r["recurrence_id"]:
                rid = r["recurrence_id"]
                ev.add("recurrence-id", dt.date.fromisoformat(rid) if len(rid) == 10 else dt.datetime.fromisoformat(rid).astimezone(self.tz))
            cal.add_component(ev)
        return cal

    def _span(self, start, minutes, all_day):
        if all_day:
            first = dt.date.fromisoformat(start[:10])
            return first, first + dt.timedelta(days=max(1, round(minutes / 1440)))
        first = dt.datetime.fromisoformat(start).replace(tzinfo=self.tz)
        return first, add_minutes(first, minutes)

    def _events(self, start, end):
        repeating = {r["uid"] for r in self._rows() if r["rrule"]}
        out = []
        for e in ical.expand(self._ics(), start, end, self.tz):
            rep = e["uid"] in repeating
            # rid is the occurrence's original start, which stays the same if it is moved later
            out.append({**e, "id": f"{e['uid']}/{(e['rid'] or e['start'].isoformat()) if rep else ''}", "repeats": rep})
        return out

    def create(self, new):
        self.store.x("INSERT INTO events(cal,uid,title,start,minutes,all_day,rrule) VALUES(?,?,?,?,?,?,?)", self.name, uuid.uuid4().hex, new["title"], start_text(new), new["minutes"], int(new["all_day"]), RULES.get(new["repeat"], ""))
        self._changed()

    def update(self, eid, new):
        uid, _, rid = eid.partition("/")
        if not self.store.q("SELECT id FROM events WHERE cal=? AND uid=? AND recurrence_id=''", self.name, uid):
            raise LookupError
        if rid:
            self.store.x("INSERT INTO events(cal,uid,recurrence_id,title,start,minutes,all_day) VALUES(?,?,?,?,?,?,?) ON CONFLICT(cal,uid,recurrence_id) DO UPDATE SET title=excluded.title,start=excluded.start,minutes=excluded.minutes,all_day=excluded.all_day", self.name, uid, rid, new["title"], start_text(new), new["minutes"], int(new["all_day"]))
        else:
            self.store.x("UPDATE events SET title=?,start=?,minutes=?,all_day=? WHERE cal=? AND uid=? AND recurrence_id=''", new["title"], start_text(new), new["minutes"], int(new["all_day"]), self.name, uid)
        self._changed()

    def move(self, eid, other):
        if not isinstance(other, Local):
            raise EditError("This event can only move to another calendar on the frame.")
        self.store.x("UPDATE events SET cal=? WHERE cal=? AND uid=?", other.name, self.name, eid.partition("/")[0])
        self._changed()
        other._changed()
        return eid


class Google(Base):
    """Two-way. Google itself works out repeats; we ask for single occurrences."""

    API = "https://www.googleapis.com/calendar/v3"
    BACK, AHEAD = 40, 200  # days kept on disk

    def __init__(self, spec, cfg, store, accounts):
        super().__init__(spec, cfg, store)
        self.accounts, self.account, self.cal_id = accounts, spec["account"], spec["calendar_id"]
        tag = hashlib.sha256(f"{self.account}\n{self.cal_id}".encode()).hexdigest()[:16]
        self.file = cfg["data"] / "cache" / f"google-{tag}.json"
        saved = load_json(self.file) or {}
        self.items, self.role = saved.get("items"), saved.get("role", "")
        self.fetched = saved.get("fetched")

    @property
    def can_edit(self):
        return self.spec.get("edit", True) and self.role in ("owner", "writer")

    def _call(self, method, path, **kw):
        return self.accounts.call(self.account, method, self.API + path, **kw)

    def _path(self, *rest):
        from urllib.parse import quote
        return "/calendars/" + "/".join(quote(p, safe="") for p in (self.cal_id, *rest))

    def _fetch(self):
        today = dt.datetime.now(self.tz).date()
        edge = lambda days: dt.datetime.combine(today + dt.timedelta(days=days), dt.time(), self.tz).isoformat()
        params = {"singleEvents": "true", "orderBy": "startTime", "maxResults": 2500, "timeMin": edge(-self.BACK), "timeMax": edge(self.AHEAD), "timeZone": self.cfg["timezone"]}
        items, role = [], ""
        for _ in range(20):
            page = self._call("GET", self._path("events"), params=params)
            role = page.get("accessRole", role)
            items += [self._slim(i) for i in page.get("items", []) if self._wanted(i)]
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]
        changed = items != self.items or role != self.role
        self.items, self.role = items, role
        save(self.file, json.dumps({"items": items, "role": role, "fetched": time.time()}).encode())
        if changed:
            self._changed()

    @staticmethod
    def _wanted(i):
        declined = any(a.get("self") and a.get("responseStatus") == "declined" for a in i.get("attendees", []))
        return i.get("status") != "cancelled" and "start" in i and not declined and i.get("eventType") != "workingLocation"

    @staticmethod
    def _slim(i):
        return {k: i[k] for k in ("id", "summary", "location", "start", "end", "recurringEventId", "eventType") if k in i}

    def _events(self, start, end):
        out = []
        lo, hi = (dt.datetime.combine(d, dt.time(), self.tz).timestamp() for d in (start, end))
        for i in self.items or []:
            all_day = "date" in i["start"]
            if all_day:
                first = dt.date.fromisoformat(i["start"]["date"])
                last = dt.date.fromisoformat(i.get("end", i["start"]).get("date", i["start"]["date"]))
                last = max(last, first + dt.timedelta(days=1))
                keep = first < end and last > start
            else:
                first = dt.datetime.fromisoformat(i["start"]["dateTime"]).astimezone(self.tz)
                last = dt.datetime.fromisoformat(i.get("end", i["start"])["dateTime"]).astimezone(self.tz)
                keep = first.timestamp() < hi and (last.timestamp() > lo or first.timestamp() >= lo)
            if keep:
                out.append({"id": i["id"], "title": i.get("summary", "").strip() or "Busy", "location": i.get("location", ""), "all_day": all_day, "start": first, "end": last,
                            "repeats": "recurringEventId" in i, "locked": i.get("eventType", "default") != "default"})
        return sorted(out, key=ical.sort_key)

    def _times(self, new):
        zone = self.cfg["timezone"]
        if new["all_day"]:
            first = new["date"]
            last = first + dt.timedelta(days=max(1, round(new["minutes"] / 1440)))
            return {"start": {"date": first.isoformat(), "dateTime": None, "timeZone": None}, "end": {"date": last.isoformat(), "dateTime": None, "timeZone": None}}
        first = dt.datetime.combine(new["date"], new["time"], self.tz)
        last = add_minutes(first, new["minutes"])
        return {"start": {"dateTime": first.isoformat(), "timeZone": zone, "date": None}, "end": {"dateTime": last.isoformat(), "timeZone": zone, "date": None}}

    def _write(self, *a, **kw):
        try:
            answer = self._call(*a, **kw)
        except FetchError as e:
            raise EditError(f"Google Calendar was not changed: {e}.") from None
        self.refresh()
        return answer

    def create(self, new):
        body = {"summary": new["title"], **self._times(new)}
        for side in ("start", "end"):
            body[side] = {k: v for k, v in body[side].items() if v is not None}
        if new["repeat"] in RULES:
            body["recurrence"] = ["RRULE:" + RULES[new["repeat"]]]
        self._write("POST", self._path("events"), json=body)

    def update(self, eid, new):
        self._write("PATCH", self._path("events", eid), json={"summary": new["title"], **self._times(new)})

    def move(self, eid, other):
        if not isinstance(other, Google) or other.account != self.account:
            raise EditError("Google can only move an event between calendars of the same account.")
        moved = self._write("POST", self._path("events", eid, "move"), params={"destination": other.resolved_id()})
        other.refresh()
        return moved.get("id", eid)

    def resolved_id(self):
        if self.cal_id != "primary":
            return self.cal_id
        return self._call("GET", "/calendars/primary")["id"]


def add_minutes(first, minutes):
    """Real minutes, so a 2-hour event is 2 hours long on clock-change nights too."""
    return (first.astimezone(dt.timezone.utc) + dt.timedelta(minutes=minutes)).astimezone(first.tzinfo)


def start_text(new):
    return new["date"].isoformat() if new["all_day"] else dt.datetime.combine(new["date"], new["time"]).isoformat()


class Calendars:
    def __init__(self, cfg, store, accounts):
        kinds = {"ical": ICal, "local": Local}
        self.cfg, self.store, self.accounts = cfg, store, accounts
        self.all = [Google(s, cfg, store, accounts) if s["type"] == "google" else kinds[s["type"]](s, cfg, store) for s in cfg["calendars"]]
        self.by_key = {c.key: c for c in self.all}

    def add_google(self, account, name, color):
        """The main calendar of an account that was added on the setup page."""
        c = Google({"key": f"g-{account}", "name": name, "color": color, "type": "google", "account": account, "calendar_id": "primary"}, self.cfg, self.store, self.accounts)
        self.all, self.by_key = [*self.all, c], {**self.by_key, c.key: c}
        self.store.bump("events")
        return c

    def drop(self, key):
        c = self.by_key[key]
        self.all, self.by_key = [x for x in self.all if x is not c], {k: x for k, x in self.by_key.items() if x is not c}
        c.file.unlink(missing_ok=True)
        self.store.bump("events")

    def days(self, start, count):
        """{day: [events]} with everything the page needs already in local wall-clock terms."""
        tz, end = self.cfg["tz"], start + dt.timedelta(days=count)
        out = {(start + dt.timedelta(days=i)).isoformat(): [] for i in range(count)}
        for c in self.all:
            for e in c.events(start, end):
                all_day, first, last = e["all_day"], e["start"], e["end"]
                day1 = first if all_day else first.date()
                if all_day:
                    dayn = last - dt.timedelta(days=1)
                else:  # ending exactly at midnight belongs to the day before
                    dayn = max(day1, (last - dt.timedelta(microseconds=1)).date())
                editable = c.can_edit and not e.get("locked")
                minutes = (last - first).days * 1440 if all_day else round((last.timestamp() - first.timestamp()) / 60)
                base = {"id": f"{c.key}|{e['id']}", "cal": c.key, "title": e["title"], "location": e["location"], "all_day": all_day, "repeats": e["repeats"], "editable": editable,
                        "date": day1.isoformat(), "time": None if all_day else first.strftime("%H:%M"), "minutes": minutes, "end_ms": None if all_day else round(last.timestamp() * 1000)}
                day = max(day1, start)
                while day <= dayn and day < end:
                    more = {}
                    if not all_day:
                        more = {"from": first.strftime("%H:%M") if day == day1 else None, "until": last.strftime("%H:%M") if day == dayn else None}
                    out[day.isoformat()].append({**base, **more})
                    day += dt.timedelta(days=1)
        for items in out.values():
            items.sort(key=lambda e: (not (e["all_day"] or e.get("from") is None), e.get("from") or "", e["title"]))
        return out
