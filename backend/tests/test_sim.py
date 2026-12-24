import numpy as np
import pytest
from helpers import Runner, box, lin, obj, rot

from prodsim import plcif
from prodsim.model import Magazine, Mount, Pose, Sensor
from prodsim.sim import Command


def test_axis_moves_everything_behind_it():
    r = Runner(
        obj(1, at=(100, 0, 0), axis=lin()),
        obj(2, parent=1, at=(0, 50, 0), axis=rot()),
        obj(3, parent=2, at=(10, 0, 0)),
    )
    r.axes = {1: 25.0, 2: 90.0}
    r.step()
    assert r.pos(1) == [125, 0, 0]
    assert r.pos(3) == [125, 60, 0]


def test_direction_of_the_axis_is_in_the_frame_of_the_object():
    r = Runner(obj(1, turn=(90, 0, 0), axis=lin()))
    r.axes = {1: 10.0}
    assert r.step().pos(1) == [0, 10, 0]


def test_axis_with_limited_speed():
    """A cylinder moves with its own speed when the PLC sets its output."""
    r = Runner(obj(1, axis=lin(speed=100)), obj(2, axis=lin()))
    r.axes = {1: 20.0, 2: 20.0}
    r.step(0.15)
    assert (r[1].q, r[1].in_pos) == (15, False)
    assert (r[2].q, r[2].in_pos) == (20, True)
    r.step(0.15)
    assert (r[1].q, r[1].in_pos) == (20, True)
    r.axes = {1: 0.0}
    r.step(0.05)
    assert (r[1].q, r[1].in_pos) == (15, False)


def test_axis_out_of_its_range():
    """It is reported once, and a real axis that stands at its end is never quite still."""
    r = Runner(obj(1, axis=lin(min=0, max=100)), obj(2, axis=rot(min=-90)))
    for q in (0, 100, 100.09, -0.09):
        r.axes = {1: q, 2: -90.09}
        r.step()
        assert (r[1].code, r[2].code) == (plcif.ERR_NONE, plcif.ERR_NONE)
    r.axes = {1: 100.2, 2: 5000}  # the second one has no maximum
    r.step()
    assert (r[1].code, r[2].code) == (plcif.ERR_RANGE, plcif.ERR_NONE)
    for q in (100.12, 100.06, 130):
        r.axes[1] = q
        assert r.step()[1].code == plcif.ERR_RANGE
    assert r.pos(1) == [130, 0, 0]  # shown where TwinCAT has it
    r.axes[1] = 100.04
    assert r.step()[1].code == plcif.ERR_NONE
    r.axes = {1: -3, 2: -91}
    r.step()
    assert r.events("below", "above") == [("above", 1, 0), ("below", 1, 0), ("below", 2, 0)]


def test_range_of_an_axis_moved_by_hand():
    r = Runner(obj(1, axis=lin(min=0, max=100)))
    r.sim.set_manual(1, 120)
    assert (r[1].code, r.events("above")) == (plcif.ERR_RANGE, [("above", 1, 0)])
    r.sim.set_manual(1, 90)
    assert r[1].code == plcif.ERR_NONE
    r.sim.set_live(False)  # the layout is no motion
    r.sim.set_manual(1, 120)
    assert (r[1].code, r.events("above")) == (plcif.ERR_NONE, [])


def test_limit_switches():
    """A cylinder tells both ends like the switches at the real one, a light barrier what it sees."""
    cylinder = lin(min=0, max=80, speed=100, at_min="GVL_IO.bBack", at_max="GVL_IO.bFront")
    light = Sensor(type="zone", size=(5, 5, 5), symbol="GVL_IO.bLight")
    r = Runner(
        obj(1, axis=cylinder, geometry=box()),
        obj(2, at=(80, 0, 5), sensor=light),
        obj(3, axis=lin(min=0, max=5)),  # nobody wants to know it
        obj(4, axis=lin(at_max="GVL_IO.bNever")),  # without a maximum it has no end
    )

    def signals():
        return "".join(str(int(v)) for v in r.sim.signals().values())

    r.axes = {1: 0, 4: 1e6}
    assert list(r.step().sim.signals()) == [(1, "min"), (1, "max"), (2, "detect"), (4, "max")]
    assert signals() == "1000"
    r.axes[1] = 80
    seen = [signals()]
    for _ in range(85):
        r.step(0.01)
        if signals() != seen[-1]:
            seen.append(signals())
            if seen[-1] == "0100":
                raise AssertionError("the switch closes before the light barrier")
    assert seen == ["1000", "0000", "0010", "0110"]
    assert (r[1].q, r[1].in_pos) == (80, True)


