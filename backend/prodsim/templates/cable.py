"""Platforms that hang on ropes (TF5112)."""

from __future__ import annotations

import math

import numpy as np

from .. import frames
from .. import solids as so
from ..frames import Mat
from ..model import Geometry
from . import parts as pt
from .base import number
from .machine import Machine, MachineParams, Values, height, lin, scaled
from .mechanics import Unreachable, Vec, aim, basis, cross, newton, polar, three_spheres, two_circles, unit

AWAY = np.array([1.0, 0.0, 0.0])  # where Y of a rope points to, no matter as long as it is not along the rope


def _rope(m: Machine, k: int, d: float, low: float, high: float, length: float) -> None:
    """Rope of motor k: a pulley that follows it, the axis moves along it to its end at the platform."""
    m.part(f"Rolle {k}")
    m.part(f"M{k}", f"Rolle {k}", axis=lin(so.Z, low, high, length), body=_line(d))


def _line(d: float) -> Geometry:
    """A rope is drawn from the origin of its object to the origin of the parent."""
    return Geometry(type="rope", size=(d, d, d), color=so.DARK)


def _winch(s: float) -> pt.Bodies:
    """Drum about Y, its rope leaves it at the origin."""
    return [
        (so.bolt(30 * s, 44 * s, (0, 0, 24 * s)), so.STEEL),
        (so.bolt(40 * s, 5 * s, (0, 22 * s, 24 * s)), so.ACCENT),
        (so.bolt(40 * s, 5 * s, (0, -22 * s, 24 * s)), so.ACCENT),
        (so.box(46 * s, 60 * s, 8 * s, (0, 0, 46 * s)), so.DARK),
    ]


def _mast(at: Vec, center: Vec, s: float) -> pt.Bodies:
    """Post behind a hook that carries its winch. at: hook, all seen from the base."""
    w = 40 * s
    out = np.array([at[0] - center[0], at[1] - center[1], 0.0])
    out = out / np.linalg.norm(out) if np.linalg.norm(out) > 1 else AWAY
    post = at + 70 * s * out
    top = at[2] + 54 * s
    turned = frames.translation(at) @ frames.rotation(so.Z, math.degrees(math.atan2(out[1], out[0])))
    result = pt.placed(_winch(s), turned)
    result += [
        pt.beam((*post[:2], 0), (*post[:2], max(top, w)), w),
        pt.beam((*(at - 24 * s * out)[:2], top), (*post[:2], top), 0.7 * w),
        (so.plate(3 * w, 3 * w, 0.35 * w, 0.4 * w, (*post[:2], 0)), so.DARK),
    ]
    return result


def _joined(hooks: list[Vec], s: float) -> pt.Bodies:
    """Bars between neighbouring masts."""
    center = np.mean(hooks, axis=0)
    ends = []
    for h in hooks:
        out = np.array([h[0] - center[0], h[1] - center[1], 0.0])
        ends.append(h + 70 * s * out / max(float(np.linalg.norm(out)), 1.0) + [0, 0, 54 * s])
    return [
        pt.beam(ends[k - 1], ends[k], 24 * s)
        for k in range(len(ends))
        if np.linalg.norm(ends[k] - ends[k - 1]) > 1
    ]


# ---------------------------------------------------------------------- three ropes to one point


class ThreeCablesParams(MachineParams):
    x1: float = number("Hook 1 X-shift", -200, "Aufhängung 1", symbol="X1")
    y1: float = number("Hook 1 Y-shift", -350, "Aufhängung 1", symbol="Y1")
    z1: float = number("Hook 1 Z-shift", 0, "Aufhängung 1", symbol="Z1")
    x2: float = number("Hook 2 X-shift", 400, "Aufhängung 2", symbol="X2")
    y2: float = number("Hook 2 Y-shift", 0, "Aufhängung 2", symbol="Y2")
    z2: float = number("Hook 2 Z-shift", 0, "Aufhängung 2", symbol="Z2")
    x3: float = number("Hook 3 X-shift", -200, "Aufhängung 3", symbol="X3")
    y3: float = number("Hook 3 Y-shift", 350, "Aufhängung 3", symbol="Y3")
    z3: float = number("Hook 3 Z-shift", 0, "Aufhängung 3", symbol="Z3")
    height: float = height(750)


