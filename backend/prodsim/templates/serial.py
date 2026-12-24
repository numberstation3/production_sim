"""Arms with one axis after the other: six-axis robot, SCARA and their relatives (TF5112, TF5113)."""

from __future__ import annotations

import math

from .. import frames
from .. import solids as so
from . import parts as pt
from .base import extra, number
from .machine import WRIST, Machine, MachineParams, height, lin, rot, scaled

# ---------------------------------------------------------------------- six axes


class RobotParams(MachineParams):
    l1: float = number("Arm length L1", 270, "Achse 2 bis Achse 3 (Oberarm)", symbol="L1", gt=0)
    l2: float = number("Arm length L2", 295, "Achse 3 bis Achse 5 (Unterarm)", symbol="L2", gt=0)
    l3: float = number("Arm length L3", 80, "Achse 5 bis Flansch", symbol="L3", gt=0)
    d1: float = number("Arm offset D1", 75, "Achse 1 bis Achse 2 in X", symbol="D1")
    d2: float = number("Arm offset D2", 0, "Achse 1 bis Achse 4 in Y", symbol="D2")
    d3: float = number("Arm offset D3", 30, "Achse 3 bis Achse 5 quer zum Unterarm", symbol="D3")
    height: float = height(320)


def robot(p: RobotParams) -> Machine:
    """Six-axis robot, stretched upwards in its zero position. Axes Z, Y, Y, Z, Y, Z."""
    m = Machine("Roboter", p)
    above = "MCS"
    for name, axis, at in (
        ("A1", so.Z, (0, 0, 0)),
        ("A2", so.Y, (p.d1, 0, 0)),
        ("A3", so.Y, (0, 0, p.l1)),
        ("A4", so.Z, (-p.d3, p.d2, 0)),
        ("A5", so.Y, (0, 0, p.l2)),
        ("A6", so.Z, (0, 0, p.l3)),
    ):
        m.part(name, above, frames.translation(at), rot(axis, *(WRIST if name == "A6" else ())))
        above = name
    m.draw = lambda: _robot_body(p)

    m.sketch_at = (0, 0, 90, 0, 0, 0)
    m.view = (0.0, -1.0, 0.0)
    m.line("Roboter", (-120, 0, 0), (120, 0, 0), look="base")
    m.line("A1", (0, 0, -p.height), (0, 0, 0), (p.d1, 0, 0))
    m.line("A2", (0, 0, 0), (0, 0, p.l1))
    m.line("A3", (0, 0, 0), (-p.d3, 0, 0), (-p.d3, 0, p.l2))
    m.line("A5", (0, 0, 0), (0, 0, p.l3))
    m.line("A6", (-25, 0, 0), (25, 0, 0), look="plate")
    m.measure("Roboter", "Höhe", (0, 0, 0), (0, 0, p.height), (-90, 0, 0))
    m.measure("MCS", "D1", (0, 0, 0), (p.d1, 0, 0), (0, 0, -70))
    m.measure("A2", "L1", (0, 0, 0), (0, 0, p.l1), (90, 0, 0))
    m.measure("A3", "D3", (0, 0, 0), (-p.d3, 0, 0), (0, 0, -60))
    m.measure("A3", "L2", (0, 0, 0), (0, 0, p.l2), (-p.d3 - 60, 0, 0))
    m.measure("A5", "L3", (0, 0, 0), (0, 0, p.l3), (-60, 0, 0))
    return m


