"""Example "Links nach rechts": a robot, two cameras and six parts.

The parts lie anyhow on the left. The robot takes one after the other and sets it down
in its place on the right, then all of them go back to the left. One camera looks at
the left side from above, the other one moves with the gripper. All parts are 40 mm
wide where they are gripped and have their origin in the middle of their lower side.
"""

from __future__ import annotations

from typing import ClassVar

from .. import solids as so
from ..model import Mount, Pose, Scene
from ..project import Project, Workspace
from . import build
from .build import Builder
from .cell import DARK, LIGHT, STEEL, TRAY, Bodies, Pair
from .program import HOME, Program, Task, find

NAME = "Links nach rechts"
GRIPPER = "MAIN.bGripper"  # TRUE = closed
RIGHT = "Ablage rechts"
PITCH = (90.0, 70.0)  # distance of the places on the right in mm
GRIP = 14.0  # height of the gripper centre above the lower side of a part in mm
PAUSE = 3.0  # seconds until the parts go back to the left

# kind of the part and where it lies on the left: x, y, angle. The order is the one of the places on the
# right, two in a row
PARTS = {
    "Netzteil 1": (-402, 22, 20),
    "Netzteil 2": (-292, -72, 105),
    "Relais 1": (-298, 32, -35),
    "Relais 2": (-396, -172, 15),
    "Drehgeber 1": (-398, -76, 150),
    "Drehgeber 2": (-300, -176, -60),
}


def place(k: int) -> tuple[float, float, float]:
    """Place on the right of part k = 0..5, seen from the origin of the tray."""
    return (k % 2 * PITCH[0], k // 2 * PITCH[1], 0.0)


# ---------------------------------------------------------------------- bodies


def supply() -> Bodies:
    """Power supply with terminals at one end."""
    case = so.fillet(so.plate(70, 40, 28, 3), 1.2, lambda e: abs(e.middle[2] - 28) < 0.01)
    step = so.box(14, 42, 14, (30, 0, 17))
    vents = [so.box(2.4, 24, 2, (x, 0, 26.5)) for x in (-27, -22, -17, -12)]
    screws = [so.cylinder(4.6, 1, (29, y, 25)) for y in (-12, -4, 4, 12)]
    return [
        (so.cut(case, step, *vents), DARK),
        (so.box(11, 34, 8, (29, 0, 17)), "#1c7c47"),
        (so.plate(18, 26, 0.3, 1.5, (6, 0, 28)), LIGHT),
        *((s, STEEL) for s in screws),
    ]


def relay() -> Bodies:
    hood = so.fillet(so.plate(40, 40, 28, 3, (0, 0, 6)), 1.5, lambda e: abs(e.middle[2] - 34) < 0.01)
    return [
        (so.plate(37, 37, 6, 2), DARK),
        (hood, "#2f6db0"),
        (so.plate(28, 14, 0.3, 1.5, (0, 7, 34)), LIGHT),
        (so.cylinder(5, 0.6, (-11, -10, 33.9)), "#f2b134"),
    ]


def encoder() -> Bodies:
    """Rotary encoder with the outlet of its cable along X."""
    case = so.fillet(so.cylinder(40, 26), 1.5, lambda e: abs(e.middle[2] - 26) < 0.01)
    return [
        (case, "#d9dee2"),
        (so.cylinder(22, 3, (0, 0, 26)), DARK),
        (so.cylinder(8, 13, (0, 0, 26)), STEEL),
        (so.cylinder(9, 9, (19, 0, 13), so.X), DARK),
    ]


KINDS = {"Netzteil": supply, "Relais": relay, "Drehgeber": encoder}


def tray() -> Bodies:
    """Six places that fit to the parts, the origin is in the first one."""
    dx, dy = PITCH
    plate = so.plate(dx + 92, 2 * dy + 62, 10, 8, (dx / 2, dy, -8))
    for x in (0, dx):
        nests = (
            so.plate(71, 41, 4, 3.5, (x, 0, 0)),
            so.plate(41, 41, 4, 3.5, (x, dy, 0)),
            so.cylinder(41, 4, (x, 2 * dy, 0)),
        )
        plate = so.cut(plate, *nests)
    return [(plate, TRAY)]


def stand(reach: float, height: float) -> Bodies:
    """Column with an arm along -Y that holds a camera at its end."""
    foot = so.plate(120, 90, 10, 6)
    column = so.box(30, 30, height, (0, 0, 0))
    arm = so.box(30, reach, 30, (0, -reach / 2, height - 30))
    return [(foot, DARK), (so.fuse(column, arm), so.ALU)]


# ---------------------------------------------------------------------- project


def create(workspace: Workspace) -> Project:
    return build.create(workspace, NAME, "umsetzen", _build)


def _build(b: Builder) -> None:
    table = b.ed.insert_template("table", {"x": 1300, "y": 900, "height": 800})
    mcs, flange = b.robot(table, Pose(y=130, u=-90))
    b.gripper(flange, {"opening": 56, "stroke": 8, "speed": 80}, GRIPPER)

    def fixture(name: str, bodies: Bodies, key: str, at: Pair, z: float = 0.0) -> None:
        pose = Pose(x=at[0], y=at[1], z=z)
        b.add(name=name, parent=table, ref=mcs, pose=pose, geometry=b.body(key, bodies))

    fixture("Ablage links", [(so.plate(230, 330, 8, 8), TRAY)], "left", (-345, -72))
    fixture(RIGHT, tray(), "tray", (300, -140), 8)
    looks = {kind: b.body(look.__name__, look()) for kind, look in KINDS.items()}
    for k, (name, (x, y, u)) in enumerate(PARTS.items()):
        to = place(k)
        b.add(
            name=name,
            parent=table,
            ref=mcs,
            pose=Pose(x=x, y=y, z=8, u=u),
            geometry=looks[name[:-2]],
            mount=Mount(to=RIGHT, pose=Pose(x=to[0], y=to[1])),
        )

    fixture("Kamerahalter", stand(370, 720), "stand", (-345, 298))
    lens = {"focal": 6, "distance": 600}
    above = b.ed.insert_template("camera", lens, table, Pose(x=-345, y=-72, z=608, w=180))
    b.ed.patch(above, {"name": "Kamera oben", "ref": mcs})
    # beside the flange and turned towards the tip of the gripper, whose shadow needs a light
    moving = b.ed.insert_template("camera", {**lens, "distance": 130}, flange, Pose(x=70, z=5, u=-90, w=30))
    b.ed.patch(moving, {"name": "Kamera am Greifer", "ref": mcs, "camera": {"light": 0.5}})


# ---------------------------------------------------------------------- sequence


class Transfer(Program):
    FINGERS, OPEN = GRIPPER, False
    SYMBOLS: ClassVar = {GRIPPER: "BOOL"}

    def _look_up(self, scene: Scene) -> None:
        super()._look_up(scene)
        self.right = find(scene, RIGHT).id
        self.parts = [find(scene, name).id for name in PARTS]

    def _sequences(self) -> list[Task]:
        return [self._robot()]

    def _robot(self) -> Task:
        while True:
            yield from self._joint_move(HOME)
            for k, part in enumerate(self.parts):
                self.plc.ctrl.bCycle = True
                yield from self._take(part, GRIP, True)
                self.plc.ctrl.bCycle = False
                yield from self._put(part, GRIP, self.right, place(k))
            yield from self._joint_move(HOME)
            yield from self._pause(PAUSE)
            self._clear_commands()  # all parts back to the left
            self.plc.ctrl.bReset = True
            yield from self._answer()
            self.plc.ctrl.bReset = False
