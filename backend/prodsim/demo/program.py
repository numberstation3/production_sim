"""Stand-in for the TwinCAT program of a demo project: a robot with a gripper.

It moves the axes of a fake NC and carries out a sequence like a PLC program would:
it only knows what GVL_Sim tells it. The parts are taken where stPose says they are,
so everything can be moved in the editor. The robot part is as small as possible and
just for the demos. Each demo has its own sequence on top, see cell.py and transfer.py.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Sequence
from typing import ClassVar

import numpy as np

from .. import frames
from ..editor import world
from ..fakeplc import Nc, NcAxis, Plc
from ..model import WORLD, Obj, Scene

CYCLE = 0.01  # seconds
Task = Generator[None]

AXES = [f"Roboter A{k}" for k in range(1, 7)]  # names of the NC axes
HOME = (0.0, 0.0, 90.0, 0.0, 90.0, 0.0)  # gripper downwards
JOINT_SPEED = np.array([260.0, 230.0, 280.0, 420.0, 420.0, 540.0])  # degrees/s
JOINT_ACC = 5.0 * JOINT_SPEED  # degrees/s²
LINE_SPEED, LINE_ACC = 420.0, 3000.0  # mm/s, mm/s²
APPROACH = 70.0  # mm above the part
DOWN = frames.rotation((1, 0, 0), 180)


class Problem(Exception):
    """The sequence cannot go on, with a text for the user."""


# ---------------------------------------------------------------------- robot


class Arm:
    """Kinematics of the robot template: flange in the machine coordinates (MCS)."""

    def __init__(self, params: dict[str, float]):
        self.l1, self.l2, self.l3 = params["l1"], params["l2"], params["l3"]
        self.d1, self.d2, self.d3 = params["d1"], params["d2"], params["d3"]

    def forward(self, q: Sequence[float]) -> frames.Mat:
        move, turn, y, z = frames.translation, frames.rotation, (0, 1, 0), (0, 0, 1)
        m = turn(z, q[0]) @ move([self.d1, 0, 0]) @ turn(y, q[1]) @ move([0, 0, self.l1]) @ turn(y, q[2])
        m = m @ move([-self.d3, self.d2, 0]) @ turn(z, q[3]) @ move([0, 0, self.l2]) @ turn(y, q[4])
        return m @ move([0, 0, self.l3]) @ turn(z, q[5])

    def inverse(self, flange: frames.Mat, near: Sequence[float]) -> np.ndarray:
        """Joint angles in degrees, elbow up, the wrist as close as possible to the angles near."""
        x, y, z = flange[:3, 3] - self.l3 * flange[:3, 2]  # centre of the wrist
        reach2 = x * x + y * y - self.d2**2
        if reach2 <= 0:
            raise Problem("Das Ziel liegt zu dicht an der ersten Roboterachse")
        out = math.sqrt(reach2)
        q1 = math.atan2(y, x) - math.atan2(self.d2, out)
        out -= self.d1
        r, bend = math.hypot(self.l2, self.d3), math.atan2(-self.d3, self.l2)
        c = (out * out + z * z - self.l1**2 - r * r) / (2 * self.l1 * r)
        if abs(c) > 1:
            raise Problem("Das Ziel ist für den Roboter nicht erreichbar")
        elbow = math.acos(c)
        q2 = math.atan2(out, z) - math.atan2(r * math.sin(elbow), self.l1 + r * c)
        q3 = elbow - bend
        arm = frames.rotation((0, 0, 1), math.degrees(q1)) @ frames.rotation((0, 1, 0), math.degrees(q2 + q3))
        w = arm[:3, :3].T @ flange[:3, :3]
        q5 = math.atan2(math.hypot(w[0, 2], w[1, 2]), w[2, 2])
        q4, q6 = math.atan2(w[1, 2], w[0, 2]), math.atan2(w[2, 1], -w[2, 0])
        solutions = []
        for a4, a5, a6 in ((q4, q5, q6), (q4 + math.pi, -q5, q6 + math.pi)):
            q = np.degrees([q1, q2, q3, a4, a5, a6])
            turns = np.round((np.asarray(near) - q) / 360.0)
            solutions.append(q + 360.0 * turns * [0, 0, 0, 1, 0, 1])
        return min(solutions, key=lambda q: float(np.abs(q - near)[3:].sum()))


def profile(way: float, speed: float, acc: float) -> float:
    """Duration of a smooth motion that keeps both limits."""
    return max(1.875 * way / speed, math.sqrt(5.774 * way / acc))


def smooth(s: float) -> float:
    return s * s * s * (10 + s * (6 * s - 15))


# ---------------------------------------------------------------------- program


class Program:
    """What all demos need. cycle() is called once per PLC cycle."""

    FINGERS = ""  # variable of the PLC program that moves the gripper
    OPEN: float | bool = False  # its value for the open gripper
    SYMBOLS: ClassVar[dict[str, str]] = {}  # all variables of the PLC program with their types

    def __init__(self, scene: Callable[[], Scene]):
        self.scene = scene
        self.q = np.array(HOME)
        axes = zip(AXES, HOME, strict=True)
        self.nc = Nc([NcAxis(k, name, "°", q, q) for k, (name, q) in enumerate(axes, 1)])
        self.plc = Plc(500, self.SYMBOLS)
        self.plc[self.FINGERS] = self.OPEN
        self.note = ""  # for the user, why the sequence stands still
        self._tasks: list[Task] = []
        self._running = False

    # what a demo adds

    def _look_up(self, scene: Scene) -> None:
        """Object numbers; a real program has them in E_SimObj."""
        robot, gripper = find(scene, "Roboter"), find(scene, "Greifer")
        self.arm = Arm(robot.template.params)
        self.gripper, self.finger, tcp = gripper.id, gripper.template.ids[1], gripper.template.ids[-1]
        self.tool = frames.inv(world(scene, robot.template.ids[-1])) @ world(scene, tcp)

    def _sequences(self) -> list[Task]:
        """They run side by side, one step of each per cycle."""
        raise NotImplementedError

    def _positions(self) -> Sequence[float]:
        """Of all NC axes."""
        return self.q

    # ---------------------------------------------------------------- cycle

    def cycle(self) -> None:
        with self.plc.lock, self.nc.lock:
            self._clear_commands(~self.plc.obj["bExists"])  # nothing old for a part that comes back
            live = bool(self.plc.ctrl.bLive[0])
            if live and not self._running:
                self._start()
            elif not live and self._running:
                self._halt("")
                self._clear_commands()
            self._running = live
            try:
                for task in self._tasks:
                    next(task)
            except Problem as e:
                self._halt(str(e))
            for axis, position in zip(self.nc.axes, self._positions(), strict=True):
                axis.actual = axis.set = float(position)

    def _halt(self, note: str) -> None:
        self._tasks, self.note = [], note
        self.plc.ctrl.bCycle = self.plc.ctrl.bReset = False

    def _start(self) -> None:
        self.note = ""
        try:
            self._look_up(self.scene())
        except (KeyError, StopIteration):
            self.note = "Im Projekt fehlt etwas, das das Demo-Programm braucht"
            return
        self._clear_commands()
        self.plc[self.FINGERS] = self.OPEN
        self._tasks = self._sequences()

    # ---------------------------------------------------------------- blocks

    def _wait(self, condition: Callable[[], bool]) -> Task:
        while not condition():
            yield

    def _answer(self) -> Task:
        """Until the states in GVL_Sim show the effect of everything written so far.

        The simulator may have read the commands just before, so its next but one cycle counts.
        """
        start = int(self.plc.ctrl.nLifeCount[0])
        yield from self._wait(lambda: (int(self.plc.ctrl.nLifeCount[0]) - start) % 2**32 >= 2)

    def _pause(self, seconds: float) -> Task:
        for _ in range(round(seconds / CYCLE)):
            yield

    def _pose(self, i: int) -> frames.Mat:
        return frames.pose_to_mat(*self.plc.obj[i - 1]["stPose"])

    def _state(self, i: int, name: str) -> float:
        return self.plc.obj[i - 1][name]

    def _move(self, seconds: float, joints: Callable[[float], np.ndarray]) -> Task:
        steps = max(math.ceil(seconds / CYCLE), 1)
        for k in range(1, steps + 1):
            self.q = joints(smooth(k / steps))
            yield

    def _joint_move(self, target: Sequence[float]) -> Task:
        start, way = self.q, np.array(target) - self.q
        time_needed = max(profile(abs(w), v, a) for w, v, a in zip(way, JOINT_SPEED, JOINT_ACC, strict=True))
        yield from self._move(time_needed, lambda s: start + s * way)

    def _line_move(self, tcp: frames.Mat) -> Task:
        """Straight line, the orientation stays."""
        start = (self.arm.forward(self.q) @ self.tool)[:3, 3]
        way = tcp[:3, 3] - start

        def joints(s: float) -> np.ndarray:
            m = tcp.copy()
            m[:3, 3] = start + s * way
            return self._joints(m)

        yield from self._move(profile(float(np.linalg.norm(way)), LINE_SPEED, LINE_ACC), joints)

    def _joints(self, tcp: frames.Mat) -> np.ndarray:
        return self.arm.inverse(tcp @ frames.inv(self.tool), self.q)

    def _grip(self, value: float | bool) -> Task:
        self.plc[self.FINGERS] = value
        yield from self._answer()
        yield from self._wait(lambda: self._state(self.finger, "bInPos"))

    def _clear_commands(self, which: np.ndarray | slice = slice(None)) -> None:
        self.plc.obj["bAttach"][which] = False
        self.plc.obj["AttachedTo"][which] = WORLD

    def _attach(self, part: int, to: int) -> Task:
        self.plc.obj["bAttach"][part - 1] = True
        self.plc.obj["AttachedTo"][part - 1] = to
        yield from self._wait(lambda: self._state(part, "bAttached") and self._state(part, "nParent") == to)

    def _take(self, part: int, height: float, closed: float | bool) -> Task:
        """Grip a part where it lies, height above its origin, and lift it."""
        target = self._pose(part) @ frames.translation([0, 0, height]) @ DOWN
        above = frames.translation([0, 0, APPROACH]) @ target
        yield from self._joint_move(self._joints(above))
        yield from self._line_move(target)
        yield from self._grip(closed)
        yield from self._attach(part, self.gripper)
        yield from self._line_move(above)

    def _put(self, part: int, height: float, on: int, place: Sequence[float]) -> Task:
        """Set the part in the gripper down on another object, place seen from its origin."""
        target = self._pose(on) @ frames.translation(place) @ frames.translation([0, 0, height]) @ DOWN
        above = frames.translation([0, 0, APPROACH]) @ target
        yield from self._joint_move(self._joints(above))
        yield from self._line_move(target)
        yield from self._attach(part, on)
        yield from self._grip(self.OPEN)
        yield from self._line_move(above)


def find(scene: Scene, name: str) -> Obj:
    return next(o for o in scene.objects if o.name == name)