def _robot_body(p: RobotParams) -> dict[str, pt.Bodies]:
    s = min(max((p.l1 + p.l2) / 565, 0.2), 8.0)  # size of the joints
    gap = 1.5 * s
    r1, r2, r3, r4, r5 = 62 * s, 46 * s, 37 * s, 31 * s, 25 * s
    arm, wrist = 56 * s, 34 * s  # widths of the upper arm and of link 5
    r2 = min(r2, p.l1 * 0.42)
    r3 = min(r3, p.l1 * 0.40, p.l2 * 0.3)
    r5 = min(r5, p.l2 * 0.2)
    r4 = min(r4, r3)

    def fork(d: float, inner: float, wall: float, z: float = 0.0, x: float = 0.0) -> so.TopoDS_Shape:
        return so.bolt(d, inner + 2 * (gap + wall), (x, 0, z))

    def caps(d: float, width: float, z: float = 0.0, x: float = 0.0) -> so.TopoDS_Shape:
        return so.cut(so.bolt(d, width + 5 * s, (x, 0, z)), so.bolt(d + 1, width, (x, 0, z)))

    # base
    column = max(14 * s, 0.42 * p.height)
    base = so.fuse(so.plate(2.1 * r1, 2.1 * r1, 12 * s, 18 * s), so.cylinder(1.72 * r1, column))
    base = so.fillet(base, 7 * s, lambda e: not e.line and abs(e.middle[2] - 12 * s) < 0.01)
    holes = [so.cylinder(9 * s, 14 * s, (x * 0.84 * r1, y * 0.84 * r1, -1)) for x in (-1, 1) for y in (-1, 1)]
    base = so.cut(base, *holes)
    socket = so.box(18 * s, 40 * s, min(26 * s, column * 0.6), (-0.86 * r1, 0, 14 * s))

    # link 1: turntable and fork of axis 2
    wall = 17 * s
    width = arm + 2 * (gap + wall)
    low = -(p.height - column) + gap if p.height > column else -r2
    foot = min(low + 26 * s, -r2 * 0.9)
    left, right = min(-0.72 * r1, p.d1 - r2), max(0.5 * r1, p.d1 + r2)
    sides = [(left, foot), (right, foot), (p.d1 + r2, 0), (p.d1 - r2, 0)]
    link1 = so.fuse(so.prism(sides, width), fork(2 * r2, arm, wall, x=p.d1))
    if foot > low:
        link1 = so.fuse(link1, so.cylinder(1.72 * r1, foot - low, (0, 0, low)))
    link1 = so.fillet(link1, 5 * s, lambda e: abs(abs(e.middle[1]) - width / 2) < 0.01)
    room = so.box(4 * r2 + 4 * r1, arm + 2 * gap, 3 * r2, (p.d1, 0, -r2 - gap))
    link1 = so.cut(link1, room)
    ring = so.cylinder(1.74 * r1, 4 * s, (0, 0, low + 4 * s)) if foot > low + 10 * s else None

    # link 2: upper arm
    a, b = r2 - gap, r3 - gap
    link2 = so.fuse(
        so.prism([(-0.9 * a, 0), (0.9 * a, 0), (0.9 * b, p.l1), (-0.9 * b, p.l1)], arm),
        so.bolt(2 * a, arm),
        so.bolt(2 * b, arm, (0, 0, p.l1)),
    )
    link2 = so.fillet(link2, 6 * s, lambda e: abs(abs(e.middle[1]) - arm / 2) < 0.01)

    # link 3: elbow and start of the forearm
    wall = 13 * s
    width = arm + 2 * (gap + wall)
    top = r3 + max(16 * s, 0.12 * p.l2)
    end = max(top + 8 * s, 0.4 * p.l2)
    left, right = min(-p.d3 - r4, -r3), max(-p.d3 + r4, r3)
    elbow = so.fuse(
        so.prism([(-r3, 0), (r3, 0), (right, r3), (right, top), (left, top), (left, r3)], width),
        fork(2 * r3, arm, wall),
    )
    if abs(p.d2) > 1:
        elbow = so.fuse(elbow, so.box(1.8 * r4, abs(p.d2) + r4, top - r3 - gap, (-p.d3, p.d2 / 2, r3 + gap)))
    elbow = so.fuse(elbow, so.cylinder(2 * r4 + 6 * s, end - top + 4 * s, (-p.d3, p.d2, top - 4 * s)))
    elbow = so.fillet(elbow, 5 * s, lambda e: abs(abs(e.middle[1]) - width / 2) < 0.01)
    elbow = so.cut(elbow, so.box(6 * r3 + 2 * abs(p.d3), arm + 2 * gap, 3 * r3 + gap, (0, 0, -2 * r3)))

    # link 4: forearm and fork of axis 5
    wall = 9 * s
    width = wrist + 2 * (gap + wall)
    tube = max(p.l2 - 2.2 * r5, end + gap + 1)
    fore = so.fuse(
        so.cylinder(2 * r4 - 4 * s, tube - end - gap, (0, 0, end + gap)),
        so.box(2 * r5 * 0.98, width, p.l2 - tube + 4 * s, (0, 0, tube - 4 * s)),
        fork(2 * r5, wrist, wall, p.l2),
    )
    fore = so.fillet(fore, 3 * s, lambda e: abs(abs(e.middle[1]) - width / 2) < 0.01)
    fore = so.cut(fore, so.box(4 * r5, wrist + 2 * gap, 3 * r5, (0, 0, p.l2 - r5 - gap)))
    band = so.cylinder(2 * r4 - 3 * s, 5 * s, (0, 0, end + gap + 8 * s))

    # link 5 and flange
    disc = min(9 * s, 0.25 * p.l3)
    link5 = so.fuse(so.bolt(2 * (r5 - gap), wrist), so.cylinder(1.5 * r5, p.l3 - disc - gap / 2))
    link5 = so.fillet(link5, 2 * s, lambda e: abs(abs(e.middle[1]) - wrist / 2) < 0.01)
    flange = so.cylinder(1.6 * r5, disc, (0, 0, -disc))
    pitch = 1.1 * r5 / 2
    threads = [
        so.cylinder(4 * s, disc, (pitch * math.cos(w), pitch * math.sin(w), -disc / 2))
        for w in (math.radians(45 + 90 * k) for k in range(4))
    ]
    flange = so.cut(flange, *threads, so.cylinder(12 * s, disc, (0, 0, -disc / 2)))
    mark = so.box(3 * s, 3 * s, disc * 0.7, (0.8 * r5, 0, -disc * 0.85))

    w2, w3, w5 = arm + 2 * (gap + 17 * s), arm + 2 * (gap + 13 * s), wrist + 2 * (gap + 9 * s)
    return {
        "Roboter": [(base, so.BODY), (socket, so.DARK)],
        "A1": [
            (link1, so.BODY),
            (caps(1.3 * r2, w2, x=p.d1), so.DARK),
            *([(ring, so.ACCENT)] if ring else []),
        ],
        "A2": [(link2, so.BODY)],
        "A3": [(elbow, so.BODY), (caps(1.3 * r3, w3), so.DARK)],
        "A4": [(fore, so.BODY), (caps(1.2 * r5, w5, p.l2), so.DARK), (band, so.ACCENT)],
        "A5": [(link5, so.STEEL)],
        "A6": [(flange, so.DARK), (mark, so.ACCENT)],
    }