def test_attached_object_follows_and_stays_after_release():
    r = Runner(obj(1, axis=lin()), obj(2, at=(5, 0, 0)))
    r.attach(2, 1)
    r.step()
    assert r.pos(2) == [5, 0, 0]
    assert r[2].attached
    r.axes = {1: 100.0}
    assert r.step().pos(2) == [105, 0, 0]
    r.release(2)
    r.step()
    r.axes = {1: 0.0}
    assert r.step().pos(2) == [105, 0, 0]
    assert not r[2].attached
    assert r.events() == [("attach", 2, 1), ("release", 2, 1)]


def test_chain_of_parts():
    """Board -> holder -> housing: the product is one chain and moves as a whole."""
    r = Runner(
        obj(1, axis=lin()), obj(2, "Gehäuse"), obj(3, "Halter", at=(0, 0, 5)), obj(4, "Platine", at=(0, 0, 8))
    )
    r.attach(4, 3)
    r.attach(3, 2)
    r.attach(2, 1)
    r.axes = {1: 50.0}
    r.step()  # the axis moves first, the parts are attached where they are
    r.axes = {1: 150.0}
    r.step()
    assert [r.pos(i) for i in (2, 3, 4)] == [[100, 0, 0], [100, 0, 5], [100, 0, 8]]
    assert [r[i].count for i in (1, 2, 3, 4)] == [3, 2, 1, 0]


@pytest.mark.parametrize("ids", [(2, 3), (3, 2)])
def test_handover_does_not_depend_on_the_order(ids):
    """Part a hangs on b, then in one cycle b goes to the axis and a goes to the table."""
    a, b = ids
    r = Runner(obj(1, axis=lin()), obj(2, at=(0, 1, 0)), obj(3, at=(0, 2, 0)), obj(4, "Tisch"))
    r.attach(a, b)
    r.step()
    r.attach(b, a)  # turns the chain around in one cycle
    r.attach(a, 1)
    r.step()
    assert (r[a].parent, r[b].parent) == (1, a)
    r.axes = {1: 10.0}
    r.step()
    assert r.pos(2) == [10, 1, 0]
    assert r.pos(3) == [10, 2, 0]


def test_handover_from_gripper_to_gripper():
    r = Runner(obj(1, axis=lin()), obj(2, axis=lin((0, 1, 0))), obj(3))
    r.attach(3, 1)
    r.step()
    r.axes = {1: 10.0}
    r.step()
    r.attach(3, 2)
    r.step()
    r.axes = {1: 0.0, 2: 7.0}
    assert r.step().pos(3) == [10, 7, 0]


def test_unknown_target():
    r = Runner(obj(1, axis=lin()), obj(2))
    r.attach(2, 1)
    r.step()
    r.attach(2, 99)
    r.step()
    assert r[2].error == plcif.ERR_TARGET
    r.axes = {1: 5.0}
    assert r.step().pos(2) == [5, 0, 0]  # still at the old place in the chain
    r.attach(2, 1)
    r.step()
    assert (r[2].error, r[2].attached, r[2].parent) == (plcif.ERR_NONE, True, 1)


def test_loop_is_refused_and_can_be_solved():
    r = Runner(obj(1), obj(2), obj(3, axis=lin()))
    r.attach(1, 2)
    r.step()
    r.attach(2, 1)
    r.step()
    assert (r[2].error, r[2].parent) == (plcif.ERR_LOOP, 0)
    assert (r[1].error, r[1].parent) == (plcif.ERR_NONE, 2)
    r.release(1)
    r.step()
    assert (r[2].error, r[2].parent) == (plcif.ERR_NONE, 1)


def test_refused_loop_costs_nothing_until_something_changes(monkeypatch):
    r = Runner(obj(1), obj(2), obj(3))
    r.attach(1, 2)
    r.step()
    r.attach(2, 1)
    r.step()
    checks = []
    monkeypatch.setattr(r.sim.contacts, "recheck", lambda: checks.append(r.sim.time))
    r.step()
    assert (r[2].error, checks) == (plcif.ERR_LOOP, [])
    r.attach(2, 3)  # another target is no loop
    r.step()
    assert (r[2].error, r[2].parent, len(checks)) == (plcif.ERR_NONE, 3, 1)


def test_attached_to_itself():
    r = Runner(obj(1))
    r.attach(1, 1)
    r.step()
    assert (r[1].error, r[1].attached) == (plcif.ERR_LOOP, False)
    r.release(1)
    r.step()
    assert r[1].error == plcif.ERR_NONE


