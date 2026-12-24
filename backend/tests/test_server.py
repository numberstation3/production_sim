"""The whole backend: REST, WebSocket, simulation thread and ADS."""

import json
import time

import pytest
from fastapi.testclient import TestClient
from test_ads import wait
from test_cad import binary_stl, cube_triangles

from prodsim import ads, plcif
from prodsim.fakeplc import Nc, NcAxis, Plc, Runtime
from prodsim.motion import ATTACHED, DETECT, EXISTS, MOUNT_OK, decode
from prodsim.project import Workspace
from prodsim.recorder import read_frames
from prodsim.server import create_app

IP = "127.0.0.4"


class Browser:
    """What the browser knows: the last messages and the state of all objects."""

    def __init__(self, ws):
        self.ws = ws
        self.messages, self.objects, self.events = {}, {}, []
        self.time = 0.0

    def receive(self):
        m = self.ws.receive()
        if m.get("bytes"):
            self.time, key, _, records = decode(m["bytes"])
            if key:
                self.objects = {}
            self.objects |= {int(r["id"]): r for r in records}
        else:
            data = json.loads(m["text"])
            self.messages[data["type"]] = data
            if data["type"] == "events":
                self.events += [e[1:] for e in data["events"]]

    def until(self, condition, seconds=8.0):
        end = time.monotonic() + seconds
        while not condition(self):
            assert time.monotonic() < end, "timeout"
            self.receive()

    def x(self, oid):
        return round(float(self.objects[oid]["pos"][0]), 3) if oid in self.objects else None


@pytest.fixture(autouse=True)
def short_waiting_time(monkeypatch):
    monkeypatch.setattr(ads, "RETRY", 0.1)


@pytest.fixture
def client(tmp_path):
    workspace = Workspace(tmp_path)
    workspace.create("Zelle")
    with TestClient(create_app(workspace, "Zelle"), base_url="http://localhost") as c:
        yield c


@pytest.fixture
def browser(client):
    with client.websocket_connect("/ws") as ws:
        b = Browser(ws)
        b.until(lambda b: "status" in b.messages and b.time >= 0)
        yield b


@pytest.fixture
def twincat():
    nc = Nc([NcAxis(1, "Förderer")])
    plc = Plc(50, {"MAIN.bLight": "BOOL"})
    r = Runtime({501: nc, 851: plc}, IP)
    yield nc.axes[0], plc
    r.close()


def template(client, kind, params=None, **more):
    r = client.post("/api/objects/template", json={"kind": kind, "params": params or {}, **more})
    assert r.status_code == 200, r.text
    return r.json()


def patch(client, oid, **changes):
    r = client.patch(f"/api/objects/{oid}", json=changes)
    assert r.status_code == 200, r.text


def projects(client):
    """Names of all projects, the newest first."""
    found = client.get("/api/projects").json()["projects"]
    assert all(time.time() - p["saved"] < 60 for p in found)
    return [p["name"] for p in found]


def test_projects(client):
    assert projects(client) == ["Zelle"]
    assert client.post("/api/projects", json={"name": "Zelle"}).status_code == 400
    assert client.post("/api/projects", json={"name": "Neu"}).status_code == 200
    assert client.post("/api/projects/Neu/copy", json={"name": "Kopie"}).status_code == 200
    assert client.post("/api/projects/fehlt/open").status_code == 400
    assert projects(client) == ["Kopie", "Neu", "Zelle"]


