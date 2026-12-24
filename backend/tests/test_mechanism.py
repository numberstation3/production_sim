"""Closed kinematics in the editor and in the simulation."""

import time

import numpy as np
import pytest
from helpers import box, lin, obj

from prodsim import ads, frames, plcif
from prodsim.contact import Shapes
from prodsim.editor import Editor, below, world
from prodsim.engine import Engine, state_for_plc
from prodsim.fakeplc import Nc, NcAxis, Plc, Runtime
from prodsim.model import AdsConfig, Pose, Scene
from prodsim.project import Workspace
from prodsim.sim import Command, PlcData, Sim
from prodsim.templates import TEMPLATES, machine

CLOSED = [k for k, t in TEMPLATES.items() if t.tc_type and machine(k, {"body": False}).solve]
OPEN = [k for k, t in TEMPLATES.items() if t.tc_type and k not in CLOSED]


@pytest.fixture
def ed(tmp_path):
    return Editor(Workspace(tmp_path).create("Test"))


class Robot:
    """A template in the scene with the names of its parts."""

    def __init__(self, ed, kind, pose=None, **params):
        self.ed, self.kind = ed, kind
        self.top = ed.insert_template(kind, {"body": False, **params}, pose=pose or Pose())

    @property
    def ids(self):
        return self.ed.scene.get(self.top).template.ids

    def __getitem__(self, name):
        made = machine(self.kind, self.ed.scene.get(self.top).template.params)
        return self.ids[[o.name for o in made.objects].index(name)]

    def axes(self):
        return [i for i in self.ids if self.ed.scene.get(i).axis]

    def expected(self, values):
        """Pose of the flange in the world, calculated by the template alone."""
        made = machine(self.kind, self.ed.scene.get(self.top).template.params)
        return world(self.ed.scene, self.top) @ made.worlds(values)[made.objects[-1].name]


@pytest.mark.parametrize("kind", CLOSED)
def test_layout_has_the_calculated_poses(ed, kind):
    r = Robot(ed, kind, Pose(x=500, y=-200, u=30))
    values = [ed.scene.get(i).axis.value for i in r.axes()]
    assert np.allclose(world(ed.scene, r.ids[-1]), r.expected(values), atol=1e-4)


def test_moving_an_axis_moves_the_platform(ed):
    r = Robot(ed, "delta")
    before = ed.scene
    ed.patch_all({r["M1"]: {"axis": {"value": 30}}, r["M2"]: {"axis": {"value": 10}}})
    assert np.allclose(world(ed.scene, r["Flansch"]), r.expected([30, 10, 0]), atol=1e-4)
    rod = world(ed.scene, r["Stab 1a"])  # from the elbow to the platform
    assert not np.allclose(rod, world(before, r["Stab 1a"]))
    ed.undo()
    assert ed.scene == before


def test_impossible_positions_are_refused(ed):
    r = Robot(ed, "stewart")
    before = ed.scene
    with pytest.raises(ValueError, match="Stewart-Plattform: Diese Achsstellung"):
        ed.patch(r["M1"], {"axis": {"value": 5}})
    assert ed.scene is before


def test_only_the_motors_can_be_moved(ed):
    r = Robot(ed, "delta")
    other = ed.insert_template("box", {})
    before = ed.scene
    for changes in ({"pose": {"x": 5}}, {"parent": other}, {"parent": 0}):
        with pytest.raises(ValueError, match="gehört zu „Delta-Roboter“"):
            ed.patch(r["Stab 1a"], changes)
    with pytest.raises(ValueError):
        ed.patch(r["M1"], {"axis": None})
    with pytest.raises(ValueError):
        ed.move_origin(r["Flansch"], Pose(z=10))
    assert ed.scene is before
    # everything else is free, also the place of the whole kinematic
    link = {"link": {"name": "Achse 1"}, "scale": -1, "max": 80}
    ed.patch(r["M1"], {"name": "Motor 1", "axis": link})
    ed.patch(r["Stab 1a"], {"geometry": box().model_dump(), "collide": False})
    ed.patch(r.top, {"pose": {"x": 100}, "parent": other})
    motor = ed.scene.get(r["M1"])
    assert (motor.name, motor.axis.link.name, motor.axis.scale) == ("Motor 1", "Achse 1", -1)
    ed.patch(r["M1"], {"axis": {"type": "lin", "dir": [1, 0, 0]}})  # belongs to the template
    assert ed.scene.get(r["M1"]).axis.type == "rot"


