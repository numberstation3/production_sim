"""Kinematics that move in an upright plane, X and Y of the machine coordinates (TF5111)."""

from __future__ import annotations

import math

import numpy as np

from .. import frames
from .. import solids as so
from ..frames import Mat
from . import parts as pt
from .base import extra, number
from .machine import ENDLESS, FRONT, Machine, MachineParams, Values, height, lin, rot, scaled
from .mechanics import polar, two_circles

# The plane seen from the front: X and Y of the MCS, Z is the third axis of a right-handed system
RIGHT_UP = (0.0, 0.0, 90.0)
RIGHT_DOWN = (0.0, 0.0, -90.0)
LEFT_DOWN = (180.0, 0.0, -90.0)


def _between(a: np.ndarray, b: np.ndarray, z: float = 0.0) -> Mat:
    """Frame at a in the plane, X towards b."""
    way = b - a
    m = frames.rotation(so.Z, math.degrees(math.atan2(way[1], way[0])))
    m[:3, 3] = a[0], a[1], z
    return m


def _slab(outline: list[tuple[float, float]], thickness: float, z: float = 0.0) -> so.TopoDS_Shape:
    """Plate in the plane XY with this outline, centred at the height z."""
    shape = so.prism([(x, -y) for x, y in outline], thickness)
    shape = so.moved(shape, frames.translation([0, 0, z]) @ frames.rotation(so.X, 90))
    return so.fillet(shape, 0.5 * thickness, lambda e: abs(e.direction[2]) > 0.99)


def _portal(left: float, right: float, height: float, w: float, y: float = 0.0) -> pt.Bodies:
    """Two posts with a crossbar, its middle is at the height. y: distance behind the plane."""
    foot = 0.4 * w
    bodies = [pt.beam((left, y, height), (right, y, height), w)]
    for x in (left + w / 2, right - w / 2):
        bodies.append((so.box(w, w, height - foot, (x, y, foot)), so.ALU))
        bodies.append((so.plate(1.2 * w, 5 * w, foot, 0.3 * w, (x, y, 0)), so.DARK))
    return bodies


def _swinging(length: float, r1: float, r2: float, t: float, z: float, color: str = so.BODY) -> pt.Bodies:
    """Arm along X whose joints turn about Z, in the layer z."""
    return pt.shifted(pt.upright(pt.arm(length, r1, r2, t, color)), z=z)


# ---------------------------------------------------------------------- two arms


class TwoArmsParams(MachineParams):
    inner: float = number("Inner arm length", 200, "Motorachse bis Ellbogen", symbol="L1", gt=0)
    outer: float = number("Outer arm length", 420, "Ellbogen bis Greifer", symbol="L2", gt=0)
    base: float = number("Displacement", 60, "Mitte bis Motorachse", symbol="D", ge=0)
    height: float = height(620)


class TwoArmsPlateParams(TwoArmsParams):
    link: float = number("TCP link distance", 80, "Abstand der beiden Gelenke am Greifer", symbol="d", ge=0)


