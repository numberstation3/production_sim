"""The demo cell: robot, linear axis and four trays assemble a small device.

Device: Gehäuse <- Platinenhalter <- Platine, Gehäuse <- Deckel. All parts have their
origin in the middle of their lower side.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable

from .. import demo, frames
from .. import solids as so
from ..editor import Editor
from ..model import AxisLink, Geometry, Magazine, Mount, Obj, Pose, Scene, Sensor
from ..project import Project, Workspace

NAME = "Demo-Zelle"
HOME = (0.0, 0.0, 90.0, 0.0, 90.0, 0.0)  # robot, gripper downwards
AXES = [f"Roboter A{k}" for k in range(1, 7)]  # names of the NC axes
SHUTTLE = "Linearachse"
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
    project = workspace.create(NAME)
    try:
        _build(project)
        _step_files(project)
    except BaseException:
        shutil.rmtree(project.folder)  # nothing is better than half a project
        raise
    return project


def _build(project: Project) -> None:
    """Every step uses the same functions as the browser."""
    ed = Editor(project)

    def body(key: str, bodies: Bodies) -> Geometry:
        asset = project.assets.add(so.asset(key, [(key, bodies)]), f"demo_{key}")
        return Geometry(type="mesh", asset=asset, node=1)

    def add(**fields) -> int:
        def action(scene: Scene) -> int:
            scene.objects.append(Obj(id=scene.next_id, **fields))
            scene.next_id += 1
            return scene.next_id - 1

        return ed.change(action)

    def nc(name: str) -> dict:
        return {"link": AxisLink(source="nc", name=name).model_dump()}

    table = ed.insert_template("table", {"x": 1500, "y": 1000, "height": 800})

    robot = ed.insert_template("robot", {}, table, Pose(y=130, u=-90))
    ids = ed.scene.get(robot).template.ids
    mcs, joints = ids[1], ids[2:]
    for joint, name, q in zip(joints, AXES, HOME, strict=True):
        ed.patch(joint, {"axis": {"value": q, **nc(name)}})

    grip = ed.insert_template("gripper", {"opening": OPENING, "stroke": 16, "speed": 160}, joints[-1], Pose())
    for finger in ed.scene.get(grip).template.ids[1:3]:
        # the PLC gives the width between the fingers, each finger moves half of it
        link = AxisLink(source="plc", name=GRIPPER).model_dump()
        ed.patch(finger, {"axis": {"scale": -0.5, "offset": OPENING / 2, "link": link}})

    linear = ed.insert_template("linear", {"stroke": STROKE}, table, Pose(x=-60, y=-270))
    carriage = ed.scene.get(linear).template.ids[1]
    ed.patch(carriage, {"axis": nc(SHUTTLE)})
    nest = body("carrier", carrier())
    add(name="Werkstückträger", parent=carriage, ref=mcs, pose=Pose(z=12), geometry=nest)

    def magazine(part: str, look: Callable[[], Bodies], size, n, pitch, at, pins=False) -> None:
        key = look.__name__
        (nx, ny), (dx, dy) = n, pitch
        x, y = at[0] - (nx - 1) * dx / 2, at[1] - (ny - 1) * dy / 2
        mount = None
        if part in MOUNTS:
            to, z = MOUNTS[part]
            mount = Mount(to=to, pose=Pose(z=z))
        m = Magazine(nx=nx, ny=ny, dx=dx, dy=dy, dz=0, pool=nx * ny + 2, delay=1.0, part_type=part)
        m.geometry, m.mount, m.part_pose = body(key, look()), mount, Pose(z=5.0 if pins else 0.0)
        plate = body(f"tray_{key}", tray(size, n, pitch, pins))
        add(name=f"Tray {part}", parent=table, ref=mcs, pose=Pose(x=x, y=y, z=8), geometry=plate, magazine=m)

    magazine(HOUSING, housing, (100, 64), (2, 2), (112, 92), (-420, 205))
    magazine(LID, lid, (100, 64), (2, 2), (112, 92), (-420, -20))
    magazine(HOLDER, holder, (84, 44), (2, 3), (96, 76), (400, 255))
    magazine(BOARD, board, (80, 46), (2, 3), (92, 78), (400, 10), pins=True)

    add(name="Ausgang", parent=table, pose=Pose(x=540, y=-270), geometry=body("tunnel", tunnel()))
    barrier = Sensor(type="beam", length=176, symbol=BARRIER)
    add(name="Lichtschranke", parent=table, pose=Pose(x=452, y=-358, z=108, u=90), sensor=barrier)
    sink = Sensor(type="zone", size=(20, 80, 50), types=[HOUSING], removes=True)
    add(name="Teilesenke", parent=table, pose=Pose(x=585, y=-270, z=118), sensor=sink)

    ed.patch_scene({"ads": {"enabled": True, "ip": demo.IP}})
    ed.change(lambda scene: setattr(scene, "demo", True))


def _step_files(project: Project) -> None:
    """The device as STEP files, to try the import."""
    folder = project.folder / "cad"
    folder.mkdir(exist_ok=True)
    parts = {HOUSING: (housing(), 0.0), HOLDER: (holder(), 2.0), BOARD: (board(), 18.0), LID: (lid(), 10.0)}
    device = [(name, bodies, frames.translation([0, 0, z])) for name, (bodies, z) in parts.items()]
    so.write_step(folder / "Geraet.step", "Gerät", device)
    so.write_step(folder / "Deckel.step", LID, device[-1:])
