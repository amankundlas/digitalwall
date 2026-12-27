"""Lights, speakers, locks, thermostats and cameras, by way of Home Assistant. Its key stays here; the browser never sees it.

Only devices named in config.yaml can be seen or used, whatever else the key could reach.
"""
import json
import logging
import re
import secrets
import threading
import time
from json import dumps
from urllib.parse import urlparse

import websocket

from .net import FetchError, fetch, load_json, save

log = logging.getLogger("frame.home")
KINDS = {"climate": "climate", "camera": "camera", "light": "switch", "switch": "switch", "fan": "switch", "input_boolean": "switch", "lock": "lock", "cover": "cover", "scene": "scene", "script": "scene", "media_player": "speaker"}
# (kind, action) -> service. Anything not here cannot be asked for.
SERVICES = {("switch", "on"): "turn_on", ("switch", "off"): "turn_off", ("lock", "on"): "unlock", ("lock", "off"): "lock", ("cover", "on"): "open_cover", ("cover", "off"): "close_cover", ("scene", "on"): "turn_on",
            ("climate", "set"): "set_temperature", ("climate", "mode"): "set_hvac_mode", ("climate", "preset"): "set_preset_mode", ("light", "level"): "turn_on",
            ("speaker", "on"): "turn_on", ("speaker", "off"): "turn_off", ("speaker", "play"): "media_play", ("speaker", "pause"): "media_pause", ("speaker", "next"): "media_next_track", ("speaker", "previous"): "media_previous_track",
            ("speaker", "volume"): "volume_set", ("speaker", "mute"): "volume_mute", ("speaker", "louder"): "volume_up", ("speaker", "quieter"): "volume_down"}
# What a speaker or TV says it can do, as Home Assistant's supported_features numbers.
SPEAKER_CAN = {"pause": 1, "volume": 4, "mute": 8, "previous": 16, "next": 32, "on": 128, "off": 256, "louder": 1024, "quieter": 1024, "play": 16384}
NEEDS_PIN = {("lock", "on"), ("cover", "on")}
LIVE_SECONDS = 300


def speaker_can(s):
    has = s.get("supported_features") or 0
    return [name for name, bit in SPEAKER_CAN.items() if has & bit]


def percent(value, lowest):
    if not isinstance(value, int) or isinstance(value, bool) or not lowest <= value <= 100:
        raise HomeError("That level is out of range.")
    return value


class HomeError(Exception):
    """A message for the person at the screen."""