def test_delete_parts_of_a_kinematic(ed):
    r = Robot(ed, "delta")
    before = ed.scene
    for name in ("M1", "MCS"):
        with pytest.raises(ValueError, match="nur im Ganzen löschen"):
            ed.delete([r[name]])
    assert ed.scene is before
    rod = r["Stab 1b"]
    ed.delete([rod])
    ed.patch(r["M1"], {"axis": {"value": 20}})  # goes on without the second rod
    assert np.allclose(world(ed.scene, r["Flansch"]), r.expected([20, 0, 0]), atol=1e-4)
    Sim(ed.scene)
    ed.delete([r.top])
    assert ed.scene.objects == []


def test_other_dimensions(ed):
    r = Robot(ed, "tripod")
    ed.patch(r["M1"], {"axis": {"value": 650, "link": {"name": "Achse 1"}}})
    params = {"body": False, "arm": 480}
    ed.change_template(r.top, params)
    assert np.allclose(world(ed.scene, r["Flansch"]), r.expected([650, 610, 610]), atol=1e-4)
    # the present position is not possible any more: all axes go to the first one
    ed.patch(r["M1"], {"axis": {"value": 800}})
    ed.change_template(r.top, {"body": False, "arm": 210})
    assert [ed.scene.get(i).axis.value for i in r.axes()] == [610, 610, 610]
    assert ed.scene.get(r["M1"]).axis.link.name == "Achse 1"


def test_copy_of_a_kinematic(ed):
    r = Robot(ed, "delta")
    copy = ed.duplicate(r.top)
    ids = ed.scene.get(copy).template.ids
    assert len(set(ids) & set(r.ids)) == 0
    before = world(ed.scene, r["Flansch"])
    ed.patch(ids[2], {"axis": {"value": 40}})
    assert np.allclose(world(ed.scene, r["Flansch"]), before)
    assert not np.allclose(world(ed.scene, ids[-1]), before)


# ---------------------------------------------------------------------- simulation


def live(ed, shapes=None):
    sim = Sim(ed.scene, shapes)
    sim.set_live(True)
    return sim


def test_parts_follow_the_axes_of_twincat(ed):
    r = Robot(ed, "delta", Pose(x=100, u=45))
    part = ed.insert_template("box", {"x": 20, "y": 20, "z": 20})
    sim = live(ed)
    commands = {part: Command(attach=True, attached_to=r["Flansch"])}
    sim.step(0.01, {}, PlcData(commands))
    offset = frames.inv(sim.states[r["Flansch"]].world) @ sim.states[part].world
    values = [35, -10, 20]
    sim.step(0.01, dict(zip(r.axes(), values, strict=True)), PlcData(commands))
    flange = sim.states[r["Flansch"]].world
    assert np.allclose(flange, r.expected(values), atol=1e-4)
    assert np.allclose(sim.states[part].world, flange @ offset)
    assert sim.states[r["Stab 3b"]].changed