def test_project_file_over_http(client, browser):
    """Save the cell as a file and load it again later."""
    oid = template(client, "box", pose={"x": 5})
    client.patch(f"/api/objects/{oid}", json={"name": "Zuführung"})
    client.post("/api/projects/Zelle/copy", json={"name": "Zelle Süd"})
    file = client.get("/api/projects/Zelle Süd/file")
    assert file.headers["content-disposition"] == "attachment; filename*=UTF-8''Zelle%20S%C3%BCd.zip"
    patch(client, oid, pose={"x": 7})  # goes on after that

    r = client.post("/api/projects/file", params={"name": "Zelle Süd.zip"}, content=file.content)
    assert (r.status_code, r.json()) == (200, "Zelle Süd 2")
    browser.until(lambda b: b.messages["scene"]["project"] == "Zelle Süd 2" and b.x(oid) == 5)
    assert browser.messages["scene"]["scene"]["objects"][0]["name"] == "Zuführung"

    # another file changes nothing
    r = client.post("/api/projects/file", params={"name": "Foto.zip"}, content=b"abc")
    assert (r.status_code, r.json()["detail"]) == (
        400,
        "Foto.zip ist beschädigt oder keine Projektdatei des Simulators",
    )
    assert projects(client) == ["Zelle Süd 2", "Zelle Süd", "Zelle"]
    assert client.app.state.sim.editor.project.name == "Zelle Süd 2"
    assert client.get("/api/projects/fehlt/file").status_code == 400


def test_rename_a_project(client, browser):
    oid = template(client, "box", pose={"x": 5})
    client.post("/api/projects", json={"name": "Andere"})
    assert client.patch("/api/projects/Zelle", json={"name": "Andere"}).status_code == 400
    assert client.patch("/api/projects/Zelle", json={"name": "Linie 1"}).status_code == 200
    assert projects(client) == ["Andere", "Linie 1"]
    assert client.app.state.sim.editor.project.name == "Andere"

    # the open one stays open, also in live mode
    client.post("/api/projects/Linie 1/open")
    client.post("/api/live", json={"on": True})
    client.post("/api/recording", json={"on": True})
    r = client.patch("/api/projects/Linie 1", json={"name": "Linie 2"})
    assert (r.status_code, "zuerst die Aufnahme beenden" in r.json()["detail"]) == (400, True)
    name = client.post("/api/recording", json={"on": False}).json()
    assert client.patch("/api/projects/Linie 1", json={"name": "Linie 2"}).status_code == 200
    browser.until(lambda b: b.messages["scene"]["project"] == "Linie 2" and b.messages["status"]["live"])
    assert [r["name"] for r in client.get("/api/recordings").json()] == [name]
    client.post("/api/live", json={"on": False})
    patch(client, oid, pose={"x": 7})
    client.post("/api/projects/Andere/open")
    client.post("/api/projects/Linie 2/open")
    browser.until(lambda b: b.x(oid) == 7)


def test_delete_a_project(client, browser):
    oid = template(client, "box", pose={"x": 5})
    client.post("/api/projects/Zelle/copy", json={"name": "Kopie"})
    assert client.delete("/api/projects/fehlt").status_code == 400
    assert client.delete("/api/projects/Zelle").json().endswith("Papierkorb/Zelle")
    assert projects(client) == ["Kopie"]
    browser.until(lambda b: b.messages["scene"]["project"] == "Kopie" and b.x(oid) == 5)

    # the open one, while it runs
    client.post("/api/live", json={"on": True})
    client.post("/api/recording", json={"on": True})
    assert client.delete("/api/projects/Kopie").status_code == 200
    browser.until(lambda b: b.messages["scene"]["project"] is None and not b.objects)
    browser.until(lambda b: not b.messages["status"]["live"] and not b.messages["status"]["recording"])
    assert projects(client) == []
    r = client.post("/api/objects/template", json={"kind": "box", "params": {}})
    assert (r.status_code, r.json()["detail"]) == (400, "Es ist kein Projekt geöffnet")
    assert client.post("/api/projects", json={"name": "Zelle"}).status_code == 200


def test_disk_is_full(client, browser, monkeypatch):
    oid = template(client, "box", pose={"x": 5})
    browser.until(lambda b: b.x(oid) == 5)

    def full(*_):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr("prodsim.project.os.replace", full)
        r = client.patch(f"/api/objects/{oid}", json={"pose": {"x": 7}})
    assert (r.status_code, r.json()["detail"]) == (
        500,
        "Lesen oder Speichern ist nicht möglich: No space left on device",
    )
    assert client.get(f"/api/objects/{oid}/pose").json()["x"] == 5  # not done, so nothing is lost later