def _two_arms(name: str, p: TwoArmsParams, link: float, guided: bool) -> Machine:
    """Two motors with two arms each. 0 degrees = horizontally outwards, positive = down.

    guided: bars keep the plate of the gripper parallel, both arms end in the same joint.
    """
    m = Machine(name, p, RIGHT_UP)
    m.view = FRONT
    s = scaled(p.inner + p.outer, 620)
    t = 13 * s  # thickness of a layer
    upper = np.array([14.0, 42.0]) * s  # joints of the bars, seen from the elbow of arm 2
    lower = np.array([-50.0, 24.0]) * s
    half = np.array([link / 2, 0.0])
    m.part("M1", at=frames.pose_to_mat(-p.base, 0, 0, 180, 0, 0), axis=rot(so.Z, -60, 110))
    m.part("M2", at=frames.translation([p.base, 0, 0]), axis=rot((0, 0, -1), -60, 110))
    m.part("Unterarm 1")
    m.part("Unterarm 2")
    if guided:
        m.part("Lenker oben")
        m.part("Dreieck")
        m.part("Lenker unten")
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        a, b = (math.radians(v) for v in q)
        e1 = np.array([-p.base - p.inner * math.cos(a), -p.inner * math.sin(a)])
        e2 = np.array([p.base + p.inner * math.cos(b), -p.inner * math.sin(b)])
        tcp = two_circles(e1 + half, p.outer, e2 - half, p.outer)[1]  # the point below both elbows
        result = {
            "Unterarm 1": _between(e1, tcp - half),
            "Unterarm 2": _between(e2, tcp + half),
            "Flansch": frames.translation([*tcp, 0]),
        }
        if guided:
            pivot = np.array([p.base, 0.0]) + upper
            result["Lenker oben"] = _between(pivot, e2 + upper)
            result["Dreieck"] = frames.translation([*e2, 0])
            result["Lenker unten"] = _between(e2 + lower, tcp + lower)
        return result

    def draw() -> dict[str, pt.Bodies]:
        r1, r2, r3 = 24 * s, 15 * s, 11 * s
        w = 60 * s
        wide = p.base + p.inner + 90 * s
        behind = 0.5 * t + 6 * s
        drives = [
            body
            for x in (-p.base, p.base)
            for body in pt.along(pt.motor(1.7 * r1, 90 * s), (x, 0, -behind), (x, 0, -behind - 1))
        ]
        base = _portal(-wide, wide, p.height, w, behind + 45 * s)
        carrier = _slab(
            [
                (-p.base - 46 * s, 44 * s),
                (p.base + 46 * s, 44 * s),
                (p.base + 46 * s, -40 * s),
                (-p.base - 46 * s, -40 * s),
            ],
            8 * s,
            -behind + 2 * s,
        )
        base += pt.placed([(carrier, so.BODY), *drives], m.objects[1].pose.mat())
        result = {
            name: base,
            "M1": _swinging(p.inner, r1, r2, t, 0),
            "M2": _swinging(p.inner, r1, r2, t, 0),
            "Unterarm 1": _swinging(p.outer, r2, r3, t, 1.15 * t),
            "Unterarm 2": _swinging(p.outer, r2, r3, t, (2.3 if guided else 1.15) * t),
        }
        z = 3.4 * t if guided else 0.0
        bottom = -52 * s
        plate = [
            (-link / 2 - 14 * s, 10 * s),
            (link / 2 + 14 * s, 10 * s),
            (24 * s, bottom),
            (-24 * s, bottom),
        ]
        if guided:
            plate = [
                (lower[0] - 8 * s, lower[1] + 8 * s),
                (14 * s, 12 * s),
                (24 * s, bottom),
                (-24 * s, bottom),
            ]
            (ux, uy), (lx, ly) = upper, lower
            corners = [
                (ux, uy + 9 * s),
                (ux + 10 * s, uy),
                (11 * s, -9 * s),
                (0, -12 * s),
                (lx - 9 * s, ly - 4 * s),
                (lx, ly + 9 * s),
            ]
            result["Lenker oben"] = _swinging(p.inner, r3 * 0.8, r3 * 0.8, 0.8 * t, 1.15 * t, so.STEEL)
            result["Dreieck"] = [(_slab(corners, 0.8 * t, 1.15 * t), so.DARK)]
            result["Lenker unten"] = _swinging(p.outer, r3 * 0.8, r3 * 0.8, 0.8 * t, 2.3 * t, so.STEEL)
        mount = so.plate(48 * s, 44 * s, 8 * s, 6 * s)
        face = frames.translation([0, bottom, z]) @ frames.rotation(so.X, -90)
        result["Flansch"] = [(_slab(plate, t, z), so.BODY), (so.moved(mount, face), so.DARK)]
        return result

    m.solve, m.draw = solve, draw
    m.start([q, q] for q in range(0, 91, 5))
    m.line("MCS", (-p.base, 0, 0), (p.base, 0, 0), look="base")
    m.line("M1", (0, 0, 0), (p.inner, 0, 0))
    m.line("M2", (0, 0, 0), (p.inner, 0, 0), text="L1")
    m.line("Unterarm 1", (0, 0, 0), (p.outer, 0, 0), look="rod")
    m.line("Unterarm 2", (0, 0, 0), (p.outer, 0, 0), look="rod", text="L2")
    if guided:
        m.line("Lenker oben", (0, 0, 0), (p.inner, 0, 0), look="helper")
        m.line("Lenker unten", (0, 0, 0), (p.outer, 0, 0), look="helper")
        m.line("Dreieck", (*upper, 0), (0, 0, 0), (*lower, 0), look="helper")
        m.line("Flansch", (*lower, 0), (0, 0, 0), look="plate")
    else:
        m.line("Flansch", (-link / 2, 0, 0), (link / 2, 0, 0), look="plate")
        m.measure("Flansch", "d", (-link / 2, 0, 0), (link / 2, 0, 0), (0, -26 * s, 0))
    m.measure("MCS", "D", (0, 0, 0), (p.base, 0, 0), (0, 62 * s, 0))
    m.sketch_at = [o.axis.value + 20 for o in m.objects if o.axis]
    return m


