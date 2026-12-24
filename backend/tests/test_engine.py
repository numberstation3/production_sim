"""The simulation thread without a PLC: attaching by hand and the frames of a recording."""

import time

import pytest
from helpers import box, lin, obj

from prodsim.engine import Engine
from prodsim.model import Magazine, Scene, Sensor
from prodsim.motion import decode


@pytest.fixture
def frames():
    return []


@pytest.fixture
def engine(frames):
    e = Engine(frames.append, lambda events: None)
    yield e
    e.close()


def wait(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timeout"
        time.sleep(0.002)


def test_part_attached_by_hand_is_free_in_its_next_life(engine):
    engine.load(
        Scene(
            objects=[
                obj(1, "Schlitten", axis=lin(), geometry=box()),
                obj(2, "Tray", at=(0, 0, 10), magazine=Magazine(delay=0)),
                obj(3, "Teil 1", parent=2, stock_of=2, geometry=box()),
                obj(4, "Senke", at=(100, 0, 10), sensor=Sensor(type="zone", removes=True)),
            ]
        )
    )
    engine.set_live(True)
    part = engine.sim.states[3]
    for _ in range(2):
        wait(lambda: part.exists and not part.attached)
        engine.set_axis(1, 0.0)
        engine.attach(3, 1)
        wait(lambda: part.attached)
        engine.set_axis(1, 100.0)
        wait(lambda: not part.exists)


def test_every_recording_begins_with_a_complete_frame(engine, frames):
    """Also when nothing moves and the last recording has just ended."""
    engine.load(Scene(objects=[obj(1, geometry=box()), obj(2)]))
    engine.set_live(True)
    for _ in range(2):
        time.sleep(0.05)
        frames.clear()
        engine.recording = True
        wait(lambda: frames, 0.5)
        _, key, _, records = decode(frames[0])
        engine.recording = False
        assert key and len(records) == 2


def test_fresh_frame_shows_what_was_changed_before(engine):
    """A picture of a camera must not be older than its request."""
    engine.load(Scene(objects=[obj(1, axis=lin(), geometry=box()), obj(2)]))
    for k in range(1, 20):
        engine.set_axis(1, float(k))
        _, key, request, records = decode(engine.fresh_frame(k))
        assert (key, request, len(records), records["pos"][0][0]) == (True, k, 2, k)
