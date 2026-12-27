import datetime as dt

import pytest

from app import calendars, net
from app.calendars import Calendars, EditError
from app.google_auth import Accounts
from app.store import Store

DAY = dt.date(2026, 3, 4)
LOCAL = "demo: false\ncalendars:\n  - {name: Family, type: local}\n  - {name: Kids, type: local}\n  - {name: Look, type: local, edit: false}\n"
ICS = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VEVENT\r\nUID:1\r\nDTSTAMP:20260101T000000Z\r\nSUMMARY:Good\r\nDTSTART:20260304T150000Z\r\nDTEND:20260304T160000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


def build(cfg):
    return Calendars(cfg, Store(cfg["data"]), Accounts(cfg))


def new(**kw):
    return {"title": "Piano", "date": DAY, "time": dt.time(16), "minutes": 60, "all_day": False, "repeat": "never", **kw}


def seen(c, start, days):
    return [(d[5:], e["title"], e["time"]) for d, es in c.days(start, days).items() for e in es]


def test_repeat_on_the_frame_holds_its_time_over_the_clock_change(make_cfg):
    c = build(make_cfg(LOCAL))
    c.all[0].create(new(repeat="weekly"))
    assert seen(c, DAY, 15) == [("03-04", "Piano", "16:00"), ("03-11", "Piano", "16:00"), ("03-18", "Piano", "16:00")]


def test_changing_one_day_of_a_repeat_twice(make_cfg):
    c = build(make_cfg(LOCAL))
    c.all[0].create(new(repeat="weekly"))
    pick = lambda: next(e for e in c.days(dt.date(2026, 3, 11), 1)["2026-03-11"])
    for hour, title in ((17, "Recital"), (18, "Recital late")):
        e = pick()
        assert e["repeats"]
        c.all[0].update(e["id"].split("|")[1], new(title=title, date=dt.date(2026, 3, 11), time=dt.time(hour)))
    assert seen(c, DAY, 15) == [("03-04", "Piano", "16:00"), ("03-11", "Recital late", "18:00"), ("03-18", "Piano", "16:00")]


def test_changing_and_moving_a_single_event(make_cfg):
    c = build(make_cfg(LOCAL))
    c.all[0].create(new())
    eid = c.days(DAY, 1)["2026-03-04"][0]["id"].split("|")[1]
    eid = c.all[0].move(eid, c.all[1])
    c.all[1].update(eid, new(title="Trip", all_day=True, time=None, minutes=2880))
    got = c.days(DAY, 3)
    assert [len(v) for v in got.values()] == [1, 1, 0]
    assert got["2026-03-04"][0]["cal"] == "c1" and got["2026-03-04"][0]["minutes"] == 2880


def test_past_midnight_and_ending_at_midnight(make_cfg):
    c = build(make_cfg(LOCAL))
    c.all[0].create(new(title="Party", time=dt.time(22), minutes=180))
    c.all[0].create(new(title="Movie", time=dt.time(22), minutes=120))
    got = c.days(DAY, 2)
    assert [e["title"] for e in got["2026-03-04"]] == ["Movie", "Party"]
    assert [(e["title"], e["from"], e["until"]) for e in got["2026-03-05"]] == [("Party", None, "01:00")]


def test_two_hours_is_two_hours_on_the_change_night(make_cfg):
    c = build(make_cfg(LOCAL))
    c.all[0].create(new(date=dt.date(2026, 3, 8), time=dt.time(1), minutes=120))
    e = c.days(dt.date(2026, 3, 8), 1)["2026-03-08"][0]
    assert (e["from"], e["until"], e["minutes"]) == ("01:00", "04:00", 120)


def feed_cfg(make_cfg):
    return make_cfg("demo: false\ncalendars:\n  - {name: Out, type: ical, url_env: OUT}\n", OUT="https://secret.example/private-abc.ics")


@pytest.mark.parametrize("bad", ["offline", b"<html>Sign in</html>", b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n"])
def test_last_good_copy_survives_failures_and_restarts(make_cfg, monkeypatch, bad, caplog):
    cfg = feed_cfg(make_cfg)
    c = build(cfg)
    monkeypatch.setattr(calendars, "fetch", lambda *a, **k: (ICS, None))
    assert c.all[0].refresh() and seen(c, DAY, 1) == [("03-04", "Good", "10:00")]

    def broken(*a, **k):
        if bad == "offline":
            raise net.FetchError("no connection")
        return bad, None
    monkeypatch.setattr(calendars, "fetch", broken)
    assert not c.all[0].refresh()
    assert seen(c, DAY, 1) == [("03-04", "Good", "10:00")]
    again = build(cfg)
    assert seen(again, DAY, 1) == [("03-04", "Good", "10:00")]
    assert "secret.example" not in caplog.text and "secret.example" not in str(c.all[0].status())


def test_network_errors_never_name_the_link():
    with pytest.raises(net.FetchError) as e:
        net.fetch("http://127.0.0.1:9/private-token")
    assert "127.0.0.1" not in str(e.value) and "token" not in str(e.value) and e.value.__cause__ is None


def test_google_calendars_of_two_accounts_do_not_mix(make_cfg):
    c = build(make_cfg("demo: false\ncalendars:\n  - {name: A, type: google, account: mom}\n  - {name: B, type: google, account: dad}\n"))
    with pytest.raises(EditError):
        c.all[0].move("x", c.all[1])
    assert c.all[0].file != c.all[1].file
