import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import config
from app.server import create_app

KEY = "secret-home-key"
CFG = """demo: false
home_assistant:
  url: http://127.0.0.1:{port}
  doors_need_pin: {pin}
  devices: [{{id: climate.hall, name: Hall}}, light.lamp, {{id: lock.door, name: Door}}, {{id: camera.yard, name: Yard}}]
"""


@pytest.fixture
def pretend():
    """A pretend Home Assistant that records what it is asked to do."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers["Authorization"] != "Bearer " + KEY:
                return self.reply(401, b"{}")
            if self.path == "/api/camera_proxy/camera.yard":
                return self.reply(200, b"picture", srv.kind)
            self.reply(200, json.dumps(srv.states).encode())

        def do_POST(self):
            srv.calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.reply(200, b"[]")

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    row = lambda i, s, **a: {"entity_id": i, "state": s, "attributes": a}
    srv.calls, srv.kind = [], "image/jpg"
    srv.states = [row("climate.hall", "heat", temperature=70, current_temperature=68, min_temp=50, max_temp=90, hvac_modes=["off", "heat"], entity_picture="/x?token=abc"),
                  row("light.lamp", "off", friendly_name="Lamp"), row("lock.door", "locked"), row("camera.yard", "idle", access_token="cam-token"), row("light.secret", "on", friendly_name="Not listed")]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def client(make_cfg, pretend):
    def make(pin="false", key=KEY):
        return create_app(make_cfg(CFG.format(port=pretend.server_port, pin=pin), HOME_ASSISTANT_TOKEN=key, FRAME_PIN="4321"), background=False).test_client()
    return make


def test_shows_only_listed_devices_and_no_keys(client):
    r = client().get("/api/home")
    names = [d["name"] for d in r.json["devices"]]
    assert names == ["Hall", "Lamp", "Door", "Yard"] and r.json["error"] is None
    assert not any(x in r.text for x in (KEY, "cam-token", "token=", "secret", "127.0.0.1"))


def test_changes_reach_home_assistant(client, pretend):
    c = client()
    c.get("/api/home")
    for d in ({"id": "light.lamp", "action": "on"}, {"id": "climate.hall", "action": "set", "value": 72}, {"id": "climate.hall", "action": "mode", "value": "off"}, {"id": "lock.door", "action": "on"}):
        assert c.post("/api/home/act", json=d).status_code == 200
    assert pretend.calls == [("/api/services/light/turn_on", {"entity_id": "light.lamp"}), ("/api/services/climate/set_temperature", {"entity_id": "climate.hall", "temperature": 72}),
                             ("/api/services/climate/set_hvac_mode", {"entity_id": "climate.hall", "hvac_mode": "off"}), ("/api/services/lock/unlock", {"entity_id": "lock.door"})]


@pytest.mark.parametrize("ask", [{"id": "light.secret", "action": "on"}, {"id": "light.lamp", "action": "delete"}, {"id": "climate.hall", "action": "set", "value": 200}, {"id": "climate.hall", "action": "set", "value": "72"},
                                 {"id": "climate.hall", "action": "set", "value": True}, {"id": "climate.hall", "action": "set", "value": [74, 70]}, {"id": "climate.hall", "action": "mode", "value": "cool"}, {"id": "../../config", "action": "on"}, {}])
def test_anything_else_is_refused(client, pretend, ask):
    c = client()
    c.get("/api/home")
    assert c.post("/api/home/act", json=ask).status_code in (400, 404, 409)
    assert pretend.calls == []


def test_doors_can_need_the_pin(client, pretend):
    c = client(pin="true")
    assert c.post("/api/home/act", json={"id": "lock.door", "action": "on"}).status_code == 401 and pretend.calls == []
    assert c.post("/api/home/act", json={"id": "lock.door", "action": "off"}).status_code == 200  # locking is always allowed
    assert c.post("/api/home/act", json={"id": "light.lamp", "action": "on"}).status_code == 200


def test_keeps_last_state_when_home_assistant_is_down(client, pretend):
    c = client()
    c.get("/api/home")
    pretend.shutdown()
    pretend.server_close()
    again = client()
    v = again.get("/api/home").json
    assert v["error"] and v["devices"][0]["now"] == 68
    r = again.post("/api/home/act", json={"id": "light.lamp", "action": "on"})
    assert r.status_code == 409 and "Nothing was changed" in r.json["error"]


def test_wrong_key_is_explained(client):
    v = client(key="wrong").get("/api/home").json
    assert "key was not accepted" in v["error"]


def test_camera_picture(client, pretend):
    c = client()
    r = c.get("/api/home/picture/camera.yard")
    assert r.data == b"picture" and r.mimetype == "image/jpeg"
    assert c.get("/api/home/picture/light.lamp").status_code == 404 and c.get("/api/home/picture/camera.other").status_code == 404
    pretend.kind = "image/png"  # a tiny PNG is the stand-in drawing for cameras that only do live video
    assert c.get("/api/home/picture/camera.yard").status_code == 404
    pretend.kind = "image/jpeg"
    pretend.kind = "text/html"
    assert c.get("/api/home/picture/camera.yard").status_code == 404


@pytest.mark.parametrize("bad", ["devices: [kitchen]", "devices: [sun.sun]", "devices: [light.a, light.a]", "url: homeassistant.local", "devices: [5]", "alerts: [light.a]", "alerts: [{id: event.bell, camera: camera.a}]",
                                 "devices: [{id: light.a, pin: true}]", "devices: [{id: camera.a, pin: 'yes'}]", "devices: [{id: camera.a, pin: true}], alerts: [{id: event.bell, camera: camera.a}]"])
def test_bad_settings_are_explained(make_cfg, bad):
    with pytest.raises(config.ConfigError, match="home_assistant"):
        make_cfg("home_assistant: {" + bad + "}")


def test_hidden_until_set_up_and_sample_devices_in_demo(make_cfg):
    c = create_app(make_cfg("demo: false"), background=False).test_client()
    assert c.get("/api/state").json["devices"] is False and c.get("/api/home").json["devices"] == []
    d = create_app(make_cfg("demo: true"), background=False).test_client()
    assert d.get("/api/state").json["devices"] is True
    assert d.post("/api/home/act", json={"id": "light.porch", "action": "on"}).json["devices"][3]["state"] == "on"
    assert next(x for x in d.post("/api/home/act", json={"id": "climate.sample", "action": "mode", "value": "heat_cool"}).json["devices"])["low"] == 66


@pytest.fixture
def sound(make_cfg, pretend):
    row = lambda i, s, **a: {"entity_id": i, "state": s, "attributes": a}
    pretend.states = [row("light.dim", "on", brightness=128, supported_color_modes=["color_temp", "xy"]), row("light.plain", "on", supported_color_modes=["onoff"]), row("light.dark", "off", brightness=None, supported_color_modes=["brightness"]),
                      row("media_player.den", "playing", volume_level=0.29, is_volume_muted=False, media_title="Song", media_artist="Band", entity_picture="/x?token=abc", supported_features=1 | 4 | 8 | 16384), row("media_player.tv", "off", supported_features=128 | 1024)]
    cfg = f"home_assistant: {{url: 'http://127.0.0.1:{pretend.server_port}', devices: [{', '.join(r['entity_id'] for r in pretend.states)}]}}"
    c = create_app(make_cfg(cfg, HOME_ASSISTANT_TOKEN=KEY), background=False).test_client()
    c.devices = c.get("/api/home")
    return c


def test_brightness_and_volume_are_shown(sound):
    d = {x["id"]: x for x in sound.devices.json["devices"]}
    assert [(d[i]["dims"], d[i]["level"]) for i in ("light.dim", "light.dark")] == [(True, 50), (True, 0)] and d["light.plain"]["dims"] is False
    den, tv = d["media_player.den"], d["media_player.tv"]
    assert (den["volume"], den["muted"], den["title"], den["artist"]) == (29, False, "Song", "Band") and set(den["can"]) == {"pause", "volume", "mute", "play"}
    assert tv["volume"] is None and set(tv["can"]) == {"on", "louder", "quieter"}
    assert "token=" not in sound.devices.text


def test_brightness_and_volume_reach_home_assistant(sound, pretend):
    den = "media_player.den"
    for i, action, value in (("light.dark", "level", 40), (den, "volume", 0), (den, "volume", 55), (den, "mute", True), (den, "pause", None), ("media_player.tv", "on", None), ("media_player.tv", "louder", None)):
        assert sound.post("/api/home/act", json={"id": i, "action": action, "value": value}).status_code == 200
    assert [(p.removeprefix("/api/services/"), {k: v for k, v in d.items() if k != "entity_id"}) for p, d in pretend.calls] == [
        ("light/turn_on", {"brightness_pct": 40}), ("media_player/volume_set", {"volume_level": 0}), ("media_player/volume_set", {"volume_level": 0.55}), ("media_player/volume_mute", {"is_volume_muted": True}),
        ("media_player/media_pause", {}), ("media_player/turn_on", {}), ("media_player/volume_up", {})]


@pytest.mark.parametrize("i,action,value", [("light.dim", "level", 0), ("light.dim", "level", 101), ("light.dim", "level", True), ("light.dim", "level", "50"), ("light.dim", "volume", 5), ("media_player.den", "volume", -1), ("media_player.den", "volume", 5.5),
                                            ("media_player.den", "volume", None), ("media_player.den", "mute", "yes"), ("media_player.den", "next", None), ("media_player.den", "level", 5), ("media_player.tv", "volume", 5)])
def test_wrong_levels_are_refused(sound, pretend, i, action, value):
    assert sound.post("/api/home/act", json={"id": i, "action": action, "value": value}).status_code == 409 and pretend.calls == []


MORE = [("light.color", "on", {"brightness": 128, "supported_color_modes": ["color_temp", "xy"], "min_color_temp_kelvin": 3000}), ("light.white", "on", {"brightness": 128, "supported_color_modes": ["brightness"]}),
        ("fan.den", "on", {"percentage": 33, "supported_features": 49}), ("fan.old", "on", {"supported_features": 48}), ("cover.shade", "open", {"current_position": 70, "supported_features": 15, "device_class": "shade"}),
        ("cover.garage", "closed", {"current_position": 0, "supported_features": 15, "device_class": "garage"}), ("vacuum.bot", "docked", {}), ("sensor.out", "41.26", {"unit_of_measurement": "°F", "device_class": "temperature"}),
        ("binary_sensor.leak", "on", {"device_class": "moisture"}), ("binary_sensor.window", "off", {"device_class": "window"})]


@pytest.fixture
def more(make_cfg, pretend):
    pretend.states = [{"entity_id": i, "state": s, "attributes": a} for i, s, a in MORE] + [{"entity_id": i, "state": "x", "attributes": {}} for i in ("sensor.boring", "event.bell", "sun.sun")]
    cfg = f"home_assistant: {{url: 'http://127.0.0.1:{pretend.server_port}', doors_need_pin: true, devices: [{', '.join(i for i, _, _ in MORE)}]}}"
    c = create_app(make_cfg(cfg, HOME_ASSISTANT_TOKEN=KEY, FRAME_PIN="4321"), background=False).test_client()
    c.devices = {d["id"]: d for d in c.get("/api/home").json["devices"]}
    return c


def test_more_devices_are_shown(more):
    d = more.devices
    assert [(i, d[i]["slide"], d[i]["level"]) for i in d if d[i].get("dims")] == [("light.color", "Brightness", 50), ("light.white", "Brightness", 50), ("fan.den", "Speed", 33), ("cover.shade", "Position", 70)]
    assert "Red" in d["light.color"]["colors"] and d["light.white"]["colors"] == []
    assert [(d[i]["value"], d[i]["unit"], d[i]["warn"]) for i in ("sensor.out", "binary_sensor.leak", "binary_sensor.window")] == [("41.3", "°F", False), ("Detected", "", True), ("Closed", "", False)]
    assert d["cover.garage"]["pin"] and not d["cover.shade"]["pin"]


def test_more_changes_reach_home_assistant(more, pretend):
    for i, action, value in (("light.color", "color", "Red"), ("light.color", "color", "Warm"), ("fan.den", "level", 60), ("cover.shade", "level", 0), ("cover.shade", "on", None), ("vacuum.bot", "on", None), ("vacuum.bot", "off", None)):
        assert more.post("/api/home/act", json={"id": i, "action": action, "value": value}).status_code == 200
    assert [(p.removeprefix("/api/services/"), {k: v for k, v in d.items() if k != "entity_id"}) for p, d in pretend.calls] == [
        ("light/turn_on", {"rgb_color": [255, 40, 30]}), ("light/turn_on", {"color_temp_kelvin": 3000}), ("fan/set_percentage", {"percentage": 60}), ("cover/set_cover_position", {"position": 0}), ("cover/open_cover", {}), ("vacuum/start", {}), ("vacuum/return_to_base", {})]


@pytest.mark.parametrize("i,action,value,code", [("cover.garage", "level", 100, 409), ("cover.garage", "on", None, 401), ("light.white", "color", "Red", 409), ("light.color", "color", "Beige", 409), ("light.color", "color", ["Red"], 409), ("fan.old", "level", 50, 409),
                                                 ("sensor.out", "on", None, 409), ("binary_sensor.leak", "off", None, 409)])
def test_more_wrong_changes_are_refused(more, pretend, i, action, value, code):
    assert more.post("/api/home/act", json={"id": i, "action": action, "value": value}).status_code == code and pretend.calls == []


def test_setup_lists_useful_sensors_and_what_can_alert(more):
    more.post("/api/pin", json={"pin": "4321"})
    got = more.get("/api/setup").json["home"]
    ids = [d["id"] for d in got["devices"]]
    assert "sensor.out" in ids and "sensor.boring" not in ids and "event.bell" not in ids
    assert [d["id"] for d in got["alerts"]] == ["binary_sensor.leak", "binary_sensor.window", "event.bell"]


def test_a_doorbell_shows_once_and_old_presses_do_not(make_cfg, pretend, monkeypatch):
    import websocket
    from app import home
    pretend.states = [{"entity_id": "event.bell", "state": "2026-01-01T10:00:00", "attributes": {}}, {"entity_id": "binary_sensor.yard", "state": "off", "attributes": {}}]
    cfg = f"home_assistant: {{url: 'http://127.0.0.1:{pretend.server_port}', devices: [camera.door], alerts: [{{id: event.bell, camera: camera.door, sound: true}}, {{id: binary_sensor.yard, name: Yard, night: false}}]}}"
    app = create_app(make_cfg(cfg, HOME_ASSISTANT_TOKEN=KEY), background=False)
    web, house = app.test_client(), app.frame["home"]
    shown, sent = [], []

    def play(*steps):
        steps = iter(steps)

        class Socket:
            send = lambda self, text: sent.append(json.loads(text))
            settimeout = close = lambda self, *a: None

            def recv(self):
                a = web.get("/api/home/alert").json
                shown.append(a and a["name"])
                step = next(steps, None)
                if step is None:
                    raise websocket.WebSocketConnectionClosedException
                if step == "quiet":
                    raise websocket.WebSocketTimeoutException
                eid, state = step
                return json.dumps({"id": 1, "type": "event", "event": {"data": {"entity_id": eid, "new_state": {"state": state}}}})
        monkeypatch.setattr(house, "_socket", Socket)
        shown.clear()
        house.listen()

    play(("event.bell", "unavailable"), ("event.bell", "2026-01-01T10:00:00"), ("light.x", "on"), "quiet", ("event.bell", "2026-01-01T11:00:00"), ("binary_sensor.yard", "on"), ("binary_sensor.yard", "off"))
    assert shown == [None] * 5 + ["Someone is at the door", "Yard", "Yard"]
    assert [m["type"] for m in sent] == ["subscribe_events", "ping"]
    a = web.get("/api/home/alert").json
    assert (a["night"], a["sound"], a["camera"]) == (False, False, None) and web.get("/api/state").json["alerts"] is True
    later = home.time.monotonic() + 31
    monkeypatch.setattr(home.time, "monotonic", lambda: later)
    assert web.get("/api/home/alert").json is None


def test_a_locked_camera_shows_nothing_without_the_pin(make_cfg, pretend, monkeypatch):
    from app import server
    cfg = f"home_assistant: {{url: 'http://127.0.0.1:{pretend.server_port}', devices: [{{id: camera.yard, pin: true}}, camera.open]}}"
    app = create_app(make_cfg(cfg, HOME_ASSISTANT_TOKEN=KEY, FRAME_PIN="4321"), background=False)
    house, c, other = app.frame["home"], app.test_client(), app.test_client()
    monkeypatch.setattr(house, "live_options", lambda eid: {"configuration": {}})
    monkeypatch.setattr(house, "live_start", lambda eid, offer: {"live": "x"})
    ways = lambda who, eid="camera.yard": [who.get(f"/api/home/picture/{eid}").status_code, who.get(f"/api/home/live/{eid}").status_code, who.post(f"/api/home/live/{eid}", json={"offer": "v=0"}).status_code]
    assert ways(c) == [401] * 3 and ways(c, "camera.open")[1:] == [200, 200] and ways(c, "camera.other") == [404] * 3
    assert [d["pin"] for d in c.get("/api/home").json["devices"]] == [True, False]
    assert c.post("/api/pin", json={"pin": "0000"}).status_code == 409 and ways(c) == [401] * 3
    now = server.time.monotonic()
    monkeypatch.setattr(server.time, "monotonic", lambda: now)
    c.post("/api/pin", json={"pin": "4321"})
    assert ways(c) == [200] * 3 and ways(other) == [401] * 3  # one screen's PIN does not unlock another
    now += 200
    assert ways(c) == [200] * 3
    now += 101  # watching does not stretch the five minutes
    assert ways(c) == [401] * 3


def test_a_locked_camera_stays_locked_when_no_pin_is_set(make_cfg, pretend):
    cfg = f"home_assistant: {{url: 'http://127.0.0.1:{pretend.server_port}', devices: [{{id: camera.yard, pin: true}}]}}"
    c = create_app(make_cfg(cfg, HOME_ASSISTANT_TOKEN=KEY), background=False).test_client()
    assert c.post("/api/pin", json={"pin": ""}).status_code == 409 and c.get("/api/home/picture/camera.yard").status_code == 401
