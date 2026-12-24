"""Stand-in for the TwinCAT program of the demo cell.

It moves the axes of a fake NC and carries out a sequence like a PLC program would:
it only knows what GVL_Sim tells it. The parts are taken where stPose says they are,
so trays and carrier can be moved in the editor. The robot part is as small as
possible and just for this demo.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Generator, Sequence

import numpy as np

from .. import demo, frames
from ..editor import world
from ..fakeplc import Nc, NcAxis, Plc, Runtime
from ..model import WORLD, Obj, Scene
from . import cell

log = logging.getLogger(__name__)

CYCLE = 0.01  # seconds
Task = Generator[None]

JOINT_SPEED = np.array([260.0, 230.0, 280.0, 420.0, 420.0, 540.0])  # degrees/s
JOINT_ACC = 5.0 * JOINT_SPEED  # degrees/s²
LINE_SPEED, LINE_ACC = 420.0, 3000.0  # mm/s, mm/s²
SHUTTLE_SPEED, SHUTTLE_ACC = 900.0, 4000.0
APPROACH = 70.0  # mm above the part

GRIP = {  # height of the gripper centre above the origin of a part and width of the part
    cell.HOUSING: (10.0, 64.0),
    cell.HOLDER: (16.0, 44.0),
    cell.BOARD: (5.0, 46.0),
    cell.LID: (10.0, 64.0),
}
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
    """Everything a TwinCAT project would do, called once per PLC cycle."""

    def __init__(self, scene: Callable[[], Scene]):
        self.scene = scene
        self.nc = Nc([NcAxis(k + 1, name, "°") for k, name in enumerate(cell.AXES)])
        self.nc.axes.append(NcAxis(7, cell.SHUTTLE))
        self.plc = Plc(500, {cell.GRIPPER: "LREAL", cell.BARRIER: "BOOL", "MAIN.nProducts": "INT"})
        self.plc[cell.GRIPPER] = cell.OPENING
        self.note = ""  # for the user, why the sequence stands still
        self._tasks: list[Task] = []
        self._running = False
        self._set(cell.HOME, 0.0)

    def _set(self, joints: Sequence[float], shuttle: float) -> None:
        for axis, q in zip(self.nc.axes, (*joints, shuttle), strict=True):
            axis.actual, axis.set = axis.set, float(q)

    def cycle(self) -> None:
        with self.plc.lock, self.nc.lock:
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
            for axis in self.nc.axes:
                axis.actual = axis.set

    def _halt(self, note: str) -> None:
        self._tasks, self.note = [], note
        self.plc.ctrl.bCycle = False

    def _start(self) -> None:
        self.note = ""
        scene = self.scene()
        try:
            self._look_up(scene)
        except (KeyError, StopIteration):
            self.note = "Im Projekt fehlt etwas, das das Demo-Programm braucht"
            return
        self._clear_commands()
        self.plc[cell.GRIPPER] = cell.OPENING
        self.q = np.array([a.set for a in self.nc.axes[:6]])
        self.shuttle = self.nc.axes[6].set
        self.product: list[int] = []
        self.free = self.done = False
        self._tasks = [self._robot(), self._shuttle(), self._output()]

    def _look_up(self, scene: Scene) -> None:
        """Object numbers; a real program has them in E_SimObj."""

        def find(name: str) -> Obj:
            return next(o for o in scene.objects if o.name == name)

        robot, gripper = find("Roboter"), find("Greifer")
        self.arm = Arm(robot.template.params)
        self.gripper, self.finger, tcp = gripper.id, gripper.template.ids[1], gripper.template.ids[-1]
        flange = robot.template.ids[-1]
        self.tool = frames.inv(world(scene, flange)) @ world(scene, tcp)
        self.carrier = find("Werkstückträger").id
        self.trays = {part: find(f"Tray {part}").id for part in GRIP}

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

    def _pose(self, i: int) -> frames.Mat:
        return frames.pose_to_mat(*self.plc.obj[i - 1]["stPose"])

    def _state(self, i: int, name: str) -> float:
        return self.plc.obj[i - 1][name]

    def _move(self, seconds: float, joints: Callable[[float], np.ndarray]) -> Task:
        steps = max(math.ceil(seconds / CYCLE), 1)
        for k in range(1, steps + 1):
            self.q = joints(smooth(k / steps))
            yield

    def _joint_move(self, target: np.ndarray) -> Task:
        start, way = self.q, target - self.q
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

    def _grip(self, width: float) -> Task:
        self.plc[cell.GRIPPER] = width
        yield from self._answer()
        yield from self._wait(lambda: self._state(self.finger, "bInPos"))

    def _command(self, part: int, to: int) -> None:
        self.plc.obj["bAttach"][part - 1] = to != WORLD
        self.plc.obj["AttachedTo"][part - 1] = to

    def _clear_commands(self) -> None:
        self.plc.obj["bAttach"] = False
        self.plc.obj["AttachedTo"] = WORLD

    def _attach(self, part: int, to: int) -> Task:
        self._command(part, to)
        yield from self._wait(lambda: self._state(part, "bAttached") and self._state(part, "nParent") == to)

    # ---------------------------------------------------------------- sequence

    def _pick(self, kind: str) -> Generator[None, None, int]:
        height, width = GRIP[kind]
        tray = self.trays[kind]
        yield from self._wait(lambda: self._state(tray, "nObject") > 0)
        part = int(self._state(tray, "nObject"))
        target = self._pose(part) @ frames.translation([0, 0, height]) @ DOWN
        above = frames.translation([0, 0, APPROACH]) @ target
        yield from self._joint_move(self._joints(above))
        yield from self._line_move(target)
        yield from self._grip(width)
        yield from self._attach(part, self.gripper)
        yield from self._line_move(above)
        return part

    def _place(self, part: int, kind: str, on: int, z: float) -> Task:
        height, _ = GRIP[kind]
        target = self._pose(on) @ frames.translation([0, 0, z + height]) @ DOWN
        above = frames.translation([0, 0, APPROACH]) @ target
        yield from self._joint_move(self._joints(above))
        yield from self._line_move(target)
        yield from self._attach(part, on)
        yield from self._grip(cell.OPENING)
        yield from self._line_move(above)
        if kind in cell.MOUNTS and not self._state(part, "bMountOk"):
            raise Problem(f"{kind} sitzt nicht richtig: {self._state(part, 'fMountDev'):.2f} mm daneben")

    def _robot(self) -> Task:
        yield from self._joint_move(np.array(cell.HOME))
        while True:
            self.plc.ctrl.bCycle = True
            housing = yield from self._pick(cell.HOUSING)
            self.plc.ctrl.bCycle = False
            yield from self._wait(lambda: self.free)  # the carrier is empty and in its place
            yield from self._place(housing, cell.HOUSING, self.carrier, 0.0)
            parts = {cell.HOUSING: housing}
            for kind, (to, z) in cell.MOUNTS.items():
                parts[kind] = yield from self._pick(kind)
                yield from self._place(parts[kind], kind, parts[to], z)
            self.product, self.free, self.done = list(parts.values()), False, True
            self.plc["MAIN.nProducts"] += 1

    def _shuttle(self) -> Task:
        yield from self._shuttle_to(0.0)
        while True:
            self.free = True
            yield from self._wait(lambda: self.done)
            self.done = False
            yield from self._shuttle_to(cell.STROKE)
            yield from self._wait(lambda: not self._state(self.product[0], "bExists"))
            for i in self.product:  # the commands are done, the parts may come back in a tray
                self._command(i, WORLD)
            yield from self._shuttle_to(0.0)

    def _shuttle_to(self, target: float) -> Task:
        start, way = self.shuttle, target - self.shuttle
        steps = max(math.ceil(profile(abs(way), SHUTTLE_SPEED, SHUTTLE_ACC) / CYCLE), 1)
        for k in range(1, steps + 1):
            self.shuttle = start + smooth(k / steps) * way
            yield

    def _output(self) -> Task:
        """Last task of the cycle: positions to the drives."""
        while True:
            self._set(self.q, self.shuttle)
            yield


class StandIn:
    """Runs the program in a thread, reachable over ADS."""

    def __init__(self, scene: Callable[[], Scene]):
        self.program = Program(scene)
        self._runtime = Runtime({501: self.program.nc, 851: self.program.plc}, demo.IP)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="demo", daemon=True)
        self._thread.start()

    @property
    def note(self) -> str:
        return self.program.note

    def close(self) -> None:
        self._stop.set()
        self._thread.join(2)
        self._runtime.close()

    def _run(self) -> None:
        due = time.perf_counter()
        while not self._stop.is_set():
            self.program.cycle()
            due = max(due + CYCLE, time.perf_counter() - 0.05)
            time.sleep(max(due - time.perf_counter(), 0))
