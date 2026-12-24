"""The link against a stand-in for TwinCAT, over real ADS and TCP."""

import time

import numpy as np
import pytest

from prodsim import ads, plcif
from prodsim.ads import Link, Symbol
from prodsim.fakeplc import Nc, NcAxis, Plc, Runtime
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


def nc(name="", axis_id=0, actual=True):
    return AxisLink(source="nc", name=name, axis_id=axis_id, actual=actual)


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


def test_axes_by_name_and_by_id(runtime, link):
    link.load(scene(nc("förderer"), nc("alter Name", axis_id=1), nc("Roboter A1", actual=False)))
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
    link.load(scene(nc("X9"), plc("MAIN.nix"), nc("Förderer"), sensors=[("MAIN.fPos", False)]))
    wait(lambda: states(link)[3] == "error")
    errors = link.errors()
    assert "X9" in errors[1]
    assert "MAIN.nix" in errors[2]
    assert "kein BOOL" in errors[40]
    assert link.read()[0] == {3: 600.25}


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
    link.write(ctrl, {3: record(bExists=True, stPose=pose, sName=b"Teil")}, {40: False})
    o = plc_device.obj[2]
    assert (o["bExists"], o["AttachedTo"], o["sName"]) == (True, 9, b"Teil")
    assert o["stPose"].tolist() == list(pose)
    assert plc_device.obj[30]["sName"] == b""
    assert plc_device.ctrl.nLifeCount == 42
    assert plc_device["GVL_IO.bLight"]  # inverted: TRUE while nothing is detected
    link.write(ctrl, {}, {40: True})
    assert not plc_device["GVL_IO.bLight"]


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
    wait(lambda: not link.online)
    assert states(link) == ["wait"] * 4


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