def three_cables(p: ThreeCablesParams) -> Machine:
    """The axis values are the lengths of the ropes from the hook to the TCP."""
    m = Machine("Seilroboter 3 Seile", p)
    hooks = [np.array(h) for h in ((p.x1, p.y1, p.z1), (p.x2, p.y2, p.z2), (p.x3, p.y3, p.z3))]
    center = np.mean(hooks, axis=0)
    span = float(np.mean([np.linalg.norm(h - center) for h in hooks]))
    s = scaled(span, 400)
    start = center - [0, 0, 1.1 * span]  # the TCP hangs here when the machine is inserted
    for k, h in enumerate(hooks, 1):
        length = float(np.linalg.norm(h - start))
        _rope(m, k, 5 * s, 0.35 * length, 1.9 * length, length)
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        if min(q) <= 0:
            raise Unreachable("Ein Seil muss länger als 0 sein")
        tcp = min(three_spheres(hooks, q), key=lambda c: c[2])
        result = {f"Rolle {k}": aim(h, tcp, AWAY) for k, h in enumerate(hooks, 1)}
        return result | {"Flansch": frames.translation(tcp)}

    def draw() -> dict[str, pt.Bodies]:
        lifted = [h + np.array([0, 0, p.height]) for h in hooks]
        base = [body for h in lifted for body in _mast(h, center, s)]
        eye = [(so.sphere(15 * s), so.DARK)]
        disc = [
            (so.cylinder(56 * s, 10 * s, (0, 0, -14 * s)), so.BODY),
            (so.cylinder(12 * s, 14 * s, (0, 0, -8 * s)), so.STEEL),
        ]
        return {
            m.name: base + _joined(lifted, s),
            **{f"Rolle {k}": eye for k in (1, 2, 3)},
            "Flansch": disc,
        }

    m.solve, m.draw = solve, draw
    for k, h in enumerate(hooks, 1):
        length = m.objects[2 * k + 1].axis.value
        m.line(f"Rolle {k}", (0, 0, 0), (0, 0, length), look="rope")
        m.line("MCS", h - [0, 0, 0.9 * p.height], h, look="base")
        m.tag(f"M{k}", (0, 0, -0.6 * length))
    m.line("Flansch", *(polar(a, 28 * s) for a in range(0, 361, 30)), look="plate")
    return m


# ---------------------------------------------------------------------- four ropes


class FourCablesParams(MachineParams):
    x1: float = number("Hook 1 X-shift", -450, "Aufhängung 1", symbol="X1")
    y1: float = number("Hook 1 Y-shift", -300, "Aufhängung 1", symbol="Y1")
    z1: float = number("Hook 1 Z-shift", 0, "Aufhängung 1", symbol="Z1")
    x2: float = number("Hook 2 X-shift", 450, "Aufhängung 2", symbol="X2")
    y2: float = number("Hook 2 Y-shift", -300, "Aufhängung 2", symbol="Y2")
    z2: float = number("Hook 2 Z-shift", 0, "Aufhängung 2", symbol="Z2")
    x3: float = number("Hook 3 X-shift", 450, "Aufhängung 3", symbol="X3")
    y3: float = number("Hook 3 Y-shift", 300, "Aufhängung 3", symbol="Y3")
    z3: float = number("Hook 3 Z-shift", 0, "Aufhängung 3", symbol="Z3")
    x4: float = number("Hook 4 X-shift", -450, "Aufhängung 4", symbol="X4")
    y4: float = number("Hook 4 Y-shift", 300, "Aufhängung 4", symbol="Y4")
    z4: float = number("Hook 4 Z-shift", 0, "Aufhängung 4", symbol="Z4")
    length: float = number("TCP length", 80, "Abstand der Seile an der Plattform in X", symbol="l", ge=0)
    width: float = number("TCP width", 180, "Abstand der Seile an der Plattform in Y", symbol="w", ge=0)
    height: float = height(750)


