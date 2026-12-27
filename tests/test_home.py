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
    pretend.kind = "text/html"
    assert c.get("/api/home/picture/camera.yard").status_code == 404


@pytest.mark.parametrize("bad", ["devices: [kitchen]", "devices: [sensor.power]", "devices: [light.a, light.a]", "url: homeassistant.local", "devices: [5]"])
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
