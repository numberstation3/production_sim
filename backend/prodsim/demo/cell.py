"""The demo cell: robot, linear axis and four trays assemble a small device.

Device: Gehäuse <- Platinenhalter <- Platine, Gehäuse <- Deckel. All parts have their
origin in the middle of their lower side.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import ClassVar

from .. import frames
from .. import solids as so
from ..fakeplc import NcAxis
from ..model import Magazine, Mount, Pose, Scene, Sensor
from ..project import Project, Workspace
from . import build
from .build import Builder
from .program import CYCLE, HOME, Problem, Program, Task, find, profile, smooth

NAME = "Demo-Zelle"
SHUTTLE = "Linearachse"  # NC axis
SHUTTLE_SPEED, SHUTTLE_ACC = 900.0, 4000.0  # mm/s, mm/s²
GRIPPER = "MAIN.fGripper"  # opening in mm
BARRIER = "MAIN.bLightBarrier"
OPENING = 72.0  # mm between the open fingers
STROKE = 600.0

HOUSING, HOLDER, BOARD, LID = "Gehäuse", "Platinenhalter", "Platine", "Deckel"

# where the parts belong: part they are attached to and height above its origin
MOUNTS = {HOLDER: (HOUSING, 2.0), BOARD: (HOLDER, 16.0), LID: (HOUSING, 10.0)}

LIGHT, DARK, STEEL, ACCENT, TRAY = "#eceff1", "#38434e", "#a9b1b9", "#0f8a8f", "#c3ccd4"

Bodies = list[so.Body]
Pair = tuple[float, float]


def corners(x: float, y: float) -> list[Pair]:
    return [(sx * x, sy * y) for sx in (-1, 1) for sy in (-1, 1)]


# ---------------------------------------------------------------------- the device


def housing() -> Bodies:
    shell = so.cut(so.plate(100, 64, 10, 6), so.plate(96, 60, 10, 4, (0, 0, 2)))
    shell = so.fillet(shell, 1.2, lambda e: abs(e.middle[2]) < 0.01)
    domes = [
        so.cut(so.cylinder(6, 7.5, (x, y, 1)), so.cylinder(2.5, 8, (x, y, 3))) for x, y in corners(44, 26)
    ]
    return [(so.fuse(shell, *domes), DARK)]


def holder() -> Bodies:
    frame = so.cut(so.plate(84, 44, 3, 4), so.plate(62, 27, 5, 3, (0, 0, -1)))
    posts = [so.cylinder(6, 16, (x, y, 0)) for x, y in corners(37, 17)]
    grips = [so.plate(24, 2.5, 16, 0.6, (0, y, 0)) for y in (-20.75, 20.75)]  # for the gripper, 44 mm
    return [(so.fuse(frame, *posts, *grips), "#f2b134")]


def board() -> Bodies:
    top = 1.6
    holes = [so.cylinder(3.2, 3, (x, y, -0.5)) for x, y in corners(37, 17)]
    shield = so.fillet(so.box(18, 24, 3, (16, 4, top)), 0.5, lambda e: abs(e.middle[2] - top - 3) < 0.01)
    slots = [so.box(6, 5, 5, (37, y, top + 1.2)) for y in (-9, 0, 9)]
    plug = so.cut(so.box(9, 30, 7.4, (34, 0, top)), *slots)
    small = [so.box(2, 1.2, 0.8, (x, y, top)) for x in (-22, -17, -12, -7) for y in (-18, -14)]
    return [
        (so.cut(so.plate(80, 46, top, 2), *holes), "#1c7c47"),
        (so.box(14, 14, 1.4, (-8, 6, top)), "#22272c"),
        (so.box(7, 5, 1.2, (-24, -4, top)), "#22272c"),
        (shield, STEEL),
        (plug, LIGHT),
        *((so.cylinder(6, 7, (-30, y, top)), "#3a6ea8") for y in (3, 11)),
        *((s, "#c9b38a") for s in small),
        (so.cylinder(3, 3, (2, -16, top)), "#e5484d"),
    ]


def lid() -> Bodies:
    hood = so.cut(so.plate(100, 64, 20, 6), so.plate(96, 60, 18, 4))
    hood = so.fillet(hood, 2.5, lambda e: abs(e.middle[2] - 20) < 0.01)
    hood = so.cut(hood, so.box(8, 32, 17.6, (49, 0, 0)))  # for the plug
    label = so.plate(56, 26, 0.3, 2, (-8, 0, 20))
    return [(hood, LIGHT), (label, ACCENT), (so.cylinder(4, 0.6, (34, -16, 19.9)), "#39b54a")]


# ---------------------------------------------------------------------- fixtures


def tray(size: Pair, n: tuple[int, int], pitch: Pair, pins: bool = False) -> Bodies:
    """Tray with its origin on the first place."""
    (x, y), (nx, ny), (dx, dy) = size, n, pitch
    mx, my = (nx - 1) * dx / 2, (ny - 1) * dy / 2
    places = [(i * dx, k * dy) for i in range(nx) for k in range(ny)]
    top = 0.0 if pins else 2.0
    plate = so.plate(2 * mx + x + 22, 2 * my + y + 22, 8 + top, 8, (mx, my, -8))
    if not pins:
        return [(so.cut(plate, *(so.plate(x + 1, y + 1, 4, 5, (px, py, 0)) for px, py in places)), TRAY)]
    studs = [so.cylinder(7, 5, (px + sx, py + sy, 0)) for px, py in places for sx, sy in corners(37, 17)]
    return [(plate, TRAY), *((s, STEEL) for s in studs)]


def carrier() -> Bodies:
    """Workpiece carrier with four angles around the housing, its origin is the nest."""
    outline = so.plate(100.6, 64.6, 12, 6.3, (0, 0, -1))
    gaps = [so.box(72, 90, 12, (0, 0, -1)), so.box(130, 36, 12, (0, 0, -1))]
    angles = so.cut(so.plate(112, 76, 8, 5), outline, *gaps)
    return [(so.plate(122, 98, 12, 5, (0, 0, -12)), STEEL), (angles, ACCENT)]


def tunnel() -> Bodies:
    cover = so.cut(so.plate(150, 136, 150, 6), so.box(160, 128, 146, (0, 0, -2)))
    stripe = so.box(150.4, 136.4, 10, (0, 0, 118))
    return [(cover, DARK), (so.cut(stripe, so.box(160, 130, 20, (0, 0, 113))), ACCENT)]


# ---------------------------------------------------------------------- project


def create(workspace: Workspace) -> Project:
    return build.create(workspace, NAME, "montage", _build)


def _build(b: Builder) -> None:
    table = b.ed.insert_template("table", {"x": 1500, "y": 1000, "height": 800})
    mcs, flange = b.robot(table, Pose(y=130, u=-90))
    # the PLC gives the width between the fingers, each finger moves half of it
    fingers = {"opening": OPENING, "stroke": 16, "speed": 160}
    b.gripper(flange, fingers, GRIPPER, scale=-0.5, offset=OPENING / 2)

    linear = b.ed.insert_template("linear", {"stroke": STROKE}, table, Pose(x=-60, y=-270))
    carriage = b.ed.scene.get(linear).template.ids[1]
    b.ed.patch(carriage, {"axis": build.nc(SHUTTLE)})
    nest = b.body("carrier", carrier())
    b.add(name="Werkstückträger", parent=carriage, ref=mcs, pose=Pose(z=12), geometry=nest)

    def magazine(part: str, look: Callable[[], Bodies], size, n, pitch, at, pins=False) -> None:
        key = look.__name__
        (nx, ny), (dx, dy) = n, pitch
        x, y = at[0] - (nx - 1) * dx / 2, at[1] - (ny - 1) * dy / 2
        mount = None
        if part in MOUNTS:
            to, z = MOUNTS[part]
            mount = Mount(to=to, pose=Pose(z=z))
        m = Magazine(nx=nx, ny=ny, dx=dx, dy=dy, dz=0, pool=nx * ny + 2, delay=1.0, part_type=part)
        m.geometry, m.mount, m.part_pose = b.body(key, look()), mount, Pose(z=5.0 if pins else 0.0)
        plate = b.body(f"tray_{key}", tray(size, n, pitch, pins))
        b.add(
            name=f"Tray {part}", parent=table, ref=mcs, pose=Pose(x=x, y=y, z=8), geometry=plate, magazine=m
        )

    magazine(HOUSING, housing, (100, 64), (2, 2), (112, 92), (-420, 205))
    magazine(LID, lid, (100, 64), (2, 2), (112, 92), (-420, -20))
    magazine(HOLDER, holder, (84, 44), (2, 3), (96, 76), (400, 255))
    magazine(BOARD, board, (80, 46), (2, 3), (92, 78), (400, 10), pins=True)

    b.add(name="Ausgang", parent=table, pose=Pose(x=540, y=-270), geometry=b.body("tunnel", tunnel()))
    barrier = Sensor(type="beam", length=176, symbol=BARRIER)
    b.add(name="Lichtschranke", parent=table, pose=Pose(x=452, y=-358, z=108, u=90), sensor=barrier)
    sink = Sensor(type="zone", size=(20, 80, 50), types=[HOUSING], removes=True)
    b.add(name="Teilesenke", parent=table, pose=Pose(x=585, y=-270, z=118), sensor=sink)
    _step_files(b.project)


def _step_files(project: Project) -> None:
    """The device as STEP files, to try the import."""
    folder = project.folder / "cad"
    folder.mkdir(exist_ok=True)
    parts = {HOUSING: (housing(), 0.0), HOLDER: (holder(), 2.0), BOARD: (board(), 18.0), LID: (lid(), 10.0)}
    device = [(name, bodies, frames.translation([0, 0, z])) for name, (bodies, z) in parts.items()]
    so.write_step(folder / "Geraet.step", "Gerät", device)
    so.write_step(folder / "Deckel.step", LID, device[-1:])


# ---------------------------------------------------------------------- sequence

GRIP = {  # height of the gripper centre above the origin of a part and width of the part
    HOUSING: (10.0, 64.0),
    HOLDER: (16.0, 44.0),
    BOARD: (5.0, 46.0),
    LID: (10.0, 64.0),
}


class Assembly(Program):
    """Robot and linear axis run side by side."""

    FINGERS, OPEN = GRIPPER, OPENING
    SYMBOLS: ClassVar = {GRIPPER: "LREAL", BARRIER: "BOOL", "MAIN.nProducts": "INT"}

    def __init__(self, scene: Callable[[], Scene]):
        super().__init__(scene)
        self.nc.axes.append(NcAxis(7, SHUTTLE))
        self.shuttle = 0.0

    def _look_up(self, scene: Scene) -> None:
        super()._look_up(scene)
        self.carrier = find(scene, "Werkstückträger").id
        self.trays = {part: find(scene, f"Tray {part}").id for part in GRIP}

    def _sequences(self) -> list[Task]:
        self.free = self.done = False
        return [self._robot(), self._shuttle()]

    def _positions(self) -> Sequence[float]:
        return [*self.q, self.shuttle]

    def _robot(self) -> Task:
        yield from self._joint_move(HOME)
        while True:
            self.plc.ctrl.bCycle = True
            housing = yield from self._pick(HOUSING)
            self.plc.ctrl.bCycle = False
            yield from self._wait(lambda: self.free)  # the carrier is empty and in its place
            yield from self._place(housing, HOUSING, self.carrier, 0.0)
            parts = {HOUSING: housing}
            for kind, (to, z) in MOUNTS.items():
                parts[kind] = yield from self._pick(kind)
                yield from self._place(parts[kind], kind, parts[to], z)
            self.free, self.done = False, True
            self.plc["MAIN.nProducts"] += 1

    def _pick(self, kind: str) -> Task:
        """Take the next part of this kind, the result is its number."""
        tray, (height, width) = self.trays[kind], GRIP[kind]
        yield from self._wait(lambda: self._state(tray, "nObject") > 0)
        part = int(self._state(tray, "nObject"))
        yield from self._take(part, height, width)
        return part

    def _place(self, part: int, kind: str, on: int, z: float) -> Task:
        yield from self._put(part, GRIP[kind][0], on, (0, 0, z))
        if kind in MOUNTS and not self._state(part, "bMountOk"):
            raise Problem(f"{kind} sitzt nicht richtig: {self._state(part, 'fMountDev'):.2f} mm daneben")

    def _shuttle(self) -> Task:
        yield from self._shuttle_to(0.0)
        while True:
            self.free = True
            yield from self._wait(lambda: self.done)
            self.done = False
            yield from self._shuttle_to(STROKE)
            yield from self._wait(lambda: self._state(self.carrier, "nCount") == 0)  # until the sink has it
            yield from self._shuttle_to(0.0)

    def _shuttle_to(self, target: float) -> Task:
        start, way = self.shuttle, target - self.shuttle
        steps = max(math.ceil(profile(abs(way), SHUTTLE_SPEED, SHUTTLE_ACC) / CYCLE), 1)
        for k in range(1, steps + 1):
            self.shuttle = start + smooth(k / steps) * way
            yield