def test_command_before_a_refused_loop_works_again():
    r = Runner(obj(1), obj(2, axis=lin()), obj(3))
    r.attach(3, 1)
    r.attach(1, 2)
    r.step()
    r.attach(1, 3)
    r.step()
    assert r[1].error == plcif.ERR_LOOP
    r.attach(1, 2)
    r.step()
    assert (r[1].error, r[1].parent, r[1].attached) == (plcif.ERR_NONE, 2, True)


def test_layout_parent_stays_without_a_command():
    r = Runner(obj(1, axis=lin()), obj(2, parent=1, at=(1, 0, 0)))
    r.axes = {1: 10.0}
    assert r.step().pos(2) == [11, 0, 0]
    assert not r[2].attached


def test_attached_axis_keeps_its_place():
    """An object with an own axis can be attached too, e.g. a gripper finger."""
    r = Runner(obj(1, axis=lin((0, 1, 0))), obj(2, axis=lin()))
    r.axes = {2: 30.0}
    r.step()
    r.attach(2, 1)
    r.step()
    assert r.pos(2) == [30, 0, 0]
    r.axes = {1: 5.0, 2: 40.0}
    assert r.step().pos(2) == [40, 5, 0]


def test_nothing_is_dropped_when_the_connection_is_lost():
    r = Runner(obj(1, axis=lin()), obj(2))
    r.attach(2, 1)
    r.step()
    r.sim.step(0.01, {})
    assert r[2].attached
    r.axes = {1: 50.0}  # the axis has moved in the meantime
    assert r.step().pos(2) == [50, 0, 0]


def test_reset_by_the_plc():
    r = Runner(obj(1, axis=lin()), obj(2))
    r.attach(2, 1)
    r.step()
    r.axes = {1: 10.0}
    r.step()
    r.step(reset=True)
    assert r.pos(2) == [0, 0, 0]
    assert r[2].parent == 0
    r.step(reset=True)
    assert [e for e in r.events() if e[0] == "reset"] == [("reset", 0, 0)]


def test_reset_by_the_user_does_not_attach_again():
    r = Runner(obj(1, axis=lin()), obj(2))
    r.attach(2, 1)
    r.step()
    r.sim.reset(keep_commands=True)
    r.step()
    assert not r[2].attached
    r.release(2)
    r.step()
    r.attach(2, 1)
    r.step()
    assert r[2].attached


def test_remove_takes_the_whole_chain():
    r = Runner(obj(1), obj(2), obj(3), obj(4))
    r.attach(2, 1)
    r.attach(3, 2)
    r.step()
    r.commands[1] = Command(remove=True)
    r.step()
    assert [r[i].exists for i in (1, 2, 3, 4)] == [False, False, False, True]
    assert r.events("remove") == [("remove", 1, 0)]


def test_nothing_happens_in_edit_mode():
    r = Runner(obj(1, axis=lin(value=3)), obj(2))
    r.sim.set_live(False)
    r.axes = {1: 10.0}
    r.attach(2, 1)
    r.step()
    assert r.pos(1) == [3, 0, 0]
    assert r[2].parent == 0
    r.sim.set_manual(1, 20.0)
    assert r.step().pos(1) == [20, 0, 0]


def magazine(parts=2, **kw):
    m = Magazine(nx=2, ny=1, nz=1, dx=30, pool=parts, **({"delay": 0.0} | kw))
    return [
        obj(1, "Tray", at=(100, 0, 0), magazine=m),
        *(obj(10 + k, f"Teil {k}", parent=1, ptype="Teil", stock_of=1) for k in range(parts)),
    ]


def test_magazine_gives_the_next_part_and_refills():
    r = Runner(obj(5, axis=lin((0, 0, 1))), *magazine(4))
    r.step()
    assert (r[1].found, r[1].count) == (10, 2)
    assert r.pos(11) == [130, 0, 0]
    assert [r[i].exists for i in (10, 11, 12, 13)] == [True, True, False, False]
    r.attach(10, 5)
    r.step()
    assert (r[1].found, r[1].count) == (11, 1)
    r.attach(11, 5)
    r.step()
    assert (r[1].found, r[1].count) == (12, 2)  # empty, so it was filled with the other two


def test_magazine_waits_for_its_delay_and_for_free_parts():
    r = Runner(obj(5), *magazine(2, delay=1.0))
    r.attach(10, 5)
    r.attach(11, 5)
    r.step()
    r.step(2.0)
    assert (r[1].found, r[1].count) == (0, 0)  # all parts are in use
    r.commands[10] = Command(remove=True)
    r.step()
    r.release(10)
    r.step(0.1)
    assert (r[1].found, r[1].count) == (10, 1)


