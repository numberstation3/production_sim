"""Simulation thread: TwinCAT -> simulation -> TwinCAT and browser."""

from __future__ import annotations

import logging
import struct
import threading
import time
from collections.abc import Callable, Iterable, Mapping

import numpy as np

from . import frames, plcif
from .ads import Link
from .cad import Asset
from .contact import Shapes
from .model import WORLD, Pose, Scene
from .sim import Command, Event, PlcData, Sim, State

log = logging.getLogger(__name__)

# Frame for the browser: head (type 1, 1 = all objects, number, -, time) and records.
HEAD = struct.Struct("<BBHId")
RECORD = np.dtype(
    [
        ("id", "<u2"),
        ("flags", "<u2"),
        ("parent", "<u2"),
        ("error", "<u2"),
        ("found", "<u2"),
        ("count", "<u2"),
        ("pos", "<f4", (3,)),
        ("quat", "<f4", (4,)),
        ("q", "<f4"),
        ("dev", "<f4"),
    ]
)
EXISTS, ATTACHED, DETECT, COLLISION, MOUNT_OK, IN_POS = 1, 2, 4, 8, 16, 32
FRAME_TIME = 0.02  # seconds between two frames
KEY_TIME = 1.0  # a recording gets a complete frame that often
RESTART_TIME = 0.3  # bLive goes off that long after a reset in the browser, in seconds

CTRL = struct.Struct("<??HI")


def frame(t: float, states: Iterable[State], key: bool) -> bytes:
    states = list(states)
    r = np.zeros(len(states), RECORD)
    if states:
        world = np.array([s.world for s in states])
        r["pos"], r["quat"] = world[:, :3, 3], frames.quaternions(world)
        values = r[["id", "flags", "parent", "error", "found", "count", "q", "dev"]]
        for k, s in enumerate(states):
            flags = (
                s.exists * EXISTS
                | s.attached * ATTACHED
                | s.detect * DETECT
                | s.collision * COLLISION
                | s.mount_ok * MOUNT_OK
                | s.in_pos * IN_POS
            )
            values[k] = (s.obj.id, flags, s.parent, s.code, s.found, s.count, s.q, s.mount_dev)
    return HEAD.pack(1, key, len(states), 0, t) + r.tobytes()


def state_for_plc(sim: Sim, s: State) -> np.ndarray:
    """What the PLC reads in GVL_Sim.aObj[n], one record of plcif.OBJ_STATE."""
    r = np.zeros(1, plcif.OBJ_STATE)
    r[0] = (
        s.exists,
        s.attached and not s.error,
        s.detect,
        s.collision,
        s.mount_ok,
        s.in_pos,
        s.code,
        s.found,
        s.count,
        s.parent if s.exists else WORLD,
        0,
        s.mount_dev,
        sim.pose_for_plc(s),
        plcif.plc_string(s.obj.name),
    )
    return r


