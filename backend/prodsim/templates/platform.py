"""Machines that stand on electric cylinders (TF5112, TF5113)."""

from __future__ import annotations

import math

import numpy as np

from .. import frames
from .. import solids as so
from ..frames import Mat
from . import parts as pt
from .base import extra, number
from .machine import Machine, MachineParams, Values, height, lin, ring, scaled
from .mechanics import Vec, aim, newton, polar

UP = np.array([0.0, 1.0, 0.0])


def _cylinder(m: Machine, k: int, low: float, high: float, value: float) -> None:
    """Electric cylinder of motor k. The axis value is its whole length from joint to joint."""
    m.part(f"Zylinder {k}")
    m.part(f"M{k}", f"Zylinder {k}", axis=lin(so.Z, low, high, value))


def _cylinder_bodies(high: float, d: float) -> tuple[pt.Bodies, pt.Bodies]:
    """Housing and rod that just reach into each other at the greatest length."""
    half = high / 2 + 0.4 * d
    return pt.barrel(half, d), pt.piston(half, d)


# ---------------------------------------------------------------------- Stewart platform


class StewartParams(MachineParams):
    offset: float = number(
        "Flange translation Z", 20, "Gelenke oben bis Oberfläche der Plattform", symbol="FZ"
    )
    lower: float = number("Lower radius", 250, "Mitte bis Gelenke der unteren Plattform", symbol="Ru", gt=0)
    upper: float = number("Upper radius", 160, "Mitte bis Gelenke der oberen Plattform", symbol="Ro", gt=0)
    alpha_low: float = number(
        "Lower angle", 30, "zwischen Gelenk 1 und 2 der unteren Plattform", "°", "αu", gt=0, lt=120
    )
    alpha_up: float = number(
        "Upper angle", 90, "zwischen Gelenk 1 und 2 der oberen Plattform", "°", "αo", gt=0, lt=120
    )
    low: float = extra("Zylinder eingefahren", 340, "kürzeste Länge von Gelenk zu Gelenk", gt=0)
    high: float = extra("Zylinder ausgefahren", 560, "größte Länge von Gelenk zu Gelenk", gt=0)
    height: float = height(40)


def _hexagon(radius: float, alpha: float) -> np.ndarray:
    """Joints 1 to 6: pairs around 0, 120 and 240 degrees with the angle alpha between them."""
    return np.array([polar(phi + side * alpha / 2, radius) for phi in ring(3) for side in (-1, 1)])


def stewart(p: StewartParams) -> Machine:
    """Six cylinders move a platform in all six directions."""
    if p.high <= p.low:
        raise ValueError("„Zylinder ausgefahren“ muss größer sein als „eingefahren“")
    m = Machine("Stewart-Plattform", p)
    below, above = _hexagon(p.lower, p.alpha_low), _hexagon(p.upper, p.alpha_up)
    s = scaled(p.lower + p.high, 800)
    middle = (p.low + p.high) / 2
    if middle <= np.linalg.norm(above - below, axis=1).max():
        raise ValueError("Die Zylinder sind zu kurz für die beiden Radien")
    for k in range(1, 7):
        _cylinder(m, k, p.low, p.high, middle)
    m.part("Flansch")
    size = p.upper  # turns count as ways at this radius, so all unknowns are in mm

    def placed(x: Vec) -> Mat:
        u, v, w = np.degrees(x[3:] / size)
        return frames.pose_to_mat(x[0], x[1], x[2], u, v, w)

    def joints(x: Vec) -> np.ndarray:
        t = placed(x)
        return above @ t[:3, :3].T + t[:3, 3]

    def solve(q: Values) -> dict[str, Mat]:
        wanted = np.array(q, dtype=float)
        away = np.linalg.norm(above - below, axis=1)
        rise = math.sqrt(max(float((wanted**2 - away**2).mean()), (0.1 * p.lower) ** 2))
        x = newton(
            lambda x: np.linalg.norm(joints(x) - below, axis=1) - wanted,
            np.array([0.0, 0.0, rise, 0.0, 0.0, 0.0]),
        )
        result = {
            f"Zylinder {k}": aim(a, b, UP) for k, (a, b) in enumerate(zip(below, joints(x), strict=True), 1)
        }
        return result | {"Flansch": placed(x) @ frames.translation([0, 0, p.offset])}

    def draw() -> dict[str, pt.Bodies]:
        d = 34 * s

        def plate(corners: np.ndarray, t: float, z: float) -> so.TopoDS_Shape:
            grown = [c * (1 + 34 * s / np.linalg.norm(c)) for c in corners]
            shape = so.moved(so.prism([(x, -y) for x, y, _ in grown], t), frames.rotation(so.X, 90))
            shape = so.moved(shape, frames.translation([0, 0, z + t / 2]))
            return so.fillet(shape, 14 * s, lambda e: abs(e.direction[2]) > 0.99)

        t = 14 * s
        base = [(plate(below, t, 0), so.BODY)]
        base += [(so.cylinder(1.3 * d, max(p.height - t, 1.0), (x, y, t)), so.DARK) for x, y, _ in below]
        thick = max(p.offset - 0.3 * d, 6 * s)
        top = [(plate(above, thick, -thick), so.BODY)]
        gap = max(p.offset - thick, 1.0)
        top += [(so.cylinder(1.1 * d, gap, (x, y, -p.offset)), so.DARK) for x, y, _ in above]
        top.append((so.box(30 * s, 8 * s, 1 * s, (0.7 * p.upper, 0, 0)), so.ACCENT))
        barrel, piston = _cylinder_bodies(p.high, d)
        result = {m.name: base, "Flansch": top}
        for k in range(1, 7):
            result[f"Zylinder {k}"], result[f"M{k}"] = barrel, piston
        return result

    m.solve, m.draw = solve, draw
    m.line("MCS", *below, below[0], look="base")
    lifted = above - [0, 0, p.offset]
    m.line("Flansch", *lifted, lifted[0], look="plate")
    for k in range(1, 7):
        m.line(f"Zylinder {k}", (0, 0, 0), (0, 0, middle), look="rod")
        m.tag(f"M{k}", (0, 0, -0.35 * middle))
    m.measure("MCS", "Ru", (0, 0, 0), below[0])
    m.measure("Flansch", "Ro", (0, 0, -p.offset), lifted[0])
    return m


