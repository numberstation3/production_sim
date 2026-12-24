import numpy as np
import pytest
from helpers import Runner, box, lin, obj, rot

from prodsim import solids as so
from prodsim.cad import Asset, Mesh, Node
from prodsim.contact import Shapes
from prodsim.model import Geometry, Magazine, Sensor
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


U_SHAPE = so.cut(so.box(60, 40, 40), so.box(20, 50, 40, (0, 0, 20)))


@pytest.mark.parametrize("turn", [(0, 0, 0), (30, 50, -70)])
@pytest.mark.parametrize(
    ("body", "at", "found"),
    [
        (so.box(40, 40, 40), (0, 0, 20), 1),  # below the edge between the two halves of the upper face
        (so.cut(so.box(40, 40, 40), so.box(30, 30, 30, (0, 0, 5))), (0, 0, 20), 0),  # a hollow box
        (U_SHAPE, (0, 0, 30), 0),  # between the legs
        (U_SHAPE, (20, 5, 30), 1),
        (U_SHAPE, (0, 0, 10), 1),
    ],
)
def test_sensor_in_the_middle_of_a_part(body, at, found, turn):
    """The zone touches no face, all that counts is whether there is material around it."""
    shapes = Shapes({"body": so.asset("body", [("body", [(body, "#808080")])])})
    part = obj(1, at=(7, 8, 9), turn=turn, geometry=Geometry(type="mesh", asset="body", node=1))
    zone = Sensor(type="zone", size=(4, 4, 4))
    middle = (part.pose.mat() @ [*at, 1])[:3]
    r = Runner(part, obj(2, at=middle, turn=turn, sensor=zone), shapes=shapes)
    assert r.step()[2].found == found


def sink_line(sink=None, *more, attached_carrier=False):
    """A carriage with a carrier and on it a housing with a board from two trays. The sink is at x = 100."""
    r = Runner(
        obj(1, "Schlitten", axis=lin(), geometry=box()),
        obj(2, "Träger", parent=0 if attached_carrier else 1, at=(0, 0, 10), geometry=box()),
        obj(3, "Tray Gehäuse", at=(0, 0, 20), magazine=Magazine(pool=1)),
        obj(4, "Gehäuse 1", parent=3, ptype="Gehäuse", stock_of=3, geometry=box()),
        obj(5, "Tray Platine", at=(0, 0, 30), magazine=Magazine(pool=1)),
        obj(6, "Platine 1", parent=5, ptype="Platine", stock_of=5, geometry=box()),
        obj(
            7,
            "Senke",
            at=(100, 0, 0),
            sensor=Sensor(type="zone", size=(8, 8, 200), removes=True, **sink or {}),
        ),
        *more,
    )
    if attached_carrier:
        r.attach(2, 1)
    r.attach(4, 2)
    r.attach(6, 4)
    r.step()
    r.axes = {1: 100.0}
    return r.step()


@pytest.mark.parametrize("attached_carrier", [False, True])
@pytest.mark.parametrize("sink", [{}, {"types": ["Platine"]}])
def test_sink_takes_the_whole_product_and_nothing_else(sink, attached_carrier):
    r = sink_line(sink, attached_carrier=attached_carrier)
    found = r[7].found
    assert r[7].detect and found in (4, 6)
    assert r[4].exists and r[6].exists  # the PLC sees them together with the signal
    r.step()
    assert [r[i].exists for i in (1, 2, 4, 6)] == [True, True, False, False]
    assert (r[7].detect, r[7].found) == (True, found)  # long enough for every task of the PLC
    r.step(0.1)
    assert (r[7].detect, r[7].found) == (False, 0)
    assert r.events("detect", "clear", "remove") == [
        ("detect", 7, found),
        ("remove", 4, 0),
        ("clear", 7, found),
    ]


def test_sink_takes_chosen_objects_of_the_layout():
    r = sink_line({"types": ["Träger"]}, obj(8, "Träger", at=(100, 0, 60), geometry=box()))
    r.step()
    assert not r[8].exists
    # the first carrier is not attached, but it is of the chosen type and takes its load along
    assert [r[i].exists for i in (1, 2, 4, 6)] == [True, False, False, False]


def test_sink_takes_everything_that_lies_in_it_at_once():
    r = sink_line()
    r.step(0.2)
    assert not r[4].exists
    more = Magazine(nx=2, dx=5, pool=2)
    parts = [obj(20 + k, parent=9, ptype="Teil", stock_of=9, geometry=box(4, 4, 4)) for k in range(2)]
    r = sink_line(None, obj(9, "Kiste", at=(97, 0, 60), magazine=more), *parts)
    r.step()
    assert [r[i].exists for i in (4, 6, 20, 21)] == [False] * 4