def four_cables(p: FourCablesParams) -> Machine:
    """Four ropes move the platform in X, Y, Z and turn it about Z; it stays level."""
    m = Machine("Seilroboter 4 Seile", p)
    hooks = np.array([(p.x1, p.y1, p.z1), (p.x2, p.y2, p.z2), (p.x3, p.y3, p.z3), (p.x4, p.y4, p.z4)])
    signs = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)])
    eyes = np.column_stack([signs * [p.length / 2, p.width / 2], np.zeros(4)])
    center = hooks.mean(axis=0)
    span = float(np.linalg.norm(hooks - center, axis=1).mean())
    if span < 1:
        raise ValueError("Die vier Aufhängungen dürfen nicht im selben Punkt liegen")
    s = scaled(span, 540)
    start = center - [0, 0, 0.85 * span]
    lengths = np.linalg.norm(eyes + start - hooks, axis=1)
    for k, length in enumerate(lengths, 1):
        _rope(m, k, 5 * s, 0.35 * length, 1.9 * length, float(length))
    m.part("Flansch")

    def corners(x: Vec) -> np.ndarray:
        """Eyes of the platform. x: position and the turn about Z, as a way at the radius span."""
        c, d = math.cos(x[3] / span), math.sin(x[3] / span)
        turned = np.column_stack(
            [c * eyes[:, 0] - d * eyes[:, 1], d * eyes[:, 0] + c * eyes[:, 1], eyes[:, 2]]
        )
        return turned + x[:3]

    def solve(q: Values) -> dict[str, Mat]:
        wanted = np.array(q)
        # start below the hooks at a height that fits the mean length
        drop = math.sqrt(max(float((wanted**2).mean()) - span**2, (0.2 * span) ** 2))
        x = newton(
            lambda x: np.linalg.norm(corners(x) - hooks, axis=1) - wanted,
            np.array([center[0], center[1], center[2] - drop, 0.0]),
        )
        result = {
            f"Rolle {k}": aim(h, c, AWAY) for k, (h, c) in enumerate(zip(hooks, corners(x), strict=True), 1)
        }
        turn = frames.rotation(so.Z, math.degrees(x[3] / span))
        return result | {"Flansch": frames.translation(x[:3]) @ turn}

    def draw() -> dict[str, pt.Bodies]:
        lifted = [h + np.array([0, 0, p.height]) for h in hooks]
        base = [body for h in lifted for body in _mast(h, center, s)]
        eye = [(so.sphere(15 * s), so.DARK)]
        r = 24 * s
        plate = so.plate(p.length + 2 * r, p.width + 2 * r, 12 * s, 0.7 * r, (0, 0, -16 * s))
        rings = [(so.cylinder(12 * s, 14 * s, (x, y, -8 * s)), so.STEEL) for x, y, _ in eyes]
        mark = (so.box(20 * s, 6 * s, 1 * s, (p.length / 2 + 6 * s, 0, -4 * s)), so.ACCENT)
        return {
            m.name: base + _joined(lifted, s),
            **{f"Rolle {k}": eye for k in (1, 2, 3, 4)},
            "Flansch": [(plate, so.BODY), *rings, mark],
        }

    m.solve, m.draw = solve, draw
    for k, (h, length) in enumerate(zip(hooks, lengths, strict=True), 1):
        m.line(f"Rolle {k}", (0, 0, 0), (0, 0, length), look="rope")
        m.line("MCS", h - [0, 0, 0.8 * p.height], h, look="base")
        m.tag(f"M{k}", (0, 0, -0.6 * length))
    m.line("Flansch", *eyes, eyes[0], look="plate")
    m.measure("Flansch", "l", eyes[0], eyes[1], (0, -40 * s, 0))
    m.measure("Flansch", "w", eyes[1], eyes[2], (40 * s, 0, 0))
    return m


# ---------------------------------------------------------------------- three double ropes


class DoubleCablesParams(MachineParams):
    l1: float = number("Side length L1", 500, "Aufhängung 2 bis 3", symbol="L1", gt=0)
    l2: float = number("Side length L2", 500, "Aufhängung 1 bis 3", symbol="L2", gt=0)
    l3: float = number("Side length L3", 500, "Aufhängung 1 bis 2", symbol="L3", gt=0)
    roll: float = number("Roll deflection length", 70, "Motorwelle bis Umlenkrolle", symbol="r", ge=0)
    height: float = height(800)