# ---------------------------------------------------------------------- SCARA


class ScaraParams(MachineParams):
    inner: float = number("Inner arm length", 225, "Achse M1 bis Achse M2", symbol="L1", gt=0)
    outer: float = number("Outer arm length", 175, "Achse M2 bis Achse M4", symbol="L2", gt=0)
    coupling: float = number("Gear coupling", 0, "Weg in Z je Grad von M4 (Kugelrollspindel)", "mm/°")
    turn: float = number(
        "Flange rotation A", 180, "Drehung des Flansches um X. 180 = Z zeigt nach unten", "°"
    )
    stroke: float = extra("Hub der Z-Achse", 150, "nur für Schieber und Spindel", gt=0)
    height: float = height(300)


def scara(p: ScaraParams) -> Machine:
    """Axes M1 and M2 swing about Z, M3 lifts, M4 turns the flange. Stretched along X at 0."""
    m = Machine("SCARA-Roboter", p)
    m.part("M1", axis=rot(so.Z, -140, 140))
    m.part("M2", "M1", frames.translation([p.inner, 0, 0]), rot(so.Z, -150, 150))
    m.part("M3", "M2", frames.translation([p.outer, 0, 0]), lin(so.Z, -p.stroke, 0), body=False)
    m.part("M4", "M3", axis=rot(so.Z, *WRIST))
    m.part("Flansch", "M4", frames.rotation(so.X, p.turn))
    if p.coupling:
        m.solve = lambda q: {"M4": frames.translation([0, 0, p.coupling * q[3]])}
    s = scaled(p.inner + p.outer, 400)
    r1, r2, r3 = 46 * s, 38 * s, 28 * s
    low, thick, high = 3 * s, 42 * s, 48 * s  # inner arm from low on, outer arm from high on
    top = high + 88 * s

    def draw() -> dict[str, pt.Bodies]:
        foot = so.plate(150 * s, 150 * s, 14 * s, 16 * s)
        column = so.cylinder(1.9 * r1, max(p.height, 15 * s))
        socket = so.box(26 * s, 50 * s, 30 * s, (-r1, 0, 18 * s))
        inner = pt.shifted(pt.upright(pt.arm(p.inner, r1, r2, thick)), z=low + thick / 2)
        outer = pt.shifted(pt.upright(pt.arm(p.outer, r2, r3, thick)), z=high + thick / 2)
        long = p.outer + r2 * 0.75 + r3 * 0.8
        hood = so.plate(
            long, 1.5 * r3, 34 * s, 12 * s, ((p.outer - 0.75 * r2 + 0.8 * r3) / 2, 0, high + thick)
        )
        hood = so.fillet(hood, 7 * s, lambda e: abs(e.middle[2] - high - thick - 34 * s) < 0.01)
        sleeve = so.cylinder(34 * s, top - high - thick - 34 * s, (p.outer, 0, high + thick + 34 * s))
        spindle = so.cylinder(17 * s, top + p.stroke - 6 * s, (0, 0, 6 * s))
        stop = so.cylinder(24 * s, 8 * s, (0, 0, top + p.stroke))
        bore = so.cylinder(20 * s, 2 * top, (p.outer, 0, 0))  # the spindle runs through the arm
        outer += [(hood, so.BODY), (sleeve, so.DARK)]
        return {
            m.name: [(so.fuse(foot, column), so.BODY), (socket, so.DARK)],
            "M1": inner,
            "M2": [(so.cut(shape, bore), color) for shape, color in outer],
            "M4": [(spindle, so.STEEL), (stop, so.DARK)],
            "Flansch": pt.flange(40 * s, 8 * s) if p.turn == 180 else [(so.cylinder(40 * s, 8 * s), so.DARK)],
        }

    m.draw = draw
    z = high + thick
    m.sketch_at = (0, 0, -0.55 * p.stroke, 0)
    m.line("MCS", (0, 0, -0.75 * p.inner), (0, 0, 0), look="base")
    m.line("MCS", (-50 * s, 0, -0.75 * p.inner), (50 * s, 0, -0.75 * p.inner), look="base")
    m.line("M1", (0, 0, 0), (p.inner, 0, 0), text="L1")
    m.line("M2", (0, 0, 0), (p.outer, 0, 0), text="L2")
    m.line("M3", (0, 0, 0), (0, 0, z + 0.55 * p.stroke), look="rod")
    m.line("Flansch", (-20 * s, 0, 0), (20 * s, 0, 0), look="plate")
    return m