def two_arms(p: TwoArmsParams) -> Machine:
    return _two_arms("Zweiarm-Roboter", p, 0.0, True)


def two_arms_plate(p: TwoArmsPlateParams) -> Machine:
    return _two_arms("Zweiarm-Roboter Platte", p, p.link, False)


# ---------------------------------------------------------------------- parallelogram arm


class ParallelArmParams(MachineParams):
    inner: float = number("Inner arm length", 300, "Motorachse bis Ellbogen", symbol="L1", gt=0)
    outer: float = number("Outer arm length", 250, "Ellbogen bis Greifer", symbol="L2", gt=0)
    height: float = height(560)


def parallel_arm(p: ParallelArmParams) -> Machine:
    """Both motors turn about the origin, a parallelogram drives the outer arm.

    Both angles are measured from X, so the outer arm keeps its direction when M1 moves.
    """
    m = Machine("Parallelogramm-Arm", p, LEFT_DOWN)
    m.view = FRONT
    s = scaled(p.inner + p.outer, 550)
    t = 15 * s
    crank = 0.45 * p.outer
    m.part("M1", axis=rot(so.Z, 0, 180, 150))
    m.part("M2", axis=rot(so.Z, 0, 180, 90))
    m.part("Koppel")
    m.part("Unterarm")
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        elbow, way = polar(q[0], p.inner), polar(q[1], 1.0)
        return {
            "Koppel": _between(crank * way, crank * way + elbow),
            "Unterarm": _between(elbow, elbow + way),
            "Flansch": frames.translation(elbow + p.outer * way),
        }

    def draw() -> dict[str, pt.Bodies]:
        r1, r2, r3 = 27 * s, 18 * s, 12 * s
        behind = 1.65 * t + 5 * s
        post = 76 * s
        base = [
            (so.box(post, 40 * s, p.height + 46 * s, (0, behind + 20 * s, 0)), so.ALU),
            (so.plate(200 * s, 180 * s, 16 * s, 16 * s, (0, behind + 20 * s, 0)), so.DARK),
        ]
        drive = pt.along(pt.motor(66 * s, 100 * s), (0, 0, -behind - 40 * s), (0, 0, -behind - 41 * s))
        shaft = (so.cylinder(50 * s, behind - 1.6 * t, (0, 0, -behind)), so.STEEL)
        base += pt.placed([*drive, shaft], m.objects[1].pose.mat())
        face = frames.rotation(so.X, 90)  # the plate points down, that is +Y here
        hold = _slab([(-13 * s, -10 * s), (13 * s, -10 * s), (26 * s, 40 * s), (-26 * s, 40 * s)], 0.8 * t, 0)
        mount = so.moved(so.plate(52 * s, 44 * s, 8 * s, 6 * s), frames.translation([0, 48 * s, 0]) @ face)
        return {
            m.name: base,
            "M1": _swinging(p.inner, r1, r2, t, 0),
            "M2": _swinging(crank, r1, r3, t, -1.15 * t),  # crank and outer arm behind the inner arm
            "Koppel": _swinging(p.inner, r3, r3, 0.8 * t, 0, so.STEEL),
            "Unterarm": _swinging(p.outer, r2, r3, t, -1.15 * t),
            "Flansch": [(hold, so.BODY), (mount, so.DARK)],
        }

    m.solve, m.draw = solve, draw
    m.line("MCS", (0, 0, 0), (0, 0.9 * (p.inner + p.outer) * 0.8, 0), look="base")
    m.line("M1", (0, 0, 0), (p.inner, 0, 0), text="L1")
    m.line("M2", (0, 0, 0), (crank, 0, 0), look="rod")
    m.line("Koppel", (0, 0, 0), (p.inner, 0, 0), look="helper")
    m.line("Unterarm", (0, 0, 0), (p.outer, 0, 0), text="L2")
    return m