def double_cables(p: DoubleCablesParams) -> Machine:
    """Triangle on three double ropes: it moves in Z and tilts. Z of the MCS points down.

    Both ropes of a motor run over rollers beside it to one corner of the triangle, so the
    corner can only swing in the plane between them. The axis value is the free length.
    """
    m = Machine("Seilroboter Doppelseile", p, (0.0, 0.0, 180.0))
    # corners seen from their centre, X points away from corner 1
    a, b = two_circles(np.zeros(2), p.l3, np.array([p.l2, 0.0]), p.l1)[0], np.array([p.l2, 0.0])
    corners = np.array([(0.0, 0.0), a, b])  # 1, 2, 3
    corners -= corners.mean(axis=0)
    turn = math.pi - math.atan2(corners[0][1], corners[0][0])
    c, d = math.cos(turn), math.sin(turn)
    corners = corners @ np.array([[c, d], [-d, c]])
    if corners[1][1] < 0:
        corners[:, 1] *= -1
    corners = np.column_stack([corners, np.zeros(3)])
    outward = [unit(v) for v in corners]
    aside = [cross(np.array(so.Z), v) for v in outward]
    sides = [(1, 2, p.l1), (0, 2, p.l2), (0, 1, p.l3)]
    span = float(np.linalg.norm(corners, axis=1).mean())
    s = scaled(span, 290)
    length = max(1.6 * span, 1.5 * p.roll)
    for k in range(1, 4):
        _rope(m, k, 5 * s, max(1.05 * p.roll, 0.5 * length), 2.6 * length, length)
        m.part(f"Rolle {k}b")
        m.part(f"Seil {k}b", f"Rolle {k}b", body=_line(5 * s))
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        drop = []  # distance of a corner from the middle between its two rollers
        for value in q:
            if value <= p.roll:
                raise Unreachable("Ein Seil ist kürzer als der Abstand zu seiner Umlenkrolle")
            drop.append(math.sqrt(value * value - p.roll * p.roll))

        def places(x: Vec) -> list[Vec]:
            """Corners of the triangle. x: how far they have swung outwards, in mm."""
            result = []
            for corner, out, length, way in zip(corners, outward, drop, x, strict=True):
                angle = way / length
                result.append(corner + length * (math.sin(angle) * out + math.cos(angle) * np.array(so.Z)))
            return result

        def errors(x: Vec) -> Vec:
            at = places(x)
            return np.array([math.dist(at[i], at[j]) - side for i, j, side in sides])

        at = places(newton(errors, np.zeros(3)))
        middle = sum(at) / 3
        z = unit(cross(at[1] - at[0], at[2] - at[0]))
        z = z if z[2] > 0 else -z
        # the direction of X that the triangle has in its frame when it is level
        flat = np.linalg.lstsq(
            np.array([corners[1] - corners[0], corners[2] - corners[0]])[:, :2].T,
            np.array([1.0, 0.0]),
            rcond=None,
        )[0]
        x = unit(flat[0] * (at[1] - at[0]) + flat[1] * (at[2] - at[0]))
        result = {"Flansch": basis(x, cross(z, x), z, middle)}
        for k, (corner, side, end) in enumerate(zip(corners, aside, at, strict=True), 1):
            result[f"Rolle {k}"] = aim(corner + p.roll * side, end, AWAY)
            result[f"Rolle {k}b"] = aim(corner - p.roll * side, end, AWAY)
            result[f"Seil {k}b"] = frames.translation([0, 0, q[k - 1]])
        return result

    def draw() -> dict[str, pt.Bodies]:
        frame = m.objects[1].pose.mat()
        base: pt.Bodies = []
        for corner, out, side in zip(corners, outward, aside, strict=True):
            at = basis(out, side, np.array(so.Z), corner)
            unit_bodies = [
                (so.bolt(34 * s, 50 * s, (0, 0, -30 * s)), so.STEEL),
                (so.bolt(46 * s, 5 * s, (0, 26 * s, -30 * s)), so.ACCENT),
                (so.bolt(46 * s, 5 * s, (0, -26 * s, -30 * s)), so.ACCENT),
                (so.box(64 * s, 2 * p.roll + 60 * s, 10 * s, (0, 0, -64 * s)), so.DARK),
            ]
            base += pt.placed(unit_bodies, frame @ at)
        lifted = [(frame @ [*c, 1])[:3] for c in corners]
        w = 40 * s
        top = p.height + 74 * s
        posts = []
        for h in lifted:
            out = np.array([h[0], h[1], 0.0])
            post = h + 90 * s * out / np.linalg.norm(out)
            posts.append(np.array([post[0], post[1], top]))
            base += [
                pt.beam((post[0], post[1], 0), (post[0], post[1], top), w),
                pt.beam((h[0], h[1], top), posts[-1], w),
                (so.plate(3 * w, 3 * w, 0.35 * w, 0.4 * w, (post[0], post[1], 0)), so.DARK),
            ]
        base += [pt.beam(posts[k - 1], posts[k], 0.7 * w) for k in range(3)]
        eye = [(so.sphere(16 * s), so.DARK)]
        t = 10 * s
        plate = so.prism([(x, -y) for x, y, _ in corners * 1.06], t)
        plate = so.moved(plate, frames.translation([0, 0, t]) @ frames.rotation(so.X, 90))
        rings = [(so.sphere(16 * s, tuple(c)), so.STEEL) for c in corners]
        disc = (so.cylinder(60 * s, 8 * s, (0, 0, 1.5 * t)), so.DARK)
        ropes = {f"Rolle {k}{b}": eye for k in (1, 2, 3) for b in ("", "b")}
        return {m.name: base, **ropes, "Flansch": [(plate, so.BODY), *rings, disc]}

    m.solve, m.draw = solve, draw
    for k, (corner, side) in enumerate(zip(corners, aside, strict=True), 1):
        m.line("MCS", corner - p.roll * side, corner + p.roll * side, look="base")
        for name in (f"Rolle {k}", f"Rolle {k}b"):
            m.line(name, (0, 0, 0), (0, 0, length), look="rope")
        m.tag(f"M{k}", (0, 0, -0.6 * length))
    m.line("MCS", *corners, corners[0], look="helper")
    m.line("Flansch", *corners, corners[0], look="plate")
    for (i, j, _), text in zip(sides, ("L1", "L2", "L3"), strict=True):
        m.line("Flansch", corners[i], corners[j], look="plate", text=text)
    m.measure("MCS", "r", corners[2], corners[2] + p.roll * aside[2], (0, 0, -34 * s))
    return m