def test_templates_describe_their_parameters(client):
    found = {t["kind"]: t for t in client.get("/api/templates").json()}
    l1 = found["robot"]["params"][0]
    assert (l1["name"], l1["title"], l1["symbol"]) == ("l1", "Arm length L1", "L1")
    assert (l1["default"], l1["unit"], l1["min"], l1["extra"]) == (270, "mm", 0, False)
    assert found["frame"]["params"] == []
    # first the dimensions of TwinCAT, then those that only the simulator needs
    delta = found["delta"]
    assert [p["name"] for p in delta["params"]] == [
        "inner",
        "outer",
        "base",
        "tcp",
        "height",
        "stand",
        "body",
    ]
    assert [p["name"] for p in delta["params"] if p["extra"]] == ["height", "stand", "body"]
    assert (delta["tc_type"], delta["tc_function"]) == ("3D-Delta Type 1 (P_3C)", "TF5112")
    # all types of TF5110-TF5113
    types = [t for t in found.values() if t["tc_type"]]
    assert len({t["tc_type"] for t in types}) == len(types) == 24
    assert {t["tc_function"] for t in types} == {"TF5111", "TF5112", "TF5113"}


def test_sketch_of_a_kinematic(client):
    delta = next(t for t in client.get("/api/templates").json() if t["kind"] == "delta")
    texts = {t["text"] for t in delta["sketch"]["texts"]}
    assert {"L1", "L2", "D", "d", "M1", "M2", "M3", "X", "Z"} <= texts
    r = client.post("/api/templates/delta/sketch", json={"inner": 300})
    assert r.status_code == 200
    assert r.json()["paths"] != delta["sketch"]["paths"]
    for params, text in (
        ({"inner": 0}, "„Inner arm length“ muss größer als 0 sein"),
        ({"inner": 10, "outer": 20, "base": 400}, "Mit diesen Maßen passen die Teile in keiner Stellung"),
    ):
        r = client.post("/api/templates/delta/sketch", json=params)
        assert r.status_code == 400
        assert text in r.json()["detail"]
    assert client.post("/api/templates/table/sketch", json={}).json() is None
    assert client.post("/api/templates/fehlt/sketch", json={}).status_code == 404


def test_jog_a_closed_kinematic(client, browser):
    """The browser asks for the poses while a slider moves, the project does not change."""
    top = template(client, "delta", {"body": False})
    ids = client.app.state.sim.editor.scene.get(top).template.ids
    motor, flange = ids[2], ids[-1]
    browser.until(lambda b: flange in b.objects)
    before = browser.objects[flange]["pos"].tolist()
    assert browser.messages["scene"]["closed"] == {str(i): top for i in ids}
    browser.ws.send_json({"type": "jog", "n": 7, "values": {motor: 25}})
    browser.until(lambda b: "jog" in b.messages)
    answer = browser.messages.pop("jog")
    assert (answer["n"], answer["values"]) == (7, {str(motor): 25})
    assert answer["poses"][str(flange)]["z"] < -400
    browser.ws.send_json({"type": "jog", "n": 8, "values": {motor: 1000}})
    browser.until(lambda b: "jog" in b.messages)
    assert "poses" in browser.messages.pop("jog")  # an angle has no end
    # the same position for good
    patch(client, motor, axis={"value": 25})
    browser.until(lambda b: b.objects[flange]["pos"][2] < before[2] - 1)
    shown = browser.objects[flange]["pos"]
    mcs = browser.objects[ids[1]]["pos"]
    assert shown[2] - mcs[2] == pytest.approx(answer["poses"][str(flange)]["z"], abs=1e-3)


def test_jog_to_an_impossible_position(client, browser):
    top = template(client, "stewart", {"body": False})
    motor = client.app.state.sim.editor.scene.get(top).template.ids[3]
    browser.ws.send_json({"type": "jog", "n": 1, "values": {motor: 1}})
    browser.until(lambda b: "jog" in b.messages)
    assert "nicht möglich" in browser.messages["jog"]["error"]
    r = client.patch(f"/api/objects/{motor}", json={"axis": {"value": 1}})
    assert r.status_code == 400
    assert "Stewart-Plattform" in r.json()["detail"]