# ---------------------------------------------------------------------- swivel pillar


class PillarParams(MachineParams):
    x1: float = number("Hook 1 X-shift", -350, "Fußpunkt von Zylinder 1", symbol="X1")
    y1: float = number("Hook 1 Y-shift", 0, "Fußpunkt von Zylinder 1", symbol="Y1")
    z1: float = number("Hook 1 Z-shift", 0, "Fußpunkt von Zylinder 1", symbol="Z1")
    x2: float = number("Hook 2 X-shift", 0, "Fußpunkt von Zylinder 2", symbol="X2")
    y2: float = number("Hook 2 Y-shift", 350, "Fußpunkt von Zylinder 2", symbol="Y2")
    z2: float = number("Hook 2 Z-shift", 0, "Fußpunkt von Zylinder 2", symbol="Z2")
    xc: float = number("Hook Center X-shift", 0, "Fußpunkt der Säule", symbol="XC")
    yc: float = number("Hook Center Y-shift", 0, "Fußpunkt der Säule", symbol="YC")
    zc: float = number("Hook Center Z-shift", 60, "Fußpunkt der Säule", symbol="ZC")
    dx1: float = number("X1 offset", -45, "Säulenmitte bis Gelenk von Zylinder 1 in X")
    dy1: float = number("Y1 offset", 0, "Säulenmitte bis Gelenk von Zylinder 1 in Y")
    dx2: float = number("X2 offset", 0, "Säulenmitte bis Gelenk von Zylinder 2 in X")
    dy2: float = number("Y2 offset", 45, "Säulenmitte bis Gelenk von Zylinder 2 in Y")
    dz: float = number(
        "Z offset", 320, "Fußpunkt der Säule bis zu den Gelenken der Zylinder", symbol="Z", gt=0
    )
    xr: float = number("X rail offset", 60, "Spitze der Säule bis TCP in X")
    yr: float = number("Y rail offset", 0, "Spitze der Säule bis TCP in Y")
    zr: float = number("Z rail offset", 0, "Spitze der Säule bis TCP in Z")
    height: float = height(60)