def test_axes_that_do_not_fit_are_reported(ed):
    r = Robot(ed, "stewart")
    sim = live(ed)
    before = sim.states[r["Flansch"]].world.copy()
    sim.step(0.01, dict.fromkeys(r.axes(), 0.0))  # the NC has not been started yet
    sim.step(0.01, dict.fromkeys(r.axes(), 1.0))
    # besides, each cylinder is shorter than it can be
    events = [(e.kind, e.obj) for e in sim.drain_events()]
    assert sorted(events) == [*(("below", i) for i in r.axes()), ("unreachable", r.top)]
    for i in (r.top, r["Flansch"]):
        assert state_for_plc(sim, sim.states[i])["nError"][0] == plcif.ERR_KIN
    assert np.allclose(sim.states[r["Flansch"]].world, before)
    sim.step(0.01, dict.fromkeys(r.axes(), 440.0))
    assert np.allclose(sim.states[r["Flansch"]].world, r.expected([440] * 6), atol=1e-4)
    assert sim.states[r.top].code == plcif.ERR_NONE
    sim.set_live(False)
    assert not any(s.stuck for s in sim.states.values())


def test_reset_brings_the_layout_back(ed):
    r = Robot(ed, "delta")
    sim = live(ed)
    before = sim.states[r["Flansch"]].world.copy()
    sim.step(0.01, {r["M1"]: 40.0})
    assert not np.allclose(sim.states[r["Flansch"]].world, before)
    sim.reset()
    assert np.allclose(sim.states[r["Flansch"]].world, before)


def test_part_taken_off_by_the_plc_stays_there(ed):
    """The PLC may attach every object, also the platform of a kinematic."""
    r = Robot(ed, "delta")
    sim = live(ed)
    commands = {r["Flansch"]: Command(attach=True, attached_to=0)}
    sim.step(0.01, {}, PlcData(commands))
    before = sim.states[r["Flansch"]].world.copy()
    sim.step(0.01, {r["M1"]: 40.0}, PlcData(commands))
    assert np.allclose(sim.states[r["Flansch"]].world, before)


def test_gear_coupling_of_a_scara(ed):
    r = Robot(ed, "scara", coupling=0.1)
    sim = live(ed)
    sim.step(0.01, {r["M4"]: 90.0})
    assert sim.states[r["Flansch"]].world[2, 3] == pytest.approx(300 + 9)


def test_poses_for_the_browser_change_nothing(ed):
    r = Robot(ed, "delta")
    sim = Sim(ed.scene)
    before = sim.states[r["Flansch"]].world.copy()
    poses = sim.driven_poses({r["M1"]: 30.0})
    mcs = sim.states[r["MCS"]].world
    assert np.allclose(mcs @ poses[r["Flansch"]].mat(), r.expected([30, 0, 0]), atol=1e-4)
    assert np.allclose(sim.states[r["Flansch"]].world, before)
    assert sim.driven_poses({r["Flansch"]: 1.0}) == {}


def test_delta_follows_the_nc_over_ads(ed, monkeypatch):
    """The whole way: three NC axes -> ADS -> simulator -> pose of the flange in the PLC."""
    monkeypatch.setattr(ads, "RETRY", 0.1)
    ip, start = "127.0.0.3", (10.0, 20.0, -15.0)
    nc = [NcAxis(k, f"Delta M{k}", "°", q, q) for k, q in enumerate(start, 1)]
    plc = Plc(50)
    runtime = Runtime({501: Nc(nc), 851: plc}, ip)
    engine = Engine(lambda data: None, lambda events: None)

    def wait(condition):
        end = time.monotonic() + 8
        while not condition():
            assert time.monotonic() < end, [s.text for s in engine.link.steps]
            time.sleep(0.005)

    try:
        r = Robot(ed, "delta")
        names = {i: {"source": "nc", "name": a.name} for i, a in zip(r.axes(), nc, strict=True)}
        ed.patch_all({i: {"axis": {"link": link}} for i, link in names.items()})
        ed.patch_scene({"ads": AdsConfig(enabled=True, ip=ip).model_dump()})
        engine.load(ed.scene, ed.project.assets)
        engine.set_live(True)
        flange, robot = plc.obj[r["Flansch"] - 1], plc.obj[r.top - 1]

        def is_at(values):
            pose = Pose.of(r.expected(values)).model_dump().values()
            return np.allclose(flange["stPose"].tolist(), list(pose), atol=1e-3)

        wait(lambda: flange["bExists"] and is_at(start))
        for axis in nc:
            axis.actual = 30.0
        wait(lambda: is_at([30] * 3))
        assert robot["nError"] == plcif.ERR_NONE
        for axis, q in zip(nc, (170.0, 0.0, 0.0), strict=True):  # the rods are too short for this
            axis.actual = q
        wait(lambda: robot["nError"] == plcif.ERR_KIN)
    finally:
        engine.close()
        runtime.close()


