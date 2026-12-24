"""The demo project: kinematics, sequence and layout fit together."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from helpers import Cell

from prodsim import ads, demo, frames
from prodsim.demo import cell
from prodsim.demo.program import Arm, Program
from prodsim.editor import Editor, world
from prodsim.project import Workspace
from prodsim.server import create_app
from prodsim.templates.serial import RobotParams


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    return cell.create(Workspace(tmp_path_factory.mktemp("demo")))


def test_kinematics_match_the_template(tmp_path):
    params = {"l1": 300, "l2": 250, "l3": 90, "d1": 60, "d2": 20, "d3": 40, "height": 280}
    editor = Editor(Workspace(tmp_path).create("Test"))
    robot = editor.insert_template("robot", {**params, "body": False})
    _, mcs, *joints = editor.scene.get(robot).template.ids
    arm = Arm(RobotParams(**params).model_dump())
    rng = np.random.default_rng(1)
    for q in rng.uniform(-170, 170, (20, 6)):
        for joint, value in zip(joints, q, strict=True):
            editor.scene.get(joint).axis.value = value
        flange = frames.inv(world(editor.scene, mcs)) @ world(editor.scene, joints[-1])
        assert np.allclose(arm.forward(q), flange)


def test_inverse_kinematics():
    arm = Arm(RobotParams(d2=15).model_dump())
    rng = np.random.default_rng(2)
    low, high = np.array([-170, -30, 45, -80, 10, -170]), np.array([170, 60, 130, 80, 110, 170])
    for q in rng.uniform(low, high, (200, 6)):
        assert np.allclose(arm.inverse(arm.forward(q), q), q)
        # without knowing the angles at least the pose is right
        other = arm.inverse(arm.forward(q), np.zeros(6))
        assert np.allclose(arm.forward(other), arm.forward(q))


def test_one_product(project):
    run = Cell(project, project.load(), Program(project.load))
    run.run(20, lambda c: ("remove", "Gehäuse 1", "") in c.events)
    assert run.program.note == ""
    attached = [e[1:] for e in run.events if e[0] == "attach" and e[2] != "Greifer"]
    assert attached[:4] == [
        ("Gehäuse 1", "Werkstückträger"),
        ("Platinenhalter 1", "Gehäuse 1"),
        ("Platine 1", "Platinenhalter 1"),
        ("Deckel 1", "Gehäuse 1"),
    ]
    assert [e for e in run.events if e[0] == "collision"] == []
    assert ("detect", "Lichtschranke", "Deckel 1") in run.events


def test_program_follows_a_moved_tray(project):
    scene = project.load()
    tray = next(o for o in scene.objects if o.name == "Tray Gehäuse")
    tray.pose.x += 35
    tray.pose.u = 12
    run = Cell(project, scene, Program(lambda: scene))
    run.run(6, lambda c: ("attach", "Gehäuse 1", "Werkstückträger") in c.events)
    housing = next(s for s in run.sim.states.values() if s.obj.name == "Gehäuse 1")
    carrier = run.sim.states[housing.parent]
    assert np.allclose(frames.inv(carrier.world) @ housing.world, np.eye(4), atol=1e-3)


def test_unreachable_tray(project):
    scene = project.load()
    next(o for o in scene.objects if o.name == "Tray Gehäuse").pose.x -= 600
    run = Cell(project, scene, Program(lambda: scene))
    run.run(3, lambda c: c.program.note != "")
    assert "nicht erreichbar" in run.program.note


def test_demo_in_the_server(tmp_path, monkeypatch):
    monkeypatch.setattr(ads, "RETRY", 0.1)
    monkeypatch.setattr(demo, "IP", "127.0.0.5")
    with TestClient(create_app(Workspace(tmp_path)), base_url="http://localhost") as client:
        assert client.post("/api/demo").status_code == 200
        sim = client.app.state.sim

        def wait(condition):
            end = time.monotonic() + 8
            while not condition():
                assert time.monotonic() < end, sim.status_message()
                time.sleep(0.02)

        parts = [o.id for o in sim.editor.scene.objects if o.stock_of]
        wait(lambda: any(sim.engine.sim.states[i].attached for i in parts))
        # a reset in the browser starts the sequence again
        program = sim.stand_in.program
        client.post("/api/reset")
        wait(lambda: not program.plc.ctrl.bLive[0])
        wait(lambda: any(sim.engine.sim.states[i].attached for i in parts))
        assert sim.status_message()["note"] == ""
        # another address means real TwinCAT
        client.post("/api/live", json={"on": False})
        client.patch("/api/scene", json={"ads": {"ip": "127.0.0.6"}})
        assert sim.stand_in is None
        assert client.post("/api/demo").status_code == 200  # the project exists already
        assert client.get("/api/projects").json()["projects"] == [cell.NAME]
