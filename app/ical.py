"""Turns iCal text into plain events in the household's time zone. All repeat and clock-change rules live here."""
import datetime as dt

import icalendar
import recurring_ical_events


def parse(data):
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig", "replace")
    if "BEGIN:VCALENDAR" not in data[:4096]:
        raise ValueError("not a calendar")
    return icalendar.Calendar.from_ical(data)


def _local(value, tz):
    """A wall-clock time at home. Times without a zone ('floating') already are."""
    if value.tzinfo is None:
        return value.replace(tzinfo=tz)
    return value.astimezone(tz)


def expand(calendar, start: dt.date, end: dt.date, tz):
    """Every occurrence touching start <= day < end, in order."""
    lo = dt.datetime.combine(start, dt.time(), tz)
    hi = dt.datetime.combine(end, dt.time(), tz)
    # A day of margin: the library compares all-day events and other zones a little differently.
    found = recurring_ical_events.of(calendar, skip_bad_series=True).between(lo - dt.timedelta(days=1), hi + dt.timedelta(days=1))
    out = []
    for ev in found:
        if str(ev.get("STATUS", "")).upper() == "CANCELLED" or ev.get("DTSTART") is None:
            continue
        first = ev["DTSTART"].dt
        last = ev["DTEND"].dt if ev.get("DTEND") is not None else None
        if last is None and ev.get("DURATION") is not None:
            last = first + ev["DURATION"].dt
        all_day = not isinstance(first, dt.datetime)
        if all_day:
            if isinstance(last, dt.datetime):
                last = last.date()
            if last is None or last <= first:
                last = first + dt.timedelta(days=1)
            keep = first < end and last > start
        else:
            first = _local(first, tz)
            last = _local(last, tz) if isinstance(last, dt.datetime) else first
            if last.timestamp() < first.timestamp():
                last = first
            keep = first.timestamp() < hi.timestamp() and (last.timestamp() > lo.timestamp() or first.timestamp() >= lo.timestamp())
        if not keep:
            continue
        rid = ev.get("RECURRENCE-ID")
        out.append({
            "uid": str(ev.get("UID", "")),
            "rid": rid.dt.isoformat() if rid is not None else "",
            "title": str(ev.get("SUMMARY", "")).strip() or "Busy",
            "location": str(ev.get("LOCATION", "")).strip(),
            "all_day": all_day,
            "start": first,
            "end": last,
        })
    return sorted(out, key=sort_key)


def sort_key(e):
    moment = e["start"]
    if e["all_day"]:
        return (moment.isoformat(), 0, 0.0, e["title"])
    return (moment.date().isoformat(), 1, moment.timestamp(), e["title"])