class Home:
    def __init__(self, cfg, store):
        spec = cfg["home_assistant"]
        self.url, self.token = spec["url"].rstrip("/"), cfg["ha_token"]
        self.devices, self.pin_doors = spec["devices"], spec["doors_need_pin"]
        self.by_id = {d["id"]: d for d in self.devices}
        self.file = cfg["data"] / "cache" / "home.json"
        saved = load_json(self.file) or {}
        self.states, self.fetched = saved.get("states", {}), saved.get("fetched")
        self.error, self.tried, self.lock = None, 0, threading.Lock()
        self.live, self.live_lock = {}, threading.Lock()

    @property
    def on(self):
        return bool(self.url and self.devices)

    def _call(self, method, path, **kw):
        if not self.token:
            raise FetchError("HOME_ASSISTANT_TOKEN is empty in .env")
        try:
            return fetch(self.url + path, method, ok=(200, 201), headers={"Authorization": "Bearer " + self.token}, wait=(4, 15), **kw)
        except FetchError as e:
            raise FetchError("the Home Assistant key was not accepted; make a new one" if "error 401" in str(e) else str(e)) from None

    # --- reading
    def refresh(self, age=0):
        """Reads every state in one go. Several screens share one answer for a few seconds."""
        with self.lock:
            if time.monotonic() - self.tried < age and self.tried:
                return self.error is None
            try:
                rows = json.loads(self._call("GET", "/api/states")[0])
                self.states = {r["entity_id"]: self._slim(r) for r in rows if r["entity_id"] in self.by_id}
                self.fetched, self.error = time.time(), None
                save(self.file, json.dumps({"states": self.states, "fetched": self.fetched}).encode())
            except FetchError as e:
                self.error = str(e)
            except (ValueError, KeyError, TypeError):
                self.error = "Home Assistant's answer could not be read"
            finally:
                self.tried = time.monotonic()
            if self.error:
                log.warning("Home devices not updated: %s.", self.error)
            return self.error is None

    @staticmethod
    def _slim(r):
        keep = ("friendly_name", "current_temperature", "temperature", "target_temp_low", "target_temp_high", "target_temp_step", "min_temp", "max_temp", "hvac_modes", "hvac_action", "preset_mode", "preset_modes", "current_humidity", "device_class",
                "brightness", "supported_color_modes", "volume_level", "is_volume_muted", "media_title", "media_artist", "supported_features")
        return {"state": r["state"], **{k: r["attributes"][k] for k in keep if r["attributes"].get(k) is not None}}

    def view(self):
        out = []
        for d in self.devices:
            s = self.states.get(d["id"], {})
            kind = KINDS[d["id"].split(".")[0]]
            state = s.get("state", "missing")
            row = {"id": d["id"], "kind": kind, "name": d.get("name") or s.get("friendly_name") or d["id"], "state": state, "ok": state not in ("unavailable", "unknown", "missing") or kind in ("scene", "camera") and state == "unknown",
                   "pin": self.pin_doors and (kind, "on") in NEEDS_PIN}
            if kind == "climate":
                row |= {"now": s.get("current_temperature"), "set": s.get("temperature"), "low": s.get("target_temp_low"), "high": s.get("target_temp_high"), "step": s.get("target_temp_step") or 1, "min": s.get("min_temp"), "max": s.get("max_temp"),
                        "modes": [m for m in s.get("hvac_modes", []) if m in ("off", "heat", "cool", "heat_cool", "auto")], "action": s.get("hvac_action"), "humidity": s.get("current_humidity"), "eco": s.get("preset_mode") == "eco", "has_eco": "eco" in s.get("preset_modes", [])}
            if d["id"].startswith("light."):
                row |= {"dims": any(m not in ("onoff", "unknown") for m in s.get("supported_color_modes", [])), "level": max(1, round((s.get("brightness") or 0) / 2.55)) if state == "on" else 0}
            if kind == "speaker":
                loud = s.get("volume_level")
                row |= {"volume": None if loud is None else round(loud * 100), "muted": bool(s.get("is_volume_muted")), "title": s.get("media_title") or "", "artist": s.get("media_artist") or "", "can": speaker_can(s)}
            out.append(row)
        return {"devices": out, "fetched": self.fetched, "error": self.error}

    def status(self):
        return {"name": "Home devices", "fetched": self.fetched, "error": self.error}

    def everything(self):
        """For the setup page: each device that could be listed in config.yaml."""
        rows = json.loads(self._call("GET", "/api/states")[0])
        return sorted(({"id": r["entity_id"], "name": r["attributes"].get("friendly_name") or r["entity_id"], "used": r["entity_id"] in self.by_id} for r in rows if r["entity_id"].split(".")[0] in KINDS), key=lambda r: r["id"])

    # --- changing
    def needs_pin(self, eid, action):
        return self.pin_doors and (KINDS[self._known(eid).split(".")[0]], action) in NEEDS_PIN

    def _known(self, eid):
        if eid not in self.by_id:
            raise LookupError
        return eid

    def act(self, eid, action, value=None):
        domain = self._known(eid).split(".")[0]
        kind, data = KINDS[domain], {"entity_id": eid}
        service = SERVICES.get((kind, action)) or SERVICES.get((domain, action))
        if not service:
            raise HomeError("That device cannot do that here.")
        s = self.states.get(eid, {})
        if kind == "speaker" and action not in speaker_can(s):
            raise HomeError("That device cannot do that here.")
        if action == "level":
            data["brightness_pct"] = percent(value, 1)
        elif action == "volume":
            data["volume_level"] = percent(value, 0) / 100
        elif action == "mute":
            if not isinstance(value, bool):
                raise HomeError("That device cannot do that here.")
            data["is_volume_muted"] = value
        elif action == "set":
            lo, hi = s.get("min_temp", -50), s.get("max_temp", 150)
            number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
            if isinstance(value, list) and len(value) == 2 and all(map(number, value)) and value[0] < value[1]:
                data |= {"target_temp_low": value[0], "target_temp_high": value[1]}
            elif number(value):
                data["temperature"] = value
            else:
                raise HomeError("That temperature is out of range.")
        elif action == "mode":
            if value not in s.get("hvac_modes", []):
                raise HomeError("The thermostat does not have that mode.")
            data["hvac_mode"] = value
        elif action == "preset":
            if value not in ("eco", "none"):
                raise HomeError("The thermostat does not have that mode.")
            data["preset_mode"] = value
        try:
            self._call("POST", f"/api/services/{domain}/{service}", json=data)
        except FetchError as e:
            raise HomeError(f"Nothing was changed: {e}.") from None
        self.refresh()

    # --- cameras
    def _camera(self, eid):
        if self._known(eid).split(".")[0] != "camera":
            raise LookupError
        return eid

    def picture(self, eid):
        body, r = self._call("GET", f"/api/camera_proxy/{self._camera(eid)}", limit=8 * 1024 * 1024)
        kind = r.headers.get("Content-Type", "").split(";")[0].strip().replace("image/jpg", "image/jpeg")
        if kind not in ("image/jpeg", "image/png", "image/webp") or not body:
            raise FetchError("the camera sent no picture")
        return body, kind

    def _socket(self):
        if not self.token:
            raise HomeError("HOME_ASSISTANT_TOKEN is empty in .env.")
        try:
            ws = websocket.create_connection(re.sub("^http", "ws", self.url) + "/api/websocket", timeout=15, suppress_origin=True)
            json.loads(ws.recv())
            ws.send(json.dumps({"type": "auth", "access_token": self.token}))
            if json.loads(ws.recv()).get("type") != "auth_ok":
                ws.close()
                raise HomeError("The Home Assistant key was not accepted.")
            return ws
        except (websocket.WebSocketException, OSError, ValueError):
            raise HomeError("Home Assistant could not be reached.") from None

    def live_options(self, eid):
        """What the browser needs before it can offer a video call to the camera."""
        ws = self._socket()
        try:
            ws.send(json.dumps({"id": 1, "type": "camera/webrtc/get_client_config", "entity_id": self._camera(eid)}))
            got = json.loads(ws.recv())
            if not got.get("success"):
                raise HomeError("This camera has no live video.")
            return {"configuration": got["result"].get("configuration", {}), "dataChannel": got["result"].get("dataChannel")}
        except (websocket.WebSocketException, OSError, ValueError):
            raise HomeError("Home Assistant could not be reached.") from None
        finally:
            ws.close()

    def live_start(self, eid, offer):
        """Passes the browser's offer to the camera. The video itself then flows straight to the browser."""
        self._camera(eid)
        with self.live_lock:
            if len(self.live) >= 4:
                raise HomeError("Four live views are already open. Close one first.")
        ws = self._socket()
        answer, more, failed, limit = None, [], None, time.monotonic() + 20
        try:
            ws.send(json.dumps({"id": 1, "type": "camera/webrtc/offer", "entity_id": eid, "offer": offer}))
            while time.monotonic() < limit:
                try:
                    msg = json.loads(ws.recv())
                except websocket.WebSocketTimeoutException:
                    break
                if msg.get("type") == "result" and not msg.get("success"):
                    failed = "This camera has no live video."
                    break
                event = msg.get("event") or {}
                if event.get("type") == "error":
                    failed = "The camera did not start."
                    break
                if event.get("type") == "candidate":
                    more.append(event["candidate"])
                if event.get("type") == "answer":
                    answer, limit = event["answer"], time.monotonic() + 1.5  # a moment for the last network routes
                    ws.settimeout(0.7)
        except (websocket.WebSocketException, OSError, ValueError):
            failed = failed or "Home Assistant could not be reached."
        if not answer or failed:
            ws.close()
            raise HomeError(failed or "The camera took too long to answer.")
        key = secrets.token_urlsafe(16)
        with self.live_lock:
            self.live[key] = ws
        threading.Thread(target=self._hold, args=(key, ws), daemon=True).start()
        return {"answer": answer, "candidates": more, "live": key}

    def _hold(self, key, ws):
        """The camera keeps sending only while this connection stays open."""
        end = time.monotonic() + LIVE_SECONDS
        ws.settimeout(5)
        while key in self.live and time.monotonic() < end:
            try:
                if not ws.recv():
                    break
            except websocket.WebSocketTimeoutException:
                continue
            except (websocket.WebSocketException, OSError):
                break
        self.live_stop(key)

    def live_stop(self, key):
        with self.live_lock:
            ws = self.live.pop(key, None)
        if ws:
            try:
                ws.close()
            except (websocket.WebSocketException, OSError):
                pass


