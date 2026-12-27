"""Weather from Open-Meteo, which needs no key. Keeps a week of hourly forecast so it still makes sense offline."""
import datetime as dt
import hashlib
import json
import logging
import time

from .net import FetchError, fetch, load_json, save

log = logging.getLogger("frame.weather")


def kind(code):
    for top, name in ((0, "clear"), (2, "partly"), (3, "cloudy"), (48, "fog"), (67, "rain"), (77, "snow"), (82, "rain"), (86, "snow"), (99, "storm")):
        if code <= top:
            return name
    return "cloudy"


class Weather:
    URL = "https://api.open-meteo.com/v1/forecast"
    PLACE = "https://geocoding-api.open-meteo.com/v1/search"

    def __init__(self, cfg, store):
        self.cfg, self.store, self.error = cfg, store, None
        tag = hashlib.sha256(json.dumps([cfg["location"], cfg["units"], cfg["timezone"]], sort_keys=True).encode()).hexdigest()[:16]
        self.file = cfg["data"] / "cache" / f"weather-{tag}.json"
        self.spot = cfg["data"] / "cache" / f"place-{tag}.json"
        self.data = load_json(self.file)

    def _where(self):
        loc = self.cfg["location"]
        if "search" not in loc:
            return loc["latitude"], loc["longitude"]
        found = load_json(self.spot)
        if not found:
            body, _ = fetch(self.PLACE, params={"name": str(loc["search"]), "count": 1, "countryCode": loc.get("country", "US")})
            hits = json.loads(body).get("results")
            if not hits:
                raise FetchError("that place was not found; check location in config.yaml")
            found = [hits[0]["latitude"], hits[0]["longitude"]]
            save(self.spot, json.dumps(found).encode())
        return found

    def refresh(self):
        try:
            lat, lon = self._where()
            body, _ = fetch(self.URL, params={"latitude": lat, "longitude": lon, "timezone": self.cfg["timezone"], "temperature_unit": self.cfg["units"], "forecast_days": 8, "timeformat": "unixtime",
                                              "hourly": "temperature_2m,weather_code,is_day", "daily": "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset"})
            data = json.loads(body)
            if not data["hourly"]["time"] or not data["daily"]["time"]:
                raise ValueError
            self.data = {"fetched": time.time(), "hourly": data["hourly"], "daily": data["daily"]}
            save(self.file, json.dumps(self.data).encode())
            self.error = None
            return True
        except FetchError as e:
            self.error = str(e)
        except (ValueError, KeyError, TypeError):
            self.error = "the weather answer could not be read"
        log.warning("Weather not updated: %s. Showing the last forecast.", self.error)
        return False

    def view(self, now=None):
        if not self.data:
            return None
        now, tz = now or time.time(), self.cfg["tz"]
        hours, daily = self.data["hourly"], self.data["daily"]
        current = None
        near = min(range(len(hours["time"])), key=lambda i: abs(hours["time"][i] - now))
        if abs(hours["time"][near] - now) < 3600 and hours["temperature_2m"][near] is not None:
            current = {"temp": round(hours["temperature_2m"][near]), "kind": kind(hours["weather_code"][near] or 0), "day": bool(hours["is_day"][near])}
        days = {}
        for i, t in enumerate(daily["time"]):
            if daily["temperature_2m_max"][i] is None:
                continue
            clock = lambda s: dt.datetime.fromtimestamp(s, tz).strftime("%H:%M")
            # noon, so the date is right on clock-change days too
            day = dt.datetime.fromtimestamp(t + 43200, tz).date().isoformat()
            days[day] = {"hi": round(daily["temperature_2m_max"][i]), "lo": round(daily["temperature_2m_min"][i]), "kind": kind(daily["weather_code"][i] or 0), "sunrise": clock(daily["sunrise"][i]), "sunset": clock(daily["sunset"][i])}
        return {"now": current, "days": days}

    def status(self):
        return {"name": "Weather", "fetched": (self.data or {}).get("fetched"), "error": self.error}