def test_edit_and_undo_reach_the_browser(client, browser):
    oid = template(client, "box", {"x": 20}, pose={"x": 5})
    browser.until(lambda b: b.x(oid) == 5)
    assert browser.messages["scene"]["scene"]["objects"][0]["geometry"]["size"] == [20, 100, 50]
    patch(client, oid, pose={"x": 7})
    browser.until(lambda b: b.x(oid) == 7)
    client.post("/api/undo")
    browser.until(lambda b: b.x(oid) == 5 and b.messages["scene"]["redo"])
    client.post("/api/undo")
    browser.until(lambda b: not b.objects)


def test_change_several_objects(client, browser):
    a, b = template(client, "box"), template(client, "box")
    r = client.patch("/api/objects", json={a: {"pose": {"x": 3}}, b: {"pose": {"x": 4}}})
    assert r.status_code == 200
    browser.until(lambda x: (x.x(a), x.x(b)) == (3, 4))
    client.post("/api/undo")
    browser.until(lambda x: (x.x(a), x.x(b)) == (0, 0))


def test_errors_have_a_text(client):
    r = client.patch("/api/objects/99", json={"name": "x"})
    assert r.status_code == 404
    oid = template(client, "box")
    r = client.patch(f"/api/objects/{oid}", json={"pose": {"x": "abc"}})
    assert r.status_code == 400
    assert "pose.x" in r.json()["detail"]
    r = client.post("/api/objects/template", json={"kind": "robot", "params": {"l1": -5}})
    assert r.status_code == 400


def test_import_over_http(client):
    data = binary_stl(cube_triangles())
    r = client.post("/api/assets", params={"name": "Würfel.stl"}, content=data).json()
    assert (r["triangles"], r["max"]) == (12, [10, 10, 10])
    oid = client.post("/api/objects/asset", json={"asset": r["asset"]}).json()
    assert oid > 0
    glb = client.get(f"/api/assets/{r['asset']}.glb")
    assert glb.content[:4] == b"glTF"
    assert client.get(f"/api/assets/{r['asset']}.json").json()["nodes"][0]["name"] == "Würfel"
    for name in ("../project.json", "%2e%2e%2fproject.json", "fehlt.glb"):
        assert client.get(f"/api/assets/{name}").status_code == 404
    r = client.post("/api/assets", params={"name": "x.step"}, content=b"abc")
    assert (r.status_code, r.json()["detail"]) == (400, "Die Datei ist keine lesbare STEP-Datei")


def test_foreign_pages_are_refused(client):
    r = client.post("/api/undo", headers={"Origin": "http://example.com"})
    assert r.status_code == 403
    assert client.get("/api/projects", headers={"Host": "example.com"}).status_code == 400
    with pytest.raises(Exception), client.websocket_connect("/ws", headers={"Origin": "http://example.com"}):  # noqa: B017
        pass


def test_live_by_hand_without_twincat(client, browser):
    """Without a PLC the user can move axes and attach parts."""
    axis = template(client, "linear")
    carriage = axis + 1
    part = template(client, "box", pose={"x": 30})
    assert client.post("/api/live", json={"on": True}).status_code == 200
    browser.until(lambda b: b.messages["status"]["live"])
    assert client.patch(f"/api/objects/{part}", json={"name": "x"}).status_code == 400  # locked
    browser.ws.send_json({"type": "attach", "id": part, "to": carriage})
    browser.until(lambda b: b.objects[part]["flags"] & ATTACHED)
    browser.ws.send_json({"type": "axis", "id": carriage, "q": 100})
    browser.until(lambda b: b.x(part) == 130)
    browser.ws.send_json({"type": "attach", "id": part, "to": None})
    browser.until(lambda b: not b.objects[part]["flags"] & ATTACHED)
    client.post("/api/reset")
    browser.until(lambda b: b.x(part) == 30)
    client.post("/api/live", json={"on": False})
    browser.until(lambda b: not b.messages["status"]["live"])