# ---------------------------------------------------------------------- H-Bot


class HBotParams(MachineParams):
    x: float = extra("Hub X", 500, "Verfahrweg des Schlittens, der Ursprung liegt in der Mitte", gt=0)
    y: float = extra("Hub Y", 300, "Verfahrweg der Hubachse nach unten", gt=0)
    height: float = height(480)


def h_bot(p: HBotParams) -> Machine:
    """One belt round two fixed motors moves a carriage in X and a bar in Y (down).

    The manual does not name the directions of the motors. Here M1 = M2 lowers the bar and
    M1 = -M2 moves the carriage to +X; a factor of -1 at an axis gives the other cases.
    """
    m = Machine("H-Bot", p, RIGHT_DOWN)
    m.view = FRONT
    s = scaled(p.x + p.y, 800)
    w = 50 * s
    r = 22 * s  # of the pulleys
    beam = -70 * s  # the middle of the crossbar above the origin
    half = p.x / 2 + 80 * s
    low, high = -p.x / 2, p.y + p.x / 2
    for k, side in ((1, -1), (2, 1)):
        at = frames.translation([side * half, beam, -0.5 * w - 14 * s])
        m.part(f"M{k}", at=at, axis=lin(so.Z, low, high))
    m.part("Schlitten")
    m.part("Flansch")
    places = [m.objects[k].pose.mat() for k in (2, 3)]

    def solve(q: Values) -> dict[str, Mat]:
        x, y = (q[0] - q[1]) / 2, (q[0] + q[1]) / 2
        result = {
            "Schlitten": frames.translation([x, beam, 0]),
            "Flansch": frames.translation([x, y, 0]),
        }
        for k, at in enumerate(places):  # a pulley turns, it does not move along its axis
            turned = frames.rotation(so.Z, math.degrees(q[k] / r))
            result[f"M{k + 1}"] = at @ turned @ frames.translation([0, 0, -q[k]])
        return result

    def draw() -> dict[str, pt.Bodies]:
        frame = m.objects[1].pose.mat()
        base = _portal(-half - w / 2, half + w / 2, p.height - beam, w)
        front = -0.5 * w - 12 * s
        belt = [
            (so.box(2 * half, 3 * s, 12 * s, (0, beam + side * r, front - 7 * s)), so.DARK)
            for side in (-1, 1)
        ]
        drives = [
            body
            for side in (-1, 1)
            for body in pt.along(pt.motor(54 * s, 84 * s), (side * half, beam, w / 2), (side * half, beam, w))
        ]
        base += pt.placed([*belt, *drives], frame)
        wheel = [
            (so.cylinder(2 * r, 14 * s, (0, 0, -8 * s)), so.STEEL),
            (so.cylinder(0.8 * r, 6 * s, (0, 0, -13 * s)), so.DARK),
            (so.box(0.5 * r, 0.3 * r, 1.0 * s, (0.62 * r, 0, -8.8 * s)), so.ACCENT),
        ]
        plate = so.moved(
            so.plate(110 * s, 104 * s, 12 * s, 10 * s), frames.translation([0, 0, front - 34 * s])
        )
        guide = [(so.box(16 * s, 104 * s, 26 * s, (x * 30 * s, 0, front - 24 * s)), so.DARK) for x in (-1, 1)]
        rollers = [
            (so.cylinder(26 * s, 14 * s, (x * 42 * s, y * 36 * s, front - 20 * s)), so.ACCENT)
            for x in (-1, 1)
            for y in (-1, 1)
        ]
        long = p.y - beam + 60 * s
        bar = so.box(30 * s, long, 30 * s, (0, -long / 2, front - 66 * s))
        mount = so.plate(56 * s, 56 * s, 10 * s, 8 * s)
        face = frames.translation([0, 0, front - 51 * s]) @ frames.rotation(so.X, 90)
        hanger = so.moved(mount, face)
        reach = so.box(40 * s, 8 * s, -front + 55 * s, (0, -5 * s, front - 55 * s))
        return {
            m.name: base,
            "M1": wheel,
            "M2": wheel,
            "Schlitten": [(plate, so.BODY), *guide, *rollers],
            "Flansch": [(bar, so.ALU), (hanger, so.DARK), (reach, so.BODY)],
        }

    m.solve, m.draw = solve, draw
    m.sketch_at = (0.75 * p.y, 0.35 * p.y)
    floor = 1.15 * p.y
    m.line("MCS", (-half, floor, 0), (-half, beam, 0), (half, beam, 0), (half, floor, 0), look="base")
    m.line("Flansch", (0, 0, 0), (0, beam - p.y * 0.6, 0), look="rod")
    m.line("Flansch", (-24 * s, 0, 0), (24 * s, 0, 0), look="plate")
    m.line("Schlitten", (-36 * s, 0, 0), (36 * s, 0, 0))
    return m