# ---------------------------------------------------------------------- three joints in a plane


class ThreeJointParams(MachineParams):
    l1: float = number("Arm length L1", 250, "Achse M1 bis Achse M2", symbol="L1", gt=0)
    l2: float = number("Arm length L2", 200, "Achse M2 bis Achse M3", symbol="L2", gt=0)
    l3: float = number("Arm length L3", 90, "Achse M3 bis Flansch", symbol="L3", gt=0)
    c12: float = number("Gear coupling 1 to 2", 0, "Gelenk 2 = M2 + M1 · Faktor", "")
    c13: float = number("Gear coupling 1 to 3", 0, "Gelenk 3 = M3 + M1 · Faktor", "")
    c23: float = number("Gear coupling 2 to 3", 0, "Gelenk 3 = M3 + M2 · Faktor", "")
    height: float = height(200)


def three_joints(p: ThreeJointParams) -> Machine:
    """Three arms that swing in the plane XY, stretched along X at 0."""
    m = Machine("Dreigelenkarm", p)
    second, third = frames.translation([p.l1, 0, 0]), frames.translation([p.l2, 0, 0])
    m.part("M1", axis=rot(so.Z))
    m.part("M2", "M1", second, rot(so.Z))
    m.part("M3", "M2", third, rot(so.Z))
    m.part("Flansch", "M3", frames.translation([p.l3, 0, 0]))
    if p.c12 or p.c13 or p.c23:
        m.solve = lambda q: {
            "M2": second @ frames.rotation(so.Z, p.c12 * q[0]),
            "M3": third @ frames.rotation(so.Z, p.c13 * q[0] + p.c23 * q[1]),
        }
    s = scaled(p.l1 + p.l2 + p.l3, 540)
    t = 32 * s

    def draw() -> dict[str, pt.Bodies]:
        column = so.cylinder(88 * s, max(p.height - 0.6 * t, 13 * s))
        foot = so.plate(140 * s, 140 * s, 12 * s, 14 * s)
        l3 = max(p.l3 - 8 * s, 1.0)
        return {
            m.name: [(so.fuse(foot, column), so.BODY)],
            "M1": pt.upright(pt.arm(p.l1, 40 * s, 32 * s, t)),
            "M2": pt.shifted(pt.upright(pt.arm(p.l2, 32 * s, 26 * s, t)), z=1.1 * t),
            "M3": pt.upright(pt.arm(l3, 26 * s, 15 * s, t)),
            "Flansch": pt.placed(pt.flange(34 * s, 8 * s), frames.rotation(so.Y, 90)),
        }

    m.draw = draw
    m.sketch_at = (-30, 70, -80)
    m.line("MCS", (0, 0, -0.5 * p.l1), (0, 0, 0), look="base")
    m.line("M1", (0, 0, 0), (p.l1, 0, 0), text="L1")
    m.line("M2", (0, 0, 0), (p.l2, 0, 0), text="L2")
    m.line("M3", (0, 0, 0), (p.l3, 0, 0), text="L3")
    m.line("Flansch", (0, -18 * s, 0), (0, 18 * s, 0), look="plate")
    m.view = (0.2, -1.0, 1.1)
    return m