def pillar(p: PillarParams) -> Machine:
    """Telescopic pillar (M3) on a joint, two cylinders tilt it. All axis values are whole lengths."""
    m = Machine("Schwenksäule", p)
    feet = [np.array([p.x1, p.y1, p.z1]), np.array([p.x2, p.y2, p.z2])]
    center = np.array([p.xc, p.yc, p.zc])
    ears = [np.array([p.dx1, p.dy1, p.dz]), np.array([p.dx2, p.dy2, p.dz])]
    straight = [float(np.linalg.norm(center + e - f)) for e, f in zip(ears, feet, strict=True)]
    if min(straight) < 1 or max(abs(p.dx1) + abs(p.dy1), abs(p.dx2) + abs(p.dy2)) < 1e-9:
        raise ValueError("Die Gelenke der Zylinder an der Säule dürfen nicht auf ihrer Mittelachse liegen")
    s = scaled(p.dz, 320)
    m.part("Säule")
    for k, length in enumerate(straight, 1):
        _cylinder(m, k, 0.72 * length, 1.3 * length, length)
    m.part("M3", "Säule", axis=lin(so.Z, 1.2 * p.dz, 2.1 * p.dz, 1.6 * p.dz))
    m.part("Flansch", "M3", frames.translation([p.xr, p.yr, p.zr]))

    def tilted(x: Vec) -> Mat:
        """x: ways of the pillar at the height of the joints, first about X, then about Y."""
        a, b = np.degrees(x / p.dz)
        return frames.rotation(so.X, a) @ frames.rotation(so.Y, b)

    def solve(q: Values) -> dict[str, Mat]:
        def ends(x: Vec) -> list[Vec]:
            r = tilted(x)[:3, :3]
            return [center + r @ e for e in ears]

        x = newton(
            lambda x: np.array([math.dist(e, f) - v for e, f, v in zip(ends(x), feet, q, strict=False)]),
            np.zeros(2),
        )
        result = {
            f"Zylinder {k}": aim(f, e, UP) for k, (f, e) in enumerate(zip(feet, ends(x), strict=True), 1)
        }
        return result | {"Säule": frames.translation(center) @ tilted(x)}

    def draw() -> dict[str, pt.Bodies]:
        d = 36 * s
        floor = -p.height
        plate = 14 * s
        base: pt.Bodies = []
        for x, y, z in (*feet, center):
            base.append(
                (so.plate(80 * s, 80 * s, max(z - floor - 0.3 * d, plate), 12 * s, (x, y, 0)), so.DARK)
            )
        for f in feet:
            a, b = (float(f[0]), float(f[1]), plate / 2), (p.xc, p.yc, plate / 2)
            base.append(pt.beam(a, b, plate, so.BODY))
            length = math.dist(a, b)
            strip = so.box(length, 90 * s, plate, (length / 2, 0, -plate / 2))
            turn = frames.rotation(so.Z, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
            base.append((so.moved(strip, frames.translation(a) @ turn), so.BODY))
        high = 2.1 * p.dz
        tube = high / 2 + 0.4 * d
        column = [
            (so.sphere(1.5 * d), so.STEEL),
            (so.cylinder(1.5 * d, tube - 0.6 * d, (0, 0, 0.6 * d)), so.ALU),
            (so.cylinder(1.9 * d, 0.7 * d, (0, 0, p.dz - 0.35 * d)), so.DARK),
        ]
        for e in ears:
            column.append(pt.beam((0, 0, p.dz), tuple(e), 0.5 * d, so.DARK))
            column.append((so.sphere(0.8 * d, tuple(e)), so.DARK))
        tip = [(so.cylinder(1.0 * d, tube, (0, 0, -tube)), so.STEEL)]
        reach = math.hypot(p.xr, p.yr, p.zr)
        if reach > 1:
            tip.append(pt.beam((0, 0, 0), (p.xr, p.yr, p.zr), 0.6 * d, so.BODY))
        lengths = [1.3 * v for v in straight]
        result = {
            m.name: base,
            "Säule": column,
            "M3": tip,
            "Flansch": [(so.cylinder(44 * s, 8 * s, (0, 0, -4 * s)), so.DARK)],
        }
        for k, length in enumerate(lengths, 1):
            result[f"Zylinder {k}"], result[f"M{k}"] = _cylinder_bodies(length, d)
        return result

    m.solve, m.draw = solve, draw
    for k, (f, length) in enumerate(zip(feet, straight, strict=True), 1):
        m.line("MCS", f, center, look="base")
        m.line(f"Zylinder {k}", (0, 0, 0), (0, 0, length), look="rod")
        m.line("Säule", (0, 0, p.dz), ears[k - 1], look="plate")
        m.tag(f"M{k}", (0, 0, -0.45 * length))
    m.line("Säule", (0, 0, 0), (0, 0, 1.6 * p.dz))
    m.line("M3", (0, 0, 0), (p.xr, p.yr, p.zr), look="plate")
    m.tag("M3", (0, 0, -0.35 * p.dz))
    m.measure("Säule", "Z", (0, 0, 0), (0, 0, p.dz), (0, -60 * s, 0))
    return m