# ---------------------------------------------------------------------- cranks


class CranksParams(MachineParams):
    r1: float = number("Radius R1", 40, "Kurbel 1, bewegt in X", symbol="R1", gt=0)
    r2: float = number("Radius R2", 40, "Kurbel 2, bewegt in Y", symbol="R2", gt=0)
    height: float = height(260)


def cranks(p: CranksParams) -> Machine:
    """Two cranks run in two slots of a plate. 0 degrees = pin on top, 90 degrees = pin at +X."""
    m = Machine("Kurbelantrieb", p, RIGHT_UP)
    m.view = FRONT
    s = scaled(p.r1 + p.r2, 80)
    reach = p.r1 + p.r2 + 14 * s  # of the pins in their slots, to both sides
    right = np.array([reach + 130 * s, 0.0])  # crank 2 in the horizontal slot
    down = np.array([70 * s, -reach - 34 * s])  # crank 1 in the vertical slot
    m.part("M1", at=frames.translation([*down, 0]), axis=rot((0, 0, -1), *ENDLESS))
    m.part("M2", at=frames.translation([*right, 0]), axis=rot((0, 0, -1), *ENDLESS))
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        x, y = p.r1 * math.sin(math.radians(q[0])), p.r2 * math.cos(math.radians(q[1]))
        return {"Flansch": frames.translation([x, y, 0])}

    def draw() -> dict[str, pt.Bodies]:
        pin, t = 14 * s, 12 * s

        def crank(r: float) -> pt.Bodies:
            return [
                (so.cylinder(2 * r + 34 * s, 12 * s, (0, 0, -t / 2 - 15 * s)), so.STEEL),
                (so.cylinder(pin, t + 20 * s, (0, r, -t / 2 - 4 * s)), so.ACCENT),
            ]

        def slot(x: float, y: float, long: float, up: bool) -> so.TopoDS_Shape:
            ends = [(0, k * long) if up else (k * long, 0) for k in (-1, 1)]
            size = (1.12 * pin, 2 * long) if up else (2 * long, 1.12 * pin)
            tools = [so.cylinder(1.12 * pin, 3 * t, (x + dx, y + dy, -1.5 * t)) for dx, dy in ends]
            return so.fuse(so.box(*size, 3 * t, (x, y, -1.5 * t)), *tools)

        wide = pin + 26 * s
        long = right[0] + reach
        body = so.fuse(
            so.box(long, wide, t, (long / 2, 0, -t / 2)),
            so.cylinder(wide, t, (0, 0, -t / 2)),
            so.cylinder(wide, t, (long, 0, -t / 2)),
            so.box(wide, reach - down[1], t, (down[0], (down[1] - reach) / 2, -t / 2)),
            so.cylinder(wide, t, (down[0], down[1] - reach, -t / 2)),
        )
        body = so.cut(body, slot(*right, reach, False), slot(*down, reach, True))
        mount = so.moved(so.cylinder(30 * s, 10 * s, (0, 0, t / 2)), frames.IDENTITY)
        back = -t / 2 - 16 * s
        x0, x1 = down[0] - p.r1 - 50 * s, right[0] + p.r2 + 40 * s
        y0, y1 = -p.height + 12 * s, p.r2 + 40 * s
        wall = so.box(x1 - x0, y1 - y0, 14 * s, ((x0 + x1) / 2, (y0 + y1) / 2, back - 14 * s))
        drives = [
            body
            for c in (down, right)
            for body in pt.along(pt.motor(60 * s, 90 * s), (*c, back - 14 * s), (*c, back - 15 * s))
        ]
        base = pt.placed([(wall, so.BODY), *drives], m.objects[1].pose.mat())
        base.append(
            (so.plate(x1 - x0 + 30 * s, 220 * s, 14 * s, 14 * s, ((x0 + x1) / 2, 40 * s, 0)), so.DARK)
        )
        return {
            m.name: base,
            "M1": crank(p.r1),
            "M2": crank(p.r2),
            "Flansch": [(body, so.BODY), (mount, so.DARK)],
        }

    m.solve, m.draw = solve, draw
    m.sketch_at = (50, 40)
    m.line("M1", (0, 0, 0), (0, p.r1, 0), text="R1")
    m.line("M2", (0, 0, 0), (0, p.r2, 0), text="R2")
    m.line("Flansch", (0, 0, 0), (right[0] + reach, 0, 0), look="plate")
    m.line("Flansch", (down[0], 0, 0), (down[0], down[1] - reach, 0), look="plate")
    return m


