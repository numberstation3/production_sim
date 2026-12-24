"""The link against a stand-in for TwinCAT, over real ADS and TCP."""

import threading
import time

import numpy as np
import pytest

from prodsim import ads, plcif
from prodsim.ads import Link, Symbol
from prodsim.fakeplc import Fault, Nc, NcAxis, Plc, Runtime, Variable
from prodsim.model import AdsConfig, Axis, AxisLink, Obj, Scene, Sensor

IP = "127.0.0.2"  # not the address of the demo


def scene(*links, sensors=(), cfg=None, first=1):
    objects = [
        Obj(id=k, name=f"A{k}", axis=Axis(type="lin", link=link)) for k, link in enumerate(links, first)
    ]
    objects += [
        Obj(id=k, name=f"S{k}", sensor=Sensor(type="beam", symbol=s, invert=inv))
        for k, (s, inv) in enumerate(sensors, 40)
    ]
    return Scene(objects=objects, ads=cfg or AdsConfig(enabled=True, ip=IP))


def nc(name, actual=True):
    return AxisLink(source="nc", name=name, actual=actual)


def plc(name):
    return AxisLink(source="plc", name=name)


@pytest.fixture(autouse=True)
def short_waiting_time(monkeypatch):
    monkeypatch.setattr(ads, "RETRY", 0.1)


@pytest.fixture
def axes():
    return [NcAxis(1, "Roboter A1", "°", 10.5, 11), NcAxis(7, "Förderer", "mm", 600.25, 601)]


@pytest.fixture
def nc_device(axes):
    return Nc(axes)


@pytest.fixture
def plc_device():
    return Plc(
        50, {"MAIN.fPos": "LREAL", "MAIN.bClose": "BOOL", "GVL_IO.bLight": "BOOL", "MAIN.nStep": "INT"}
    )


@pytest.fixture
def runtime(nc_device, plc_device):
    r = Runtime({501: nc_device, 851: plc_device}, IP)
    yield r
    r.close()


@pytest.fixture
def link():
    r = Link()
    yield r
    r.close()