# ---------------------------------------------------------------------- swivel arm on a linear axis


class SwivelParams(MachineParams):
    arm: float = number("Arm length", 250, "Schwenkachse M2 bis Drehachse M4", symbol="L", gt=0)
    travel: float = extra("Hub M1", 600, "Verfahrweg der Linearachse", gt=0)
    low: float = extra("M3 von", 60, "tiefste Stellung der Hubachse")
    high: float = extra("M3 bis", 360, "höchste Stellung der Hubachse")
    height: float = height(180)


def swivel(p: SwivelParams) -> Machine:
    """Carriage along X (M1), swivel column (M2), lift (M3), wrist (M4). The arm points to X at 0."""
    if p.high <= p.low:
        raise ValueError("„M3 bis“ muss größer sein als „M3 von“")
    m = Machine("Schwenkarm", p)
    m.part("M1", axis=lin(so.X, 0, p.travel))
    m.part("M2", "M1", axis=rot(so.Z))
    m.part("M3", "M2", axis=lin(so.Z, p.low, p.high, p.low))
    m.part("M4", "M3", frames.translation([p.arm, 0, 0]), rot(so.Z, *WRIST))
    m.part("Flansch", "M4")
    s = scaled(p.arm, 250)
    disc, w = min(150 * s, 1.5 * p.arm), 52 * s
    lift = 60 * s  # height of the arm above the flange

    def draw() -> dict[str, pt.Bodies]:
        plate = 18 * s  # thickness of the carriage
        deck = p.height - 22 * s - plate  # its lower side
        wide = max(min(0.8 * disc, deck / 1.15), 10 * s)  # of the guide
        guide = pt.placed(pt.rail(p.travel + 1.5 * disc, wide), frames.rotation(so.Y, 90))
        base = pt.shifted(guide, x=-0.75 * disc, z=deck - 0.53 * wide)
        legs = deck - 1.1 * wide
        if legs > 5 * s:
            ends = (-0.5 * disc, p.travel + 0.5 * disc)
            base += [(so.box(0.4 * disc, wide, legs, (x, 0, 0)), so.DARK) for x in ends]
        slide = so.plate(1.35 * disc, 1.15 * disc, plate, 10 * s, (0, 0, -22 * s - plate))
        table = so.cylinder(disc, 18 * s, (0, 0, -20 * s))
        long = p.high + lift + 50 * s
        column = pt.shifted(pt.placed(pt.rail(long, w), frames.rotation(so.Z, 180)), x=-0.3 * w, z=0.25 * w)
        reach = p.arm - 0.25 * w
        beam = so.cylinder(30 * s, reach, (0.25 * w, 0, lift), so.X)
        block = pt.shifted(
            pt.placed(pt.carriage(w, 70 * s, 20 * s), frames.rotation(so.Z, 180)), 0.25 * w, 0, lift
        )
        wrist = so.cylinder(46 * s, 50 * s, (p.arm, 0, lift - 25 * s))
        return {
            m.name: base,
            "M1": [(slide, so.BODY)],
            "M2": [(table, so.DARK), *column],
            "M3": [*block, (beam, so.STEEL), (wrist, so.BODY)],
            "M4": [(so.cylinder(20 * s, lift - 8 * s, (0, 0, 8 * s)), so.STEEL)],
            "Flansch": [(so.cylinder(40 * s, 8 * s), so.DARK)],
        }

    m.draw = draw
    m.sketch_at = (0.35 * p.travel, 0, 0.8 * p.high, 0)
    m.line("MCS", (-0.1 * p.travel, 0, 0), (p.travel, 0, 0), look="base")
    m.line("M1", (0, 0, 0), (0, 0, p.high), look="base")
    m.line("M3", (0, 0, 0), (p.arm, 0, 0), text="L")
    m.line("M4", (0, 0, 0), (0, 0, -0.5 * lift), look="rod")
    m.line("Flansch", (-20 * s, 0, -0.5 * lift), (20 * s, 0, -0.5 * lift), look="plate")
    return m