def check(spec, error):
    """Reads the home_assistant part of config.yaml."""
    if spec["url"] and urlparse(str(spec["url"])).scheme not in ("http", "https"):
        raise error("config.yaml: home_assistant.url should look like http://host.docker.internal:8123")
    seen = set()
    for i, d in enumerate(spec["devices"]):
        d = {"id": d} if isinstance(d, str) else d
        eid = str((d or {}).get("id", "")) if isinstance(d, dict) else ""
        if not re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", eid) or eid.split(".")[0] not in KINDS:
            raise error(f"config.yaml: home_assistant device {i + 1} needs an id such as light.kitchen. The setup page lists them.")
        if eid in seen:
            raise error(f"config.yaml: {eid} is listed twice under home_assistant.")
        seen.add(eid)
        spec["devices"][i] = d


class SampleHome(Home):
    """Pretend devices, so the screen can be tried before anything is connected."""

    def __init__(self, cfg, store):
        ids = {"climate.sample": "Downstairs", "camera.sample": "Backyard", "light.kitchen": "Kitchen", "light.porch": "Porch light", "switch.tree": "Tree lights", "lock.front": "Front door", "cover.garage": "Garage", "scene.movie": "Movie night", "media_player.kitchen": "Kitchen speaker"}
        super().__init__({**cfg, "ha_token": "sample", "home_assistant": {"url": "sample:", "doors_need_pin": cfg["home_assistant"]["doors_need_pin"], "devices": [{"id": i, "name": n} for i, n in ids.items()]}}, store)
        self.rows = {i: {"entity_id": i, "state": s, "attributes": {}} for i, s in zip(ids, ("heat", "idle", "on", "off", "on", "locked", "closed", "unknown", "playing"))}
        self.rows["light.kitchen"]["attributes"] = {"brightness": 153, "supported_color_modes": ["brightness"]}
        self.rows["media_player.kitchen"]["attributes"] = {"volume_level": 0.35, "is_volume_muted": False, "media_title": "Morning Mix", "media_artist": "Sample radio", "supported_features": 1 | 4 | 8 | 16 | 32 | 16384}
        self.rows["climate.sample"]["attributes"] = {"current_temperature": 68, "temperature": 70, "min_temp": 50, "max_temp": 90, "hvac_modes": ["off", "heat", "cool", "heat_cool"], "hvac_action": "heating", "preset_mode": "none", "preset_modes": ["none", "eco"], "current_humidity": 41}

    def _call(self, method, path, json=None, **kw):
        if method == "GET":
            if path != "/api/states":
                raise FetchError("sample cameras have no picture")
            return dumps(list(self.rows.values())).encode(), None
        row, service = self.rows[json["entity_id"]], path.rsplit("/", 1)[1]
        a = row["attributes"]
        if service == "set_temperature":
            a.update({k: v for k, v in json.items() if k != "entity_id"})
        elif service == "set_preset_mode":
            a["preset_mode"] = json["preset_mode"]
        elif service == "set_hvac_mode":
            row["state"], a["preset_mode"] = json["hvac_mode"], "none"
            both = row["state"] == "heat_cool"
            a.update(temperature=None if both or row["state"] == "off" else 70, target_temp_low=66 if both else None, target_temp_high=74 if both else None)
        elif service == "volume_set":
            a["volume_level"] = json["volume_level"]
        elif service == "volume_mute":
            a["is_volume_muted"] = json["is_volume_muted"]
        elif service in ("media_play", "media_pause"):
            row["state"] = "playing" if service == "media_play" else "paused"
        elif service.startswith("media_"):
            pass
        else:
            if "brightness_pct" in json:
                a["brightness"] = round(json["brightness_pct"] * 2.55)
            row["state"] = {"turn_on": "on", "turn_off": "off", "unlock": "unlocked", "lock": "locked", "open_cover": "open", "close_cover": "closed"}[service]
        if row["entity_id"].startswith("climate"):
            goal = a.get("temperature") or 70
            a["hvac_action"] = "heating" if row["state"] == "heat" and goal > 68 else "cooling" if row["state"] == "cool" and goal < 68 else "off" if row["state"] == "off" else "idle"

    def _socket(self):
        raise HomeError("Sample cameras have no picture.")
