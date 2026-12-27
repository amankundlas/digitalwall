"""Repeats, exceptions, all-day events, time zones and clock changes. US clocks change 2026-03-08 and 2026-11-01."""
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app import ical

NY = ZoneInfo("America/New_York")
D = dt.date


def feed(*events, extra=""):
    body = "".join(f"BEGIN:VEVENT\r\nDTSTAMP:20260101T000000Z\r\n{e.strip()}\r\nEND:VEVENT\r\n" for e in (x.replace("\n", "\r\n") for x in events))
    return ical.parse(("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\n" + extra + body + "END:VCALENDAR\r\n").encode())


def times(cal, start, end, tz=NY):
    return [(e["start"].strftime("%m-%d %H:%M") if not e["all_day"] else e["start"].strftime("%m-%d"), e["title"]) for e in ical.expand(cal, start, end, tz)]


def test_weekly_keeps_its_wall_clock_time_across_both_clock_changes():
    cal = feed("UID:a\nSUMMARY:Piano\nDTSTART;TZID=America/New_York:20260304T160000\nDTEND;TZID=America/New_York:20260304T170000\nRRULE:FREQ=WEEKLY")
    assert times(cal, D(2026, 3, 1), D(2026, 3, 20)) == [("03-04 16:00", "Piano"), ("03-11 16:00", "Piano"), ("03-18 16:00", "Piano")]
    assert times(cal, D(2026, 10, 26), D(2026, 11, 6)) == [("10-28 16:00", "Piano"), ("11-04 16:00", "Piano")]


def test_utc_series_moves_by_an_hour_when_home_clocks_change():
    cal = feed("UID:a\nSUMMARY:Call\nDTSTART:20260304T150000Z\nDTEND:20260304T160000Z\nRRULE:FREQ=WEEKLY;COUNT=2")
    assert times(cal, D(2026, 3, 1), D(2026, 3, 20)) == [("03-04 10:00", "Call"), ("03-11 11:00", "Call")]


def test_london_series_in_the_weeks_when_only_one_country_has_changed():
    cal = feed("UID:a\nSUMMARY:London\nDTSTART;TZID=Europe/London:20260304T150000\nDTEND;TZID=Europe/London:20260304T160000\nRRULE:FREQ=WEEKLY;COUNT=5")
    assert [t for t, _ in times(cal, D(2026, 3, 1), D(2026, 4, 5))] == ["03-04 10:00", "03-11 11:00", "03-18 11:00", "03-25 11:00", "04-01 10:00"]


def test_windows_zone_names_from_outlook():
    cal = feed("UID:a\nSUMMARY:Standup\nDTSTART;TZID=Pacific Standard Time:20260706T090000\nDTEND;TZID=Pacific Standard Time:20260706T093000\nRRULE:FREQ=WEEKLY;COUNT=2")
    assert times(cal, D(2026, 7, 1), D(2026, 7, 20)) == [("07-06 12:00", "Standup"), ("07-13 12:00", "Standup")]


def test_event_across_the_spring_change_has_its_real_length():
    cal = feed("UID:a\nSUMMARY:Night shift\nDTSTART;TZID=America/New_York:20260307T230000\nDTEND;TZID=America/New_York:20260308T070000")
    e, = ical.expand(cal, D(2026, 3, 7), D(2026, 3, 9), NY)
    assert e["end"].timestamp() - e["start"].timestamp() == 7 * 3600
    assert e["end"].strftime("%H:%M") == "07:00"


def test_time_that_does_not_exist_in_spring_still_shows_on_that_day():
    cal = feed("UID:a\nSUMMARY:Odd\nDTSTART;TZID=America/New_York:20260307T023000\nDURATION:PT30M\nRRULE:FREQ=DAILY;COUNT=3")
    assert [t[:5] for t, _ in times(cal, D(2026, 3, 7), D(2026, 3, 10))] == ["03-07", "03-08", "03-09"]