# ---------------------------------------------------------------------- two carriages


class TwoCarriagesParams(MachineParams):
    flange: float = number("Flange translation X", 60, "Gelenke am Flansch bis Flansch", symbol="FX")
    arm: float = number("Arm length", 180, "Gelenk am Schlitten bis Gelenk am Flansch", symbol="L", gt=0)
    distance: float = number(
        "Motor distance", 300, "Abstand der Gelenke an den Schlitten in Y", symbol="h", gt=0
    )
    link: float = number("Link distance", 80, "Abstand der Gelenke am Flansch in Y", symbol="dy", ge=0)
    travel: float = extra("Hub", 400, "Verfahrweg der beiden Schlitten", gt=0)
    height: float = height(280)


def two_carriages(p: TwoCarriagesParams) -> Machine:
    """Two carriages run along X, M1 below and M2 above; two arms hold the flange in front of them."""
    m = Machine("Zwei-Schlitten-Kinematik", p, RIGHT_UP)
    m.view = FRONT
    s = scaled(p.arm + p.distance, 480)
    low, high = np.array([0, -p.distance / 2]), np.array([0, p.distance / 2])
    drop = np.array([0, p.link / 2])
    second = np.array([-54 * s, 0.0])  # a second arm in parallel keeps the flange upright
    m.part("M1", at=frames.translation([*low, 0]), axis=lin(so.X, 0, p.travel))
    m.part("M2", at=frames.translation([*high, 0]), axis=lin(so.X, 0, p.travel))
    for name in ("Arm 1a", "Arm 1b", "Arm 2a", "Arm 2b", "Flansch"):
        m.part(name)

    def solve(q: Values) -> dict[str, Mat]:
        c1, c2 = low + np.array([q[0], 0]), high + np.array([q[1], 0])
        joint = two_circles(c1 + drop, p.arm, c2 - drop, p.arm)[1]  # the point at +X
        return {
            "Arm 1a": _between(c1, joint - drop),
            "Arm 1b": _between(c1 + second, joint - drop + second),
            "Arm 2a": _between(c2, joint + drop),
            "Arm 2b": _between(c2 + second, joint + drop + second),
            "Flansch": frames.translation([joint[0] + p.flange, joint[1], 0]),
        }

    def draw() -> dict[str, pt.Bodies]:
        w, t, r = 44 * s, 12 * s, 13 * s
        behind = t + 14 * s
        long = p.travel + 150 * s
        side = frames.rotation(so.Y, 90) @ frames.rotation(so.Z, 180)  # along X, the carriage on +Z
        base: pt.Bodies = []
        for y in (low[1], high[1]):
            at = frames.translation([second[0] - 48 * s, y, -behind - 0.5 * w]) @ side
            base += pt.placed(pt.rail(long, w), at)
        middle = second[0] - 48 * s + long / 2
        tall = p.distance + 2.2 * w
        for x in (middle - 0.3 * long, middle + 0.3 * long):
            base.append((so.box(w, tall, w, (x, 0, -behind - 2.2 * w)), so.ALU))
        base = pt.placed(base, m.objects[1].pose.mat())
        back = behind + 1.7 * w
        for x in (middle - 0.3 * long, middle + 0.3 * long):
            base.append((so.box(w, w, p.height, (x, back, 0)), so.ALU))
        base.append((so.plate(0.6 * long + 3 * w, 5 * w, 14 * s, 14 * s, (middle, back - w, 0)), so.DARK))
        slide = so.plate(-second[0] + 46 * s, 1.1 * w, behind - 0.7 * t, 8 * s, (second[0] / 2, 0, -behind))
        inner = p.flange - 26 * s
        plate = _slab(
            [
                (second[0] - 18 * s, p.link / 2 + 18 * s),
                (inner, p.link / 2 + 26 * s),
                (inner, -p.link / 2 - 26 * s),
                (second[0] - 18 * s, -p.link / 2 - 18 * s),
            ],
            0.8 * t,
            0,
        )
        plate = so.moved(plate, frames.translation([-p.flange, 0, 1.0 * t]))
        head = so.box(26 * s, p.link + 52 * s, 60 * s, (-13 * s, 0, -30 * s))
        arm = _swinging(p.arm, r, r, t, 0)
        return {
            m.name: base,
            "M1": [(slide, so.DARK)],
            "M2": [(slide, so.DARK)],
            "Arm 1a": arm,
            "Arm 1b": arm,
            "Arm 2a": arm,
            "Arm 2b": arm,
            "Flansch": [(plate, so.BODY), (head, so.BODY)],
        }

    m.solve, m.draw = solve, draw
    m.start([(0, 0)])
    m.sketch_at = (0.25 * p.travel, 0.25 * p.travel)
    for y in (low[1], high[1]):
        m.line("MCS", (-60 * s, y, 0), (p.travel, y, 0), look="base")
    m.line("Arm 1a", (0, 0, 0), (p.arm, 0, 0))
    m.line("Arm 2a", (0, 0, 0), (p.arm, 0, 0), text="L")
    m.line("Flansch", (-p.flange, p.link / 2, 0), (-p.flange, -p.link / 2, 0), look="plate")
    m.line("Flansch", (-p.flange, 0, 0), (0, 0, 0), look="plate")
    m.line("Flansch", (0, -0.7 * p.link, 0), (0, 0.7 * p.link, 0), look="plate")
    m.measure("MCS", "h", (*low, 0), (*high, 0), (-34 * s, 0, 0))
    m.measure("Flansch", "dy", (0, -p.link / 2, 0), (0, p.link / 2, 0), (30 * s, 0, 0))
    m.measure("Flansch", "FX", (-p.flange, 0, 0), (0, 0, 0), (0, -0.7 * p.link - 22 * s, 0))
    return m


