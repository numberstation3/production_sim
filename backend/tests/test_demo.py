"""The demo projects: kinematics, sequence and layout fit together."""

import re
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from helpers import PROBLEMS, Cell

from prodsim import ads, demo, frames
from prodsim.camera import lens
from prodsim.demo import cell, transfer
from prodsim.demo.program import Arm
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
    run = Cell(project, project.load(), cell.Assembly(project.load))
    run.run(20, lambda c: ("remove", "Gehäuse 1", "") in c.events)
    assert run.program.note == ""
    attached = [e[1:] for e in run.events if e[0] == "attach" and e[2] != "Greifer"]
    assert attached[:4] == [
        ("Gehäuse 1", "Werkstückträger"),
        ("Platinenhalter 1", "Gehäuse 1"),
        ("Platine 1", "Platinenhalter 1"),
        ("Deckel 1", "Gehäuse 1"),
    ]
    assert [e for e in run.events if e[0] in PROBLEMS] == []
    assert ("detect", "Lichtschranke", "Deckel 1") in run.events


def test_program_follows_a_moved_tray(project):
    scene = project.load()
    tray = next(o for o in scene.objects if o.name == "Tray Gehäuse")
    tray.pose.x += 35
    tray.pose.u = 12
    run = Cell(project, scene, cell.Assembly(lambda: scene))
    run.run(6, lambda c: ("attach", "Gehäuse 1", "Werkstückträger") in c.events)
    housing = next(s for s in run.sim.states.values() if s.obj.name == "Gehäuse 1")
    carrier = run.sim.states[housing.parent]
    assert np.allclose(frames.inv(carrier.world) @ housing.world, np.eye(4), atol=1e-3)


def test_unreachable_tray(project):
    scene = project.load()
    next(o for o in scene.objects if o.name == "Tray Gehäuse").pose.x -= 600
    run = Cell(project, scene, cell.Assembly(lambda: scene))
    run.run(3, lambda c: c.program.note != "")
    assert "nicht erreichbar" in run.program.note


def test_first_demo_projects_still_open(project):
    """There was only one demo and just a flag for it."""
    path = project.folder / "project.json"
    text = path.read_text("utf-8")
    assert '"demo": "montage"' in text
    path.write_text(text.replace('"demo": "montage"', '"demo": true'), "utf-8")
    assert project.load().demo == "montage"


@pytest.fixture(scope="module")
def transfer_project(tmp_path_factory):
    return transfer.create(Workspace(tmp_path_factory.mktemp("transfer")))


def test_from_left_to_right(transfer_project):
    """Two rounds, in between the program puts everything back to the left."""
    scene = transfer_project.load()
    run = Cell(transfer_project, scene, transfer.Transfer(lambda: scene))
    run.run(60, lambda c: c.events.count(("reset", "", "")) == 2)
    assert run.program.note == ""
    assert [e for e in run.events if e[0] in PROBLEMS] == []
    placed = [e[1] for e in run.events if e[0] == "attach" and e[2] == transfer.RIGHT]
    assert placed == [*transfer.PARTS, *transfer.PARTS]


def test_both_cameras_see_the_parts(transfer_project):
    scene = transfer_project.load()
    run = Cell(transfer_project, scene, transfer.Transfer(lambda: scene))
    fixed, moving = (o for o in scene.objects if o.camera)
    parts = [o.id for o in scene.objects if o.mount]

    def visible(camera, part, corners=((0, 0, 0),)):
        seen = frames.inv(run.sim.states[camera.id].world) @ run.sim.states[part].world
        points = np.array(corners, float) @ seen[:3, :3].T + seen[:3, 3]
        u, v = lens.project(camera.camera, points).T
        inside = (u > 0) & (u < camera.camera.width) & (v > 0) & (v < camera.camera.height)
        return bool((points[:, 2] > 0).all() and inside.all())

    box = [(x, y, z) for x in (-36, 36) for y in (-20, 20) for z in (0, 40)]
    assert all(visible(fixed, part, box) for part in parts)
    for part in parts:  # the camera at the gripper looks at the part it takes
        run.run(10, lambda c, part=part: run.sim.states[part].attached)
        assert visible(moving, part)


def test_numbers_in_the_examples(project):
    """examples/ refers to the tray with the boards in the demo cell."""
    folder = Path(__file__).resolve().parents[2] / "examples"
    text = "".join((folder / name).read_text("utf-8") for name in ("pick.py", "check.py"))
    tray, first, end = map(int, re.search(r"TRAY, PARTS = (\d+), range\((\d+), (\d+)\)", text).groups())
    scene = project.load()
    assert scene.get(tray).name == "Tray Platine"
    lying = [o for o in scene.objects if o.stock_of == tray][: scene.get(tray).magazine.places]
    assert [o.id for o in lying] == list(range(first, end))
    thickness = 1.6
    height = float(re.search(r"HEIGHT = ([\d.]+)", text)[1])
    assert np.allclose([world(scene, o.id)[2, 3] + thickness for o in lying], height)


def test_demo_in_the_server(tmp_path, monkeypatch):
    monkeypatch.setattr(ads, "RETRY", 0.1)
    monkeypatch.setattr(demo, "IP", "127.0.0.5")
    with TestClient(create_app(Workspace(tmp_path)), base_url="http://localhost") as client:
        assert client.post("/api/demo/montage").status_code == 200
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
        assert client.post("/api/demo/montage").status_code == 200  # the project exists already
        assert [p["name"] for p in client.get("/api/projects").json()["projects"]] == [cell.NAME]
        # the other demo has a program of its own
        assert client.post("/api/demo/umsetzen").status_code == 200
        parts = [o.id for o in sim.editor.scene.objects if o.mount]
        wait(lambda: any(sim.engine.sim.states[i].attached for i in parts))
        assert client.post("/api/demo/nothing").status_code == 404