def wait(condition, seconds=8.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timeout"
        time.sleep(0.005)


def states(link):
    return [s.state for s in link.steps]


def test_axes(runtime, link):
    link.load(scene(nc("förderer"), nc("Roboter A1"), nc("Roboter A1", actual=False)))
    wait(lambda: link.online and states(link)[3] == "ok")
    values, commands = link.read()
    assert values == {1: 600.25, 2: 10.5, 3: 11}
    assert commands is not None
    assert [(a.id, a.name, a.unit) for a in link.axes()] == [(1, "Roboter A1", "°"), (7, "Förderer", "mm")]
    assert states(link) == ["ok", "ok", "ok", "ok"]
    assert "2 Achsen gefunden, 3 verknüpft" in link.steps[2].text


def test_nc_without_sum_commands(runtime, nc_device, link):
    nc_device.knows_sum = False
    link.load(scene(nc("Förderer"), nc("Roboter A1")))
    wait(lambda: link.online)
    for _ in range(3):
        assert link.read()[0] == {1: 600.25, 2: 10.5}


def test_unknown_axis_and_variable(runtime, link):
    links = (nc("X9"), plc("MAIN.nix"), nc("Förderer"), nc(""), plc(""))
    link.load(scene(*links, sensors=[("MAIN.fPos", False)]))
    wait(lambda: states(link)[3] == "error")
    errors = link.errors()
    assert "X9" in errors[1]
    assert "MAIN.nix" in errors[2]
    assert errors[4] == "Für „A4“ ist noch nichts ausgewählt"
    assert errors[5] == "Für „A5“ ist noch nichts ausgewählt"
    assert "kein BOOL" in errors[40]
    assert link.read()[0] == {3: 600.25}


def test_two_sensors_on_one_variable(runtime, plc_device, link):
    link.load(scene(sensors=[("GVL_IO.bLight", False), ("gvl_io.blight", False)]))
    wait(lambda: states(link)[3] == "error")
    assert link.errors() == {41: "SPS-Variable „gvl_io.blight“ gehört schon zu „S40“"}
    link.write(bytes(8), {}, {(40, "detect"): True, (41, "detect"): False})
    assert plc_device["GVL_IO.bLight"]


def test_limit_switches_of_an_axis(runtime, plc_device, link):
    def cylinder(at_max):
        axis = Axis(type="lin", min=0, max=50, at_min="GVL_IO.bLight", at_max=at_max)
        return Scene(objects=[Obj(id=7, name="Zylinder", axis=axis)], ads=AdsConfig(enabled=True, ip=IP))

    link.load(cylinder("MAIN.bClose"))
    wait(lambda: states(link)[3] == "ok")
    for back, front in ((True, False), (False, False), (False, True)):
        link.write(bytes(8), {}, {(7, "min"): back, (7, "max"): front})
        assert (plc_device["GVL_IO.bLight"], plc_device["MAIN.bClose"]) == (back, front)
    # one variable cannot tell both ends, but still one of them
    link.load(cylinder("gvl_io.blight"))
    wait(lambda: states(link)[3] == "error")
    assert link.errors() == {7: "SPS-Variable „gvl_io.blight“ gehört schon zu „Zylinder“"}
    link.write(bytes(8), {}, {(7, "min"): True, (7, "max"): False})
    assert plc_device["GVL_IO.bLight"]


def test_a_command_is_never_overwritten(runtime, plc_device, link):
    """A variable that moves an axis cannot also be the one of a limit switch or a sensor."""
    s = scene(plc("MAIN.bClose"), sensors=[("main.bclose", False)])
    s.objects[0].axis.at_min = "MAIN.bClose"
    plc_device["MAIN.bClose"] = True
    link.load(s)
    wait(lambda: states(link)[3] == "error")
    assert link.errors() == {
        1: "SPS-Variable „MAIN.bClose“ steuert schon „A1“",
        40: "SPS-Variable „main.bclose“ steuert schon „A1“",
    }
    link.write(bytes(8), {}, {(1, "min"): False, (40, "detect"): False})
    assert plc_device["MAIN.bClose"]
    assert link.read()[0] == {1: 1}


def test_variable_that_refuses_to_be_written(nc_device, link):
    """E.g. a constant. The rest of the link must not suffer."""

    class Strict(Plc):
        def write(self, group, offset, data):
            if group == ads.SYM_VALUE and self._handles[offset] is self.variables["GVL_CONST.BFIX"]:
                raise Fault(0x704)
            super().write(group, offset, data)

    device = Strict(50, {"GVL_Const.bFix": "BOOL", "GVL_IO.bLight": "BOOL"})
    r = Runtime({501: nc_device, 851: device}, IP)
    try:
        sensors = [("GVL_Const.bFix", False), ("GVL_IO.bLight", False)]
        link.load(scene(nc("Förderer"), sensors=sensors))
        wait(lambda: states(link)[3] == "error")
        assert link.errors() == {40: "SPS-Variable „GVL_Const.bFix“ lässt sich nicht beschreiben"}
        link.write(bytes(8), {}, {(40, "detect"): True, (41, "detect"): True})
        assert link.read()[0] == {1: 600.25}
        assert device["GVL_IO.bLight"]
        assert link.lost is None
    finally:
        r.close()


def test_variables_of_the_plc_as_axes(runtime, plc_device, link):
    link.load(scene(plc("main.fpos"), plc("MAIN.bClose"), plc("MAIN.nStep")))
    wait(lambda: states(link)[3] == "ok")
    plc_device["MAIN.fPos"], plc_device["MAIN.bClose"], plc_device["MAIN.nStep"] = 12.5, True, -3
    assert link.read()[0] == {1: 12.5, 2: 1.0, 3: -3.0}


def test_commands(runtime, plc_device, link):
    link.load(scene())
    wait(lambda: states(link)[3] == "ok")
    with plc_device.lock:
        plc_device.obj[4]["bAttach"], plc_device.obj[4]["AttachedTo"] = True, 17
        plc_device.obj[49]["bRemove"] = True
        plc_device.ctrl.bCycle = True
    _, data = link.read()
    assert (data.reset, data.cycle) == (False, True)
    assert set(data.commands) == {5, 50}
    c = data.commands[5]
    assert (c.attach, c.attached_to, c.remove, c.refill) == (True, 17, False, False)
    assert data.commands[50].remove


def record(**values):
    r = np.zeros(1, plcif.OBJ_STATE)
    for k, v in values.items():
        r[k] = v
    return r.tobytes()


def test_states_are_written_without_touching_the_commands(runtime, plc_device, link):
    plc_device.obj[2]["AttachedTo"] = 9
    plc_device.obj[30]["sName"] = b"old project"
    link.load(scene(nc("Förderer"), sensors=[("GVL_IO.bLight", True)]))
    wait(lambda: states(link)[3] == "ok")
    ctrl = np.array([(True, False, plcif.VERSION, 42)], plcif.CTRL_STATE).tobytes()
    pose = (1.5, 2, 3, 4, 5, 6)
    link.write(ctrl, {3: record(bExists=True, stPose=pose, sName=b"Teil")}, {(40, "detect"): False})
    o = plc_device.obj[2]
    assert (o["bExists"], o["AttachedTo"], o["sName"]) == (True, 9, b"Teil")
    assert o["stPose"].tolist() == list(pose)
    assert plc_device.obj[30]["sName"] == b""
    assert plc_device.ctrl.nLifeCount == 42
    assert plc_device["GVL_IO.bLight"]  # inverted: TRUE while nothing is detected
    link.write(ctrl, {}, {(40, "detect"): True})
    assert not plc_device["GVL_IO.bLight"]


def test_two_simulators_on_one_plc(runtime, plc_device, link):
    """The second one only reads the variables, until the first one has ended."""
    ended = threading.Event()

    def other() -> None:
        while not ended.wait(0.005):
            with plc_device.lock:
                plc_device.ctrl.nLifeCount += 1

    plc_device.ctrl.nLifeCount = 1
    plc_device["MAIN.fPos"] = 12.5
    thread = threading.Thread(target=other, daemon=True)
    thread.start()
    link.load(scene(plc("MAIN.fPos"), sensors=[("GVL_IO.bLight", False)]))
    wait(lambda: "ein anderer Simulator schreibt schon in GVL_Sim" in link.steps[3].text)
    assert states(link) == ["ok", "ok", "ok", "error"]
    assert link.read() == ({1: 12.5}, None)
    ctrl = np.array([(True, False, plcif.VERSION, 0)], plcif.CTRL_STATE).tobytes()
    link.write(ctrl, {1: record(bExists=True)}, {(40, "detect"): True})
    assert not (plc_device.ctrl.bLive or plc_device.obj[0]["bExists"] or plc_device["GVL_IO.bLight"])
    ended.set()
    thread.join()
    wait(lambda: states(link)[3] == "ok")
    link.write(ctrl, {1: record(bExists=True)}, {(40, "detect"): True})
    assert plc_device.ctrl.bLive and plc_device.obj[0]["bExists"] and plc_device["GVL_IO.bLight"]


def test_change_of_the_scene_takes_new_axes(runtime, plc_device, link):
    link.load(scene(nc("Förderer")))
    wait(lambda: states(link)[3] == "ok")
    for name in ("Roboter A1", "Förderer", "Roboter A1"):
        link.load(scene(nc(name)))
        expected = {"Roboter A1": 10.5, "Förderer": 600.25}[name]
        wait(lambda expected=expected: link.read()[0] == {1: expected})
    wait(lambda: plc_device.open_handles == 52)  # old handles are released


def test_connects_when_twincat_starts_later_and_again_after_a_restart(nc_device, plc_device, link):
    link.load(scene(nc("Förderer")))
    wait(lambda: states(link)[0] == "error")
    assert "geschlossen" in link.steps[0].text
    for _ in range(2):
        r = Runtime({501: nc_device, 851: plc_device}, IP)
        try:
            wait(lambda: states(link)[3] == "ok")
            assert link.read()[0] == {1: 600.25}
        finally:
            r.close()
        wait(lambda: link.read() == ({}, None))
        assert not link.online
        wait(lambda: states(link)[0] == "error")


def test_change_of_the_plc_program(runtime, plc_device, link):
    link.load(scene(plc("MAIN.fPos")))
    wait(lambda: states(link)[3] == "ok")
    plc_device["MAIN.fPos"] = 1.0
    assert link.read()[0] == {1: 1.0}
    plc_device.change_program()
    assert link.read() == ({}, None)
    wait(lambda: link.read()[0] == {1: 1.0})


def test_nc_works_without_a_plc_program(nc_device, link):
    r = Runtime({501: nc_device}, IP)
    try:
        link.load(scene(nc("Förderer")))
        wait(lambda: states(link)[3] == "info")
        assert link.read() == ({1: 600.25}, None)
    finally:
        r.close()


def test_plc_without_gvl_sim(nc_device, link):
    device = Plc(0, {"MAIN.fPos": "LREAL"})
    r = Runtime({501: nc_device, 851: device}, IP)
    try:
        device["MAIN.fPos"] = 3.0
        link.load(scene(plc("MAIN.fPos")))
        wait(lambda: states(link)[3] == "info")
        assert link.read() == ({1: 3.0}, None)
        link.write(b"", {1: record()}, {})
    finally:
        r.close()


@pytest.mark.parametrize("name", ["GVL_SIM.STCTRL", "GVL_SIM.AOBJ[1]"])
def test_plc_with_an_old_gvl_sim(nc_device, link, name):
    """Axes and single variables go on, only the commands and states do not fit."""

    class Old(Plc):
        def _find(self, n):
            v = super()._find(n)
            return Variable(v.type_name, v.ads_type, v.offset, v.size - 8) if n.upper() == name else v

    device = Old(50, {"MAIN.fPos": "LREAL", "GVL_IO.bLight": "BOOL"})
    r = Runtime({501: nc_device, 851: device}, IP)
    try:
        device["MAIN.fPos"] = 3.0
        link.load(scene(nc("Förderer"), plc("MAIN.fPos"), sensors=[("GVL_IO.bLight", False)]))
        wait(lambda: states(link)[3] == "error")
        assert "anders aufgebaut" in link.steps[3].text and "plc/Sim" in link.steps[3].hint
        assert states(link)[2] == "ok"
        for _ in range(3):
            assert link.read() == ({1: 600.25, 2: 3.0}, None)
            link.write(bytes(8), {1: record(bExists=True)}, {(40, "detect"): True})
        assert device["GVL_IO.bLight"] and not device.obj["bExists"].any()
    finally:
        r.close()


def test_lasting_error_does_not_reconnect_all_the_time(runtime, nc_device, link, monkeypatch):
    monkeypatch.setattr(ads, "RETRY", 0.3)
    made = []
    real = ads.Connection
    monkeypatch.setattr(ads, "Connection", lambda *a: made.append(time.monotonic()) or real(*a))
    link.load(scene(nc("Förderer")))
    wait(lambda: link.online)
    before = time.time()
    monkeypatch.setattr(ads.NcPart, "read", lambda self: self.target.sum_read([(0x4999, 1, 8)]))
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        assert link.read() == ({}, None)
        time.sleep(0.005)
    assert 2 <= len(made) <= 7
    when, reason = link.lost
    assert before <= when <= time.time() and "invalid index offset" in reason
    link.reconnect()
    monkeypatch.undo()
    assert link.lost is None


def test_plc_without_nc(plc_device, link):
    r = Runtime({851: plc_device}, IP)
    try:
        link.load(scene(nc("Förderer")))
        wait(lambda: states(link)[3] == "ok")
        assert states(link)[2] == "error"
        assert "NC-Konfiguration" in link.steps[2].text
        assert link.read()[1] is not None
    finally:
        r.close()


def test_wrong_net_id(runtime, link):
    link.load(scene(cfg=AdsConfig(enabled=True, ip=IP, net_id="1.2.3.4.1.1")))
    wait(lambda: states(link)[1] == "error")
    assert "1.2.3.4.1.1" in link.steps[1].text
    link.load(scene(cfg=AdsConfig(enabled=True, ip=IP, net_id="1.2.3")))
    wait(lambda: "keine gültige AmsNetId" in link.steps[1].text)


def test_number_beyond_the_array(runtime, link):
    link.load(scene(nc("Förderer"), first=51))
    wait(lambda: states(link)[3] == "error")
    assert "MAX_OBJ (50)" in link.errors()[51]
    link.write(bytes(8), {51: record()}, {})
    assert link.online


def test_symbols(runtime, link):
    link.load(scene())
    wait(lambda: states(link)[3] == "ok")
    found = link.symbols()
    assert [s.name for s in found] == ["GVL_IO.bLight", "MAIN.bClose", "MAIN.fPos", "MAIN.nStep"]
    assert isinstance(found[0], Symbol) and found[0].type_name == "BOOL"


def test_switched_off(runtime, link):
    link.load(scene(nc("Förderer")))
    wait(lambda: link.online)
    link.load(scene(nc("Förderer"), cfg=AdsConfig(enabled=False)))
    wait(lambda: not link.online and states(link) == ["wait"] * 4)


def test_layout_has_no_gaps():
    for whole, state, cmd in (
        (plcif.OBJ, plcif.OBJ_STATE, plcif.OBJ_CMD),
        (plcif.CTRL, plcif.CTRL_STATE, plcif.CTRL_CMD),
    ):
        assert whole.itemsize == state.itemsize + cmd.itemsize
        assert whole.itemsize % 8 == 0
        for name in whole.names:  # natural alignment, so the pack mode does not matter
            kind, offset = whole.fields[name][:2]
            size = 1 if kind.kind == "S" else kind.base.itemsize
            assert offset % size == 0, name


def test_identifiers():
    names = {
        1: "Gehäuse",
        2: "gehäuse",
        3: "2. Tisch",
        4: "Force",
        5: "Do",
        6: "  ",
        7: "A-1/Größe µ",
        8: "MAX",
    }
    assert plcif.identifiers(names) == {
        1: "Gehaeuse",
        2: "gehaeuse_2",
        3: "Obj_2_Tisch",
        4: "Force",
        5: "Obj_Do",
        6: "Objekt",
        7: "A_1_Groesse",
        8: "Obj_MAX",
    }