# ---------------------------------------------------------------------- collisions


def run_through(ed, r, sim, count=25):
    """Move all axes through their ranges, returns the names of colliding pairs."""
    axes = {i: ed.scene.get(i).axis for i in r.axes()}
    rng = np.random.default_rng(5)
    found = set()
    for _ in range(count):
        sim.step(
            0.1,
            {
                i: rng.uniform(max(a.min, -90), min(a.max, 90))
                if a.type == "rot"
                else rng.uniform(a.min, a.max)
                for i, a in axes.items()
            },
        )
        found |= {tuple(ed.scene.get(i).name for i in pair) for pair in sim.collisions}
    return found


def test_rods_do_not_collide_with_their_own_kinematic(ed):
    r = Robot(ed, "delta", body=True)
    sim = live(ed, Shapes(ed.project.assets))
    assert run_through(ed, r, sim) == set()


def test_platform_collides_with_other_objects(ed):
    r = Robot(ed, "delta", body=True)
    z = world(ed.scene, r["Flansch"])[2, 3]
    obstacle = ed.insert_template("box", {"x": 60, "y": 60, "z": 40}, pose=Pose(z=z - 60))
    sim = live(ed, Shapes(ed.project.assets))
    sim.step(0.1, {})
    assert sim.collisions == set()
    sim.step(0.1, dict.fromkeys(r.axes(), 12.0))  # goes down
    assert (r["Flansch"], obstacle) in sim.collisions


@pytest.mark.parametrize("kind", OPEN)
def test_open_kinematics_have_room_between_their_parts(ed, kind):
    r = Robot(ed, kind, body=True)
    found = run_through(ed, r, live(ed, Shapes(ed.project.assets)))
    if kind == "robot":  # can really hit its own base
        found = {p for p in found if "Roboter" not in p and "A1" not in p}
    assert found == set()


# ---------------------------------------------------------------------- bodies


@pytest.mark.parametrize("kind", [k for k, t in TEMPLATES.items() if t.tc_type])
def test_bodies(kind):
    """Every part that should be visible has one, and small and large machines can be built, too."""
    t = TEMPLATES[kind]
    made = t.make({})[0]
    shown = [o for o in made.objects if o.geometry and o.geometry.type == "mesh"]
    asset = made.asset()
    assert len(asset.nodes) == len(shown) + 1
    triangles = 0
    for o in shown:
        v, faces = asset.triangles(o.geometry.node)
        assert len(faces) and np.isfinite(v).all(), o.name
        triangles += len(faces)
    assert triangles < 60_000
    without = t.make({"body": False})[0]
    assert without.asset is None
    assert [o.name for o in without.objects] == [o.name for o in made.objects]
    assert all(o.geometry is None or o.geometry.type == "rope" for o in without.objects)


def test_scene_without_the_motors_can_be_opened():
    """A project file that was changed by hand must not stop the simulator."""
    made = machine("delta", {"body": False})
    top = made.objects[0].model_copy(deep=True)
    from prodsim.model import TemplateUse

    top.template = TemplateUse(kind="delta", params={"body": False}, ids=[o.id for o in made.objects])
    sim = Sim(Scene(objects=[top, obj(50, axis=lin())]))
    sim.set_live(True)
    sim.step(0.01, {50: 10.0})
    assert sim.states[50].world[0, 3] == 10


def test_all_parts_hang_below_the_first_object(ed):
    for kind in ("delta", "robot", "cable_double"):
        r = Robot(ed, kind)
        assert sorted(below(ed.scene, r.top)) == sorted(r.ids)