# ---------------------------------------------------------------------- scissor


class ScissorParams(MachineParams):
    arm: float = number("Arm length", 400, "Gelenk am Schlitten bis Gelenk am Greifer", symbol="L", gt=0)
    link: float = number("TCP link distance", 80, "Abstand der beiden Gelenke am Greifer", symbol="d", ge=0)
    travel: float = extra("Hub", 600, "Länge des Fahrbereichs", gt=0)
    height: float = height(600)


def scissor(p: ScissorParams) -> Machine:
    """Two carriages on one guide along X hold the gripper with two arms, Y points down."""
    m = Machine("Scherenkinematik", p, RIGHT_DOWN)
    m.view = FRONT
    s = scaled(p.arm, 400)
    apart = min(p.link + p.arm, 0.9 * p.travel)
    first = (p.travel - apart) / 2
    m.part("M1", axis=lin(so.X, 0, p.travel, first))
    m.part("M2", axis=lin(so.X, 0, p.travel, first + apart))
    m.part("Arm 1")
    m.part("Arm 2")
    m.part("Flansch")

    def solve(q: Values) -> dict[str, Mat]:
        half = np.array([p.link / 2, 0.0])
        a, b = np.array([q[0], 0.0]), np.array([q[1], 0.0])
        points = two_circles(a + half, p.arm, b - half, p.arm)
        tcp = max(points, key=lambda c: c[1])  # below the guide
        return {
            "Arm 1": _between(a, tcp - half),
            "Arm 2": _between(b, tcp + half),
            "Flansch": frames.translation([*tcp, 0]),
        }

    def draw() -> dict[str, pt.Bodies]:
        w, t = 54 * s, 14 * s
        behind = 0.5 * t + 10 * s
        rise = 16 * s  # the guide lies above the joints
        base = _portal(-120 * s, p.travel + 120 * s, p.height + rise, w, behind + w / 2)
        strip = so.box(p.travel + 120 * s, 20 * s, 8 * s, (p.travel / 2, -rise, behind - 7 * s))
        base += pt.placed([(strip, so.STEEL)], m.objects[1].pose.mat())
        slide = so.moved(
            so.plate(66 * s, 60 * s, 10 * s, 10 * s), frames.translation([0, -8 * s, 0.5 * t + 1 * s])
        )
        gear = so.cylinder(34 * s, 40 * s, (0, -26 * s, 0.5 * t + 11 * s))
        bottom = 58 * s
        z = -1.1 * t
        plate = [
            (-p.link / 2 - 16 * s, -14 * s),
            (p.link / 2 + 16 * s, -14 * s),
            (28 * s, bottom),
            (-28 * s, bottom),
        ]
        mount = so.plate(56 * s, 46 * s, 8 * s, 6 * s)
        face = frames.translation([0, bottom + 8 * s, z]) @ frames.rotation(so.X, 90)
        arm = _swinging(p.arm, 18 * s, 14 * s, t, 0)
        return {
            m.name: base,
            "M1": [(slide, so.DARK), (gear, so.ACCENT)],
            "M2": [(slide, so.DARK), (gear, so.ACCENT)],
            "Arm 1": arm,
            "Arm 2": arm,
            "Flansch": [(_slab(plate, 0.9 * t, z), so.BODY), (so.moved(mount, face), so.DARK)],
        }

    m.solve, m.draw = solve, draw
    m.line("MCS", (-60 * s, 0, 0), (p.travel + 60 * s, 0, 0), look="base")
    m.line("Arm 1", (0, 0, 0), (p.arm, 0, 0))
    m.line("Arm 2", (0, 0, 0), (p.arm, 0, 0), text="L")
    m.line("Flansch", (-p.link / 2, 0, 0), (p.link / 2, 0, 0), look="plate")
    m.measure("Flansch", "d", (-p.link / 2, 0, 0), (p.link / 2, 0, 0), (0, 26 * s, 0))
    return m