def test_twincat_moves_the_scene(client, browser, twincat, tmp_path):
    axis, plc = twincat
    base = template(client, "linear", {"stroke": 500})
    carriage = base + 1
    patch(client, carriage, axis={"link": {"name": "Förderer"}, "scale": 2, "offset": 1})
    part = template(client, "box", {"x": 10, "y": 10, "z": 10}, pose={"z": 80})
    patch(client, part, name="Gehäuse", ref=base)
    lid = template(client, "box", {"x": 10, "y": 10, "z": 10}, pose={"z": 90.2})
    patch(client, lid, mount={"to": "Gehäuse", "pose": {"z": 10}})
    light = template(client, "beam", pose={"x": 201, "y": -100, "z": 85, "u": 90})
    patch(client, light, sensor={"symbol": "MAIN.bLight", "types": ["Gehäuse"]})
    client.patch("/api/scene", json={"ads": {"enabled": True, "ip": IP}})
    browser.until(lambda b: b.messages["status"]["ads"]["raw"] == {str(carriage): 0})
    client.post("/api/live", json={"on": True})
    client.post("/api/recording", json={"on": True})

    o = {i: plc.obj[i - 1] for i in (carriage, part, lid, light)}
    wait(lambda: o[part]["bExists"] and plc.ctrl.bLive)
    assert o[part]["sName"].decode("cp1252") == "Gehäuse"
    with plc.lock:
        plc.ctrl.bCycle = True
        for i, to in ((part, carriage), (lid, part)):
            o[i]["AttachedTo"], o[i]["bAttach"] = to, True
    wait(lambda: o[lid]["bAttached"] and o[lid]["bMountOk"])
    assert o[lid]["fMountDev"] == pytest.approx(0.2)
    axis.actual = 50.0
    wait(lambda: o[carriage]["stPose"][0] == 101)
    wait(lambda: o[lid]["stPose"][0] == 100)  # attached while the carriage stood at the offset of 1 mm
    axis.actual = 100.0
    wait(lambda: plc["MAIN.bLight"])
    assert (o[light]["bDetect"], o[light]["nObject"]) == (True, part)
    browser.until(lambda b: b.x(lid) == 200 and b.objects[light]["flags"] & DETECT)
    assert browser.objects[lid]["flags"] & MOUNT_OK
    with plc.lock:
        o[part]["bRemove"] = True
    browser.until(lambda b: not b.objects[lid]["flags"] & EXISTS)
    wait(lambda: not o[lid]["bExists"])
    browser.until(lambda b: ["remove", part, 0] in b.events)
    assert ["attach", lid, part] in browser.events
    assert plc.ctrl.nLifeCount > 0

    name = client.post("/api/recording", json={"on": False}).json()
    info = client.get(f"/api/recordings/{name}").json()
    assert len(info["cycles"]) == 1
    rows = {(r["id"], r["kind"]): r["spans"] for r in info["rows"]}
    assert (base, "axis") in rows  # the group of the template with a single axis
    assert rows[part, "part"][0][2] == carriage
    assert rows[lid, "part"][0][2] == part
    assert rows[light, "sensor"][0][2] == part
    # the lid has gone with the product
    assert rows[lid, "part"][0][1] == rows[part, "part"][0][1] < info["duration"]
    data = client.get(f"/api/recordings/{name}/frames").content
    (tmp_path / "x.rec").write_bytes(data)
    frames = list(read_frames(tmp_path / "x.rec"))
    assert frames[0][1]  # starts with a complete frame
    assert len(frames[0][2]) == 5
    way = [float(r["pos"][0]) for _, _, records in frames for r in records if r["id"] == lid]
    assert (way[0], way[-1]) == (0, 200)
    assert [r["name"] for r in client.get("/api/recordings").json()] == [name]
    assert client.delete(f"/api/recordings/{name}").status_code == 200
    assert client.get("/api/recordings").json() == []