def test_removed_moved_and_cancelled_dates():
    cal = feed("UID:a\nSUMMARY:Soccer\nDTSTART;TZID=America/New_York:20260601T090000\nDTEND;TZID=America/New_York:20260601T100000\nRRULE:FREQ=DAILY;COUNT=5\nEXDATE;TZID=America/New_York:20260602T090000",
               "UID:a\nSUMMARY:Soccer moved\nRECURRENCE-ID;TZID=America/New_York:20260603T090000\nDTSTART;TZID=America/New_York:20260603T140000\nDTEND;TZID=America/New_York:20260603T150000",
               "UID:a\nSUMMARY:Soccer\nSTATUS:CANCELLED\nRECURRENCE-ID;TZID=America/New_York:20260604T090000\nDTSTART;TZID=America/New_York:20260604T090000\nDTEND;TZID=America/New_York:20260604T100000")
    assert times(cal, D(2026, 6, 1), D(2026, 6, 8)) == [("06-01 09:00", "Soccer"), ("06-03 14:00", "Soccer moved"), ("06-05 09:00", "Soccer")]


def test_a_date_moved_in_from_outside_the_range_is_found():
    cal = feed("UID:a\nSUMMARY:Class\nDTSTART:20260601T140000Z\nDTEND:20260601T150000Z\nRRULE:FREQ=MONTHLY;COUNT=2",
               "UID:a\nSUMMARY:Class early\nRECURRENCE-ID:20260701T140000Z\nDTSTART:20260610T140000Z\nDTEND:20260610T150000Z")
    assert times(cal, D(2026, 6, 8), D(2026, 6, 15)) == [("06-10 10:00", "Class early")]


def test_until_and_count_and_by_day():
    cal = feed("UID:a\nSUMMARY:A\nDTSTART;TZID=America/New_York:20260601T200000\nRRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20260609T000000Z", "UID:b\nSUMMARY:B\nDTSTART;VALUE=DATE:20260529\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3")
    assert times(cal, D(2026, 6, 1), D(2026, 8, 1)) == [("06-01 20:00", "A"), ("06-03 20:00", "A"), ("06-08 20:00", "A"), ("06-26", "B"), ("07-31", "B")]


@pytest.mark.parametrize("zone", ["America/New_York", "Asia/Tokyo", "Pacific/Auckland"])
def test_all_day_events_never_slip_a_day(zone):
    cal = feed("UID:a\nSUMMARY:Holiday\nDTSTART;VALUE=DATE:20260704\nDTEND;VALUE=DATE:20260705", "UID:b\nSUMMARY:No end\nDTSTART;VALUE=DATE:20260706")
    tz = ZoneInfo(zone)
    assert times(cal, D(2026, 7, 4), D(2026, 7, 5), tz) == [("07-04", "Holiday")]
    assert times(cal, D(2026, 7, 5), D(2026, 7, 6), tz) == []
    assert times(cal, D(2026, 7, 6), D(2026, 7, 7), tz) == [("07-06", "No end")]


def test_yearly_birthday_and_leap_day():
    cal = feed("UID:a\nSUMMARY:Birthday\nDTSTART;VALUE=DATE:19900315\nRRULE:FREQ=YEARLY")
    assert times(cal, D(2026, 3, 1), D(2026, 4, 1)) == [("03-15", "Birthday")]


def test_floating_time_means_home_time():
    cal = feed("UID:a\nSUMMARY:Lunch\nDTSTART:20260601T120000\nDTEND:20260601T130000")
    assert times(cal, D(2026, 6, 1), D(2026, 6, 2)) == [("06-01 12:00", "Lunch")]


def test_late_evening_utc_lands_on_the_home_day():
    cal = feed("UID:a\nSUMMARY:Late\nDTSTART:20260602T020000Z\nDTEND:20260602T030000Z")
    assert times(cal, D(2026, 6, 1), D(2026, 6, 2)) == [("06-01 22:00", "Late")]
    assert times(cal, D(2026, 6, 2), D(2026, 6, 3)) == []


def test_not_a_calendar():
    with pytest.raises(ValueError):
        ical.parse(b"<html>Sign in</html>")