# ---------------------------------------------------------------------- five axes


class FiveAxisParams(MachineParams):
    d4: float = number("Handle D4", 220, "Achse M4 (Anlagefläche) bis Achse M5 in X", symbol="D4", gt=0)
    o4: float = number("Offset 4", 50, "Achse M4 bis TCP in Y", symbol="O4")
    o5: float = number("Offset 5", 30, "Achse M5 bis TCP in X", symbol="O5")
    o6: float = number("Offset 6", 60, "Achse M4 bis Achse M5 in Z", symbol="O6")
    x: float = extra("Hub X (M1)", 400, gt=0)
    y: float = extra("Hub Y (M2)", 300, gt=0)
    z: float = extra("Hub Z (M3)", 250, gt=0)
    height: float = height(260)


def _five_axes(name: str, p: FiveAxisParams, sign: int) -> Machine:
    """Portal with a swivel head. sign: positive direction of M4 about X and of M5 about Y."""
    m = Machine(name, p)
    m.part("M1", axis=lin(so.X, 0, p.x))
    m.part("M2", "M1", axis=lin(so.Y, 0, p.y))
    m.part("M3", "M2", axis=lin(so.Z, 0, p.z))
    m.part("M4", "M3", axis=rot((sign, 0, 0)))
    m.part("M5", "M4", frames.translation([p.d4, 0, p.o6]), rot((0, sign, 0), -120, 120))
    m.part("Flansch", "M5", frames.translation([p.o5, p.o4, 0]) @ frames.rotation(so.X, 180))
    s = scaled(p.d4 + p.height, 480)
    back, w, plate = 110 * s, 90 * s, 22 * s  # column behind the origin, its width, plates of the slides
    side = p.o4 - 62 * s  # the arm passes beside the head

    def draw() -> dict[str, pt.Bodies]:
        floor = -p.height
        x0, x1 = -back - 90 * s, p.x + 30 * s
        y0, y1 = -90 * s, p.y + 90 * s
        table = so.box(x1 - x0, y1 - y0, 40 * s, ((x0 + x1) / 2, (y0 + y1) / 2, 0))
        tracks = [
            (so.box(x1 - x0, 26 * s, 14 * s, ((x0 + x1) / 2, y, 40 * s)), so.STEEL)
            for y in (y0 + 45 * s, y1 - 45 * s)
        ]
        level = floor + 56 * s
        cross = so.box(150 * s, y1 - y0, plate, (-back, (y0 + y1) / 2, level))
        rails = [
            (so.box(22 * s, y1 - y0, 14 * s, (-back + k * 50 * s, (y0 + y1) / 2, level + plate)), so.STEEL)
            for k in (-1, 1)
        ]
        level += plate + 16 * s
        foot = so.plate(150 * s, 150 * s, plate, 10 * s, (-back, 0, level))
        long = p.z - level - plate + 70 * s
        column = pt.placed(pt.rail(long, w), frames.rotation(so.Z, 180))
        column = pt.shifted(column, x=-back, z=level + plate + 0.2 * w)
        front = -back + 0.52 * w
        block = pt.shifted(pt.placed(pt.carriage(w, 120 * s, 18 * s), frames.rotation(so.Z, 180)), x=front)
        drive = so.cylinder(80 * s, -front - 20 * s, (front + 18 * s, 0, 0), so.X)
        elbow = (0.42 * p.d4, side, p.o6)
        neck = [
            (so.cylinder(70 * s, 16 * s, (0, 0, 0), so.X), so.DARK),
            pt.beam((8 * s, 0, 0), elbow, 34 * s, so.BODY),
            (so.sphere(46 * s, elbow), so.BODY),
            pt.beam(elbow, (p.d4, side, p.o6), 34 * s, so.BODY),
            (so.bolt(58 * s, 36 * s, (p.d4, side, p.o6)), so.BODY),
        ]
        head = [
            (so.cylinder(40 * s, 30 * s, (0, side + 14 * s, 0), so.Y), so.DARK),
            (so.plate(abs(p.o5) + 40 * s, 40 * s, 40 * s, 6 * s, (p.o5 / 2, p.o4, 8 * s)), so.BODY),
            (
                so.box(
                    34 * s, max(p.o4 - side - 30 * s, 1.0), 30 * s, (0, (side + p.o4) / 2 + 15 * s, -9 * s)
                ),
                so.BODY,
            ),
            (so.cylinder(34 * s, 8 * s, (p.o5, p.o4, 0)), so.STEEL),
        ]
        return {
            name: [(table, so.ALU), *tracks],
            "M1": [(cross, so.BODY), *rails],
            "M2": [(foot, so.BODY), *column],
            "M3": [*block, (drive, so.BODY)],
            "M4": neck,
            "M5": head,
            "Flansch": pt.flange(34 * s, 6 * s),
        }

    m.draw = draw
    m.line("M2", (-back, 0, -0.6 * p.height), (-back, 0, 0.6 * p.z), look="base")
    m.line("MCS", (-back - 60 * s, 0, -0.6 * p.height), (0.7 * p.d4, 0, -0.6 * p.height), look="base")
    m.line("M1", (-back, -70 * s, -0.6 * p.height), (-back, 70 * s, -0.6 * p.height), look="base")
    m.line("M3", (-back, 0, 0), (0, 0, 0), look="base")
    m.tag("M1", (0, 0, -0.6 * p.height))
    m.tag("M2", (-back, 30 * s, -0.6 * p.height))
    m.tag("M3", (-back, 0, 0.1 * p.z))
    m.line("M4", (0, 0, 0), (0, 0, p.o6), (p.d4, 0, p.o6))
    m.line("M5", (0, 0, 0), (0, p.o4, 0), (p.o5, p.o4, 0))
    m.line("M5", (p.o5, p.o4, 0), (p.o5, p.o4, -35 * s), look="plate")
    m.measure("M4", "D4", (0, 0, 0), (p.d4, 0, 0), (0, 0, -30 * s))
    m.measure("M4", "O6", (0, 0, 0), (0, 0, p.o6), (-26 * s, 0, 0))
    m.measure("M5", "O4", (0, 0, 0), (0, p.o4, 0), (0, 0, 40 * s))
    m.measure("M5", "O5", (0, p.o4, 0), (p.o5, p.o4, 0), (0, 0, 40 * s))
    return m


def five_axes_2(p: FiveAxisParams) -> Machine:
    return _five_axes("5-Achs-Portal XYZab", p, -1)


def five_axes_3(p: FiveAxisParams) -> Machine:
    return _five_axes("5-Achs-Portal XYZAB", p, 1)
