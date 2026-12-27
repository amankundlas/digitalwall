"""Settings: config/config.yaml for everything visible, environment (.env) for secrets."""
import copy
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import home

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT.parent / "config" / "config.example.yaml"

DEFAULTS = {
    "demo": False,
    "timezone": "America/New_York",
    "units": "fahrenheit",
    "clock": 12,
    "location": {"name": "New York", "latitude": 40.7143, "longitude": -74.006},
    "night": {"enabled": True, "start": "22:00", "end": "06:30"},
    "display": {"theme": "auto", "idle_minutes": 2, "crossfade": True, "hide_mouse": False},
    "photos": {"seconds": 30, "folders": ["/photos"], "google_albums": []},
    "calendar_refresh_minutes": 10,
    "calendars": [],
    "people": [],
    "lists": ["Groceries", "To-do"],
    "home_assistant": {"url": "", "doors_need_pin": False, "devices": [], "alerts": []},
    "allowed_hosts": [],
}
DEMO_CALENDARS = [
    {"name": "Family", "color": "#F4907C", "type": "local"},
    {"name": "Mom", "color": "#F2C14E", "type": "local"},
    {"name": "Kids", "color": "#B79CF2", "type": "local"},
    {"name": "Dad", "color": "#74B9F5", "type": "local", "edit": False},
    {"name": "Holidays", "color": "#C6C1CF", "type": "local", "edit": False},
]
PALETTE = ["#F4907C", "#74B9F5", "#F2C14E", "#B79CF2", "#7FD1AE", "#C6C1CF"]


class ConfigError(Exception):
    pass


def _merge(base, extra, path=""):
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if key not in base:
            raise ConfigError(f"config.yaml: unknown setting '{path}{key}'. Check the spelling.")
        if isinstance(base[key], dict) and key != "location":
            if not isinstance(value, dict):
                raise ConfigError(f"config.yaml: '{path}{key}' should have settings indented under it.")
            out[key] = _merge(base[key], value, f"{path}{key}.")
        elif value is not None:
            out[key] = value
    return out


def _clock(value, name):
    if isinstance(value, int):  # YAML 1.1 reads an unquoted 22:00 as 1320
        value = f"{value // 60:02d}:{value % 60:02d}"
    if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(value)):
        raise ConfigError(f"config.yaml: {name} should look like \"22:00\".")
    return str(value).zfill(5)


def load(path=None, env=None):
    env = os.environ if env is None else env
    path = Path(path or env.get("CONFIG_FILE", "/config/config.yaml"))
    source = path if path.is_file() else EXAMPLE
    try:
        raw = yaml.safe_load(source.read_text("utf-8")) or {}
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        raise ConfigError(f"config.yaml could not be read{f' near line {mark.line + 1}' if mark else ''}. Check the spacing.") from None
    if not isinstance(raw, dict):
        raise ConfigError("config.yaml should be a list of 'name: value' settings.")
    cfg = _merge(DEFAULTS, raw)
    try:
        cfg["tz"] = ZoneInfo(cfg["timezone"])
    except Exception:
        raise ConfigError(f"config.yaml: unknown timezone '{cfg['timezone']}'. Use a name like America/New_York.") from None
    if cfg["units"] not in ("fahrenheit", "celsius"):
        raise ConfigError("config.yaml: units should be fahrenheit or celsius.")
    if cfg["clock"] not in (12, 24):
        raise ConfigError("config.yaml: clock should be 12 or 24.")
    if cfg["display"]["theme"] not in ("auto", "light", "dark"):
        raise ConfigError("config.yaml: display.theme should be auto, light or dark.")
    for key in ("start", "end"):
        cfg["night"][key] = _clock(cfg["night"][key], f"night.{key}")
    if cfg["demo"]:
        cfg["calendars"] = copy.deepcopy(DEMO_CALENDARS)
        cfg["photos"]["google_albums"] = []
    names = set()
    for i, cal in enumerate(cfg["calendars"]):
        name = cal.get("name")
        if not name or name in names:
            raise ConfigError("config.yaml: every calendar needs its own name.")
        names.add(name)
        cal["key"] = f"c{i}"
        cal.setdefault("color", PALETTE[i % len(PALETTE)])
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(cal["color"])):
            raise ConfigError(f"config.yaml: the color for calendar '{name}' should look like \"#F4907C\", in quotes.")
        kind = cal.get("type")
        if kind == "ical":
            var = cal.get("url_env")
            if not var or "://" in str(var):
                raise ConfigError(f"config.yaml: calendar '{name}' needs url_env, the NAME of an entry in .env. Do not put the link itself here.")
            cal["url"] = env.get(var, "").strip()
        elif kind == "google":
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(cal.get("account", ""))):
                raise ConfigError(f"config.yaml: calendar '{name}' needs account, a short nickname such as mom.")
            cal.setdefault("calendar_id", "primary")
        elif kind != "local":
            raise ConfigError(f"config.yaml: calendar '{name}' needs type: ical, google or local.")
    for i, person in enumerate(cfg["people"]):
        if not person.get("name"):
            raise ConfigError("config.yaml: every person needs a name.")
        person.setdefault("color", PALETTE[i % len(PALETTE)])
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(person["color"])):
            raise ConfigError(f"config.yaml: the color for {person['name']} should look like \"#B79CF2\", in quotes.")
    home.check(cfg["home_assistant"], ConfigError)
    cfg["ha_token"] = env.get("HOME_ASSISTANT_TOKEN", "").strip()
    cfg["photos"]["album_urls"] = [env[v].strip() for v in cfg["photos"]["google_albums"] if env.get(v, "").strip()]
    cfg["pin"] = env.get("FRAME_PIN", "").strip() or ("1234" if cfg["demo"] else "")
    if cfg["pin"] and not re.fullmatch(r"\d{4}", cfg["pin"]):
        raise ConfigError(".env: FRAME_PIN should be exactly 4 digits.")
    cfg["google_client_id"] = env.get("GOOGLE_CLIENT_ID", "").strip()
    cfg["google_client_secret"] = env.get("GOOGLE_CLIENT_SECRET", "").strip()
    cfg["port"] = int(env.get("FRAME_PORT", "8080"))
    base = Path(env.get("DATA_DIR", "/data"))
    cfg["data"] = base / "demo" if cfg["demo"] else base
    return cfg