def test_ends_of_an_axis_with_twincat(client, browser, twincat):
    """The limit switch goes into the variable of the machine, leaving the range is reported."""
    axis, plc = twincat
    carriage = template(client, "linear", {"stroke": 100}) + 1
    patch(client, carriage, axis={"link": {"name": "Förderer"}, "at_max": "MAIN.bLight"})
    client.patch("/api/scene", json={"ads": {"enabled": True, "ip": IP}})
    client.post("/api/live", json={"on": True})
    o = plc.obj[carriage - 1]
    wait(lambda: o["bExists"] and plc.ctrl.bLive and not plc["MAIN.bLight"])
    axis.actual = 99.8
    wait(lambda: plc["MAIN.bLight"])
    assert o["nError"] == 0
    axis.actual = 112.0
    wait(lambda: o["nError"] == plcif.ERR_RANGE and plc["MAIN.bLight"])
    browser.until(lambda b: b.x(carriage) == 112 and int(b.objects[carriage]["error"]) == plcif.ERR_RANGE)
    axis.actual = 40.0
    wait(lambda: o["nError"] == 0 and not plc["MAIN.bLight"])
    browser.until(lambda b: b.x(carriage) == 40)
    assert [e for e in browser.events if e[0] in ("below", "above")] == [["above", carriage, 0]]


def test_choices_for_links(client, browser, twincat):
    template(client, "box")
    client.patch("/api/scene", json={"ads": {"enabled": True, "ip": IP}})
    browser.until(lambda b: b.messages["status"]["ads"]["steps"][3]["state"] == "ok")
    assert client.get("/api/ads/axes").json() == [{"id": 1, "name": "Förderer", "unit": "mm"}]
    assert client.get("/api/ads/symbols").json() == [{"name": "MAIN.bLight", "type": "BOOL", "comment": ""}]
    plc = twincat[1]
    plc.change_program()
    browser.until(lambda b: b.messages["status"]["ads"]["lost"])
    lost = browser.messages["status"]["ads"]["lost"]
    assert lost["text"] == "Das SPS-Programm wurde geändert"
    assert abs(lost["time"] - time.time()) < 5
    client.patch("/api/scene", json={"ads": {"enabled": False}})
    browser.until(lambda b: not b.messages["status"]["ads"]["online"])
    browser.until(lambda b: b.messages["status"]["ads"]["lost"] is None)
    assert client.get("/api/ads/axes").json() == []
    assert client.get("/api/ads/symbols").status_code == 400


def test_enum_for_the_plc(client):
    template(client, "box")
    template(client, "table")
    text = client.get("/api/plc/E_SimObj.TcDUT").text
    assert text[text.index("(") : text.index("END_TYPE")].split("\r\n") == [
        "(",
        "\tWorld := 0,        // no object: attach a part to it to let it go",
        "\tQuader := 1,       // object in the world",
        "\tArbeitstisch := 2  // object in the world",
        ") UINT;",
        "",
    ]


def test_settings_in_live_mode(client):
    a, b = (template(client, "box") for _ in range(2))
    patch(client, b, axis={"type": "lin"})  # objects that never move cannot collide
    sim = client.app.state.sim.engine.sim
    client.post("/api/live", json={"on": True})
    wait(lambda: sim.collisions == {(a, b)})
    pair = [["Quader", "Quader 2"]]
    assert client.patch("/api/scene", json={"collision_ignore": pair}).status_code == 200
    wait(lambda: not sim.collisions)
    assert sim.live
    assert client.patch("/api/scene", json={"ads": {"enabled": True}}).status_code == 400


def test_recording_needs_the_live_mode(client):
    assert client.post("/api/recording", json={"on": True}).status_code == 400


def test_camera_asks_for_the_present_state(client, browser):
    template(client, "box")
    browser.ws.send_json({"type": "expose", "n": 7})
    while True:
        m = browser.ws.receive()
        if m.get("bytes") and decode(m["bytes"])[2]:
            _, key, request, records = decode(m["bytes"])
            assert (key, request, len(records)) == (True, 7, 1)
            break