def test_part_comes_back_when_the_plc_has_seen_that_it_was_gone():
    """A part has the same number in its next life, so the PLC must be able to tell the lives apart."""
    r = Runner(obj(5), *magazine(1))
    r.attach(10, 5)
    r.step()
    r.commands[10] = Command(attach=True, attached_to=5, remove=True)
    r.step()
    r.commands[10] = Command(attach=True, attached_to=5)
    r.step(5.0)
    assert not r[10].exists  # it would hang on the gripper again
    r.release(10)
    r.step()
    assert (r[10].exists, r[10].parent, r[10].attached) == (True, 1, False)


def test_part_is_gone_for_some_cycles_at_least():
    r = Runner(obj(5), *magazine(1))
    r.attach(10, 5)
    r.step()
    r.commands[10] = Command(remove=True)
    r.step()
    r.release(10)
    r.step(0.05)
    assert not r[10].exists
    r.step(0.05)
    assert r[10].exists


def test_magazine_that_was_removed_gives_no_parts():
    r = Runner(obj(5), *magazine(4))
    r.attach(10, 5)
    r.attach(11, 5)
    r.commands[1] = Command(remove=True)
    r.step()
    r.step(1.0)
    assert (r[1].found, r[1].count) == (0, 0)
    assert [r[i].exists for i in (10, 11, 12, 13)] == [True, True, False, False]


def test_tray_that_hangs_on_its_own_part():
    r = Runner(obj(5), *magazine(1))
    r.attach(10, 5)
    r.step()
    r.attach(1, 10)
    r.step()
    assert r[1].parent == 10
    r.commands[10] = Command(attach=True, attached_to=5, remove=True)
    r.step()
    r.commands = {}
    r.step(1.0)
    assert not r[1].exists
    assert not r[10].exists  # in its tray again the two would hold each other


def test_manual_refill_on_the_rising_edge():
    r = Runner(obj(5), *magazine(4, auto=False))
    r.attach(10, 5)
    r.step()
    r.commands[1] = Command(refill=True)
    r.step()
    assert (r[1].found, r[1].count) == (12, 2)
    r.attach(12, 5)
    r.step()
    assert r[1].count == 1


def test_upper_layer_first():
    parts = [obj(10 + k, parent=1, stock_of=1) for k in range(4)]
    r = Runner(obj(1, magazine=Magazine(nx=2, nz=2, dx=10, dz=5, pool=4)), *parts)
    r.step()
    assert r[1].found == 12
    assert r.pos(12) == [0, 0, 5]


def test_mount_check():
    mount = Mount(to="Gehäuse", pose=Pose(z=10), tol_mm=0.5, tol_deg=1)
    r = Runner(
        obj(1, "Gehäuse"), obj(2, "Halter", at=(0, 0, 4)), obj(3, "Platine", at=(0, 0.3, 10), mount=mount)
    )
    r.step()
    assert not r[3].mount_ok
    r.attach(2, 1)
    r.attach(3, 2)  # the housing is found over the holder
    r.step()
    assert r[3].mount_ok
    assert r[3].mount_dev == pytest.approx(0.3)


def test_mount_check_fails_when_turned_or_away():
    mount = Mount(to="Gehäuse", pose=Pose(z=10))
    r = Runner(
        obj(1, "Gehäuse"),
        obj(2, "A", at=(0, 0.6, 10), mount=mount),
        obj(3, "B", at=(0, 0, 10), turn=(1.5, 0, 0), mount=mount),
    )
    r.attach(2, 1)
    r.attach(3, 1)
    r.step()
    assert not r[2].mount_ok
    assert not r[3].mount_ok


def test_pose_for_the_plc_is_relative_to_the_reference():
    r = Runner(obj(1, at=(100, 0, 0), turn=(90, 0, 0)), obj(2, at=(100, 50, 0), ref=1), obj(3, at=(1, 2, 3)))
    r.step()
    assert np.allclose(r.sim.pose_for_plc(r[2]), (50, 0, 0, -90, 0, 0))
    assert np.allclose(r.sim.pose_for_plc(r[3]), (1, 2, 3, 0, 0, 0))


def test_cycle_event_on_the_rising_edge():
    r = Runner(obj(1, geometry=box()))
    for bit in (False, True, True, False, True):
        r.step(cycle=bit)
    assert r.events() == [("cycle", 0, 0), ("cycle", 0, 0)]
