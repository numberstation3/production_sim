import numpy as np
import pytest
from helpers import Runner, box, lin, obj, rot

from prodsim.cad import Asset, Mesh, Node
from prodsim.contact import Shapes
from prodsim.model import Geometry, Sensor
from prodsim.sim import Command


def cube_asset(s=10.0):
    """Cube with 8 corners, stands on its origin."""
    v = np.array([[x, y, z] for z in (0, s) for y in (-s / 2, s / 2) for x in (-s / 2, s / 2)])
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    t = np.array([tri for a, b, c, d in quads for tri in ((a, b, c), (a, c, d))])
    none = np.zeros((0, 3))
    return Asset("cube", [Node("cube", -1, np.eye(4), 0)], [Mesh(v, none, none, t)])


MESH = Geometry(type="mesh", asset="cube")
CYLINDER = Geometry(type="cylinder", size=(10, 10, 10))


@pytest.mark.parametrize("geometry", [box(), CYLINDER, MESH])
def test_touching_is_no_collision(geometry):
    shapes = Shapes({"cube": cube_asset()})
    r = Runner(
        obj(1, geometry=box(100, 100, 20)),
        obj(2, at=(0, 0, 50), axis=lin((0, 0, 1)), geometry=geometry),
        shapes=shapes,
    )
    r.axes = {2: -30.0}  # lies on the table
    r.step(0.1)
    assert r.sim.collisions == set()
    r.axes = {2: -31.0}
    r.step(0.1)
    assert r.sim.collisions == {(1, 2)}
    assert r[1].collision and r[2].collision
    r.axes = {2: 0.0}
    r.step(0.1)
    assert r.sim.collisions == set()
    assert r.events() == [("collision", 1, 2)]


def test_no_collision_inside_a_rigid_group():
    r = Runner(
        obj(1, axis=lin(), geometry=box()),
        obj(2, parent=1, at=(5, 0, 0), geometry=box()),  # overlaps, but never moves against 1
        obj(3, parent=2, at=(5, 0, 0), geometry=box()),
    )
    r.axes = {1: 1.0}
    r.step(0.1)
    assert r.sim.collisions == set()


def test_no_collision_with_the_neighbour_in_the_kinematics():
    r = Runner(obj(1, geometry=box()), obj(2, parent=1, axis=rot(), geometry=box()))
    r.axes = {2: 45.0}
    r.step(0.1)
    assert r.sim.collisions == set()


def test_collision_ends_when_the_part_is_attached():
    r = Runner(obj(1, axis=lin(), geometry=box()), obj(2, at=(20, 0, 0), geometry=box()))
    r.axes = {1: 12.0}
    r.step(0.1)
    assert r.sim.collisions == {(1, 2)}
    r.attach(2, 1)
    r.step(0.1)
    r.step(0.1)
    assert r.sim.collisions == set()


def test_ignored_pair_and_objects_without_collision():
    objects = [
        obj(1, "Greifer", axis=lin(), geometry=box()),
        obj(2, "Teil", geometry=box()),
        obj(3, geometry=box(), collide=False),
    ]
    r = Runner(*objects, collision_ignore=[("Teil", "Greifer")])
    r.axes = {1: 1.0}
    r.step(0.1)
    assert r.sim.collisions == set()


def test_collision_check_can_be_switched_off():
    r = Runner(obj(1, axis=lin(), geometry=box()), obj(2, geometry=box()), collision=False)
    r.axes = {1: 1.0}
    r.step(0.1)
    assert r.sim.collisions == set()


def test_light_barrier():
    beam = Sensor(type="beam", length=100)
    r = Runner(
        obj(1, at=(0, 0, 5), sensor=beam),
        obj(2, "Teil", at=(60, 50, 0), axis=lin((0, 1, 0)), geometry=box()),
        obj(3, "Teil", at=(30, 0, 0), geometry=box()),
    )
    r.step()
    assert (r[1].detect, r[1].found) == (True, 3)
    r.commands[3] = Command(remove=True)
    r.step()
    assert (r[1].detect, r[1].found) == (False, 0)
    r.axes = {2: -50.0}
    r.step()
    assert (r[1].detect, r[1].found) == (True, 2)
    r.axes = {2: -44.0}  # edge of the part 1 mm beside the beam
    r.step()
    assert not r[1].detect
    assert r.events("detect", "clear") == [
        ("detect", 1, 3),
        ("clear", 1, 3),
        ("detect", 1, 2),
        ("clear", 1, 2),
    ]


def test_beam_reports_the_nearest_object():
    beam = Sensor(type="beam", length=200)
    parts = [obj(2, at=(150, 0, 0), geometry=box()), obj(3, at=(50, 0, 0), geometry=box())]
    r = Runner(obj(1, at=(0, 0, 5), sensor=beam), *parts)
    assert r.step()[1].found == 3
    turned = Runner(obj(1, at=(200, 0, 5), turn=(180, 0, 0), sensor=beam), *parts)
    assert turned.step()[1].found == 2


def test_sensor_ignores_its_carrier_and_other_types():
    zone = Sensor(type="zone", size=(20, 20, 20), types=["Teil"])
    r = Runner(
        obj(1, axis=lin(), geometry=box()),
        obj(2, parent=1, sensor=zone),
        obj(3, "Tisch", geometry=box()),
        obj(4, "Teil", at=(100, 0, 0), geometry=box()),
    )
    assert not r.step()[2].detect
    r.axes = {1: 90.0}
    assert r.step()[2].found == 4


def test_sink_removes_the_whole_product():
    r = Runner(
        obj(1, "Schlitten", axis=lin(), geometry=box()),
        obj(2, "Gehäuse", at=(0, 0, 10), geometry=box()),
        obj(3, "Platine", at=(0, 0, 20), geometry=box()),
        obj(
            4,
            "Senke",
            at=(100, 0, 25),
            sensor=Sensor(type="zone", size=(8, 8, 8), types=["Platine"], removes=True),
        ),
    )
    r.attach(2, 1)
    r.attach(3, 2)
    r.step()
    r.axes = {1: 100.0}
    r.step()
    assert [r[i].exists for i in (1, 2, 3)] == [True, False, False]
    r.step()
    assert not r[4].detect