class Engine:
    """Runs the simulation. The callbacks are called from its thread."""

    def __init__(self, on_frame: Callable[[bytes], None], on_events: Callable[[list[Event]], None]):
        self.on_frame, self.on_events = on_frame, on_events
        self.link = Link()
        self.lock = threading.RLock()
        self.sim = Sim(Scene())
        self.raw: dict[int, float] = {}  # values of the linked axes as they come from TwinCAT
        self.period = 0.0  # measured cycle time in seconds
        self.work = 0.0  # computing time of a cycle in seconds
        self.recording = False
        self._manual: dict[int, Command] = {}  # attached by hand, without a PLC
        self._plc_seen = False
        self._life = 0
        self._restart = 0.0  # simulation time when bLive comes back
        self._pending: set[int] = set()  # changed since the last frame
        self._outputs: dict[int, bytes] = {}  # state of all objects for the PLC
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="simulation", daemon=True)
        self._thread.start()

    # ---------------------------------------------------------------- interface

    def load(self, scene: Scene, assets: Mapping[str, Asset] | None = None) -> None:
        """Take over a scene. assets: only for another project."""
        with self.lock:
            if assets is not None:
                self.sim.shapes = Shapes(assets)
            self.sim.load(scene)
            self._pending = set()
            self._outputs = {}
        self.link.load(scene)

    def set_rules(self, scene: Scene) -> None:
        """Take over the settings of the collision check, also in live mode."""
        with self.lock:
            self.sim.set_rules(scene)

    @property
    def live(self) -> bool:
        return self.sim.live

    @property
    def plc_seen(self) -> bool:
        """The PLC has given commands since the start of the live mode, attaching by hand has no effect."""
        return self._plc_seen

    def set_live(self, live: bool) -> None:
        with self.lock:
            self._manual, self._plc_seen = {}, False
            self.sim.set_live(live)

    def reset(self) -> None:
        """Back to the layout. Commands of the PLC that are still active count as done.

        The PLC program sees a gap in bLive and can start its sequence again.
        """
        with self.lock:
            self._manual = {}
            self._restart = self.sim.time + RESTART_TIME
            self.sim.reset(keep_commands=True)

    def set_axis(self, oid: int, q: float) -> None:
        """Move an axis by hand; an axis linked to TwinCAT takes its own value again."""
        with self.lock:
            s = self.sim.states.get(oid)
            if s is not None and s.obj.axis is not None:
                self.sim.set_manual(oid, q)

    def driven_poses(self, values: Mapping[int, float]) -> dict[int, Pose]:
        """Poses of the parts of closed kinematics while an axis is moved in the layout."""
        with self.lock:
            return self.sim.driven_poses(values)

    def attach(self, oid: int, to: int | None) -> None:
        """Attach by hand, as long as no PLC gives the commands."""
        with self.lock:
            if to is None:
                self._manual.pop(oid, None)
            else:
                self._manual[oid] = Command(attach=True, attached_to=to)

    def key_frame(self) -> bytes:
        with self.lock:
            return frame(self.sim.time, self.sim.states.values(), True)

    def close(self) -> None:
        self._stop = True
        self._thread.join(5)
        self.link.close()

    # ---------------------------------------------------------------- thread

    def _run(self) -> None:
        last = due = time.perf_counter()
        next_frame = next_key = 0.0
        while not self._stop:
            raw, plc = self.link.read()
            start = time.perf_counter()
            with self.lock:
                dt, last = start - last, start
                try:
                    self._cycle(dt, raw, plc)
                except Exception:  # keep running, the next cycle may work again
                    log.exception("simulation cycle failed")
                events = self.sim.drain_events()
                t = self.sim.time
                data = b""
                if self.recording and t >= next_key:
                    data = frame(t, self.sim.states.values(), True)
                    next_key = t + KEY_TIME
                elif self._pending and t >= next_frame:
                    states = [self.sim.states[i] for i in self._pending if i in self.sim.states]
                    data = frame(t, states, False)
                if not self.recording:
                    next_key = 0.0  # a recording begins with a complete frame
                if data:
                    next_frame = t + FRAME_TIME * 0.9  # tolerance, the cycle is not exact
                    self._pending = set()
                sensors = {i: s.detect for i, s in self.sim.states.items() if s.obj.sensor}
                live = self.sim.live and t >= self._restart
                ctrl = CTRL.pack(live, bool(self.sim.collisions), plcif.VERSION, self._life)
                outputs = dict(self._outputs)
            if data:
                self.on_frame(data)
            if events:
                self.on_events(events)
            self.link.write(ctrl, outputs, sensors)

            now = time.perf_counter()
            self.work += 0.05 * (now - start - self.work)
            self.period += 0.05 * (dt - self.period)
            due = max(due + self.sim.scene.ads.cycle_ms / 1000, now - 0.05)
            if due > now:
                time.sleep(due - now)

    def _cycle(self, dt: float, raw: dict[int, float], plc: PlcData | None) -> None:
        sim = self.sim
        self._life = (self._life + 1) % 2**32
        if raw or not self.link.online:
            self.raw = raw
        axes = {}
        for i, value in raw.items():
            s = sim.states.get(i)
            if s is not None and s.obj.axis is not None:
                axes[i] = s.obj.axis.scale * value + s.obj.axis.offset
        if plc is not None:
            self._plc_seen = True
        elif not self._plc_seen:
            plc = PlcData(self._manual)
        sim.step(dt, axes, plc)
        # a part that has been taken out comes back without the command given by hand
        self._manual = {i: c for i, c in self._manual.items() if i in sim.states and sim.states[i].exists}

        changed = {i for i, s in sim.states.items() if s.changed}
        for i in changed:
            sim.states[i].changed = False
        self._pending |= changed
        for i, s in sim.states.items():
            if i in changed or s.obj.ref in changed or i not in self._outputs:
                self._outputs[i] = state_for_plc(sim, s).tobytes()
