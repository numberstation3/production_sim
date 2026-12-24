"""Three pairs of rods carry a platform that never tilts: delta robots and tripods (TF5112)."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from pydantic import Field

from .. import frames
from .. import solids as so
from . import parts as pt
from .base import extra, number
from .machine import Machine, MachineParams, Values, heading, height, lin, ring, rot, scaled
from .mechanics import Vec, aim, basis, newton, polar, three_spheres, unit

VIEW = (0.2, -1.0, 0.45)  # no arm of the sketch hides another one


class HangingParams(MachineParams):
    stand: bool = Field(True, title="Gestell", description="Rahmen, an dem die Kinematik hängt")


@dataclass
class Leg:
    """One of the three pairs of rods."""

    phi: float  # its direction seen from the centre, about Z
    length: float  # of the rods, joint to joint
    tcp: float  # from the centre of the platform to the lower joints

    def at(self, x: float = 0.0, z: float = 0.0) -> frames.Mat:
        """Frame with X outwards."""
        return frames.rotation(so.Z, self.phi) @ frames.translation([x, 0, z])


def _carry(
    m: Machine,
    legs: list[Leg],
    upper: Callable[[Values], list[Vec]],
    gap: float,
    s: float,
    cardan: tuple[float, float] = (0.0, 0.0),
) -> Callable[[], dict[str, pt.Bodies]]:
    """Add the rods and the platform. upper: middle between the upper joints of each pair.

    gap: distance of each rod from the middle of its pair. cardan: length of the pieces
    between the two axes of the upper and lower cardan joints, 0 = ball joints.
    """
    joints = [polar(leg.phi, leg.tcp) for leg in legs]
    sides = [polar(leg.phi + 90, 1.0) for leg in legs]
    lengths = [leg.length for leg in legs]
    high, low = cardan
    total = high + low
    for k, leg in enumerate(legs, 1):
        if total:
            m.part(f"Kardan {k} oben")
        for side in "ab":
            m.part(f"Stab {k}{side}")
            m.line(f"Stab {k}{side}", (0, 0, 0), (0, 0, leg.length), look="rod")
        if total:
            m.part(f"Kardan {k} unten")
            upper_name, lower_name = ("Lo", "Lu") if k == 1 else ("", "")
            m.line(f"Kardan {k} oben", (0, -gap, 0), (0, -gap, high), look="rod", text=upper_name)
            m.line(f"Kardan {k} unten", (0, -gap, 0), (0, -gap, low), look="rod", text=lower_name)
    m.part("Flansch")
    m.line("Flansch", *joints, joints[0], look="plate")

    def errors(centers: list[Vec]) -> Callable[[Vec], Vec]:
        def f(p: Vec) -> Vec:
            result = []
            for c, t, length in zip(centers, sides, lengths, strict=True):
                d = p - c
                aside = d @ t  # only the rod turns to the side, the cardan pieces do not
                straight = math.sqrt(max(d @ d - aside * aside, 0.0))
                result.append(math.hypot(straight - total, aside) - length)
            return np.array(result)

        return f

    def solve(q: Values) -> dict[str, frames.Mat]:
        tops = upper(q)
        centers = [a - j for a, j in zip(tops, joints, strict=True)]
        p = min(three_spheres(centers, [n + total for n in lengths]), key=lambda c: c[2])
        if total:
            p = newton(errors(centers), p)
        result = {"Flansch": frames.translation(p)}
        for k, (a, j, t) in enumerate(zip(tops, joints, sides, strict=True), 1):
            b = p + j
            if total:
                straight = unit(b - a - ((b - a) @ t) * t)
                a, b = a + high * straight, b - low * straight
                result[f"Kardan {k} oben"] = aim(a - high * straight, a, t)
                result[f"Kardan {k} unten"] = aim(b + low * straight, b, t)
            result[f"Stab {k}a"] = aim(a + gap * t, b + gap * t, t)
            result[f"Stab {k}b"] = aim(a - gap * t, b - gap * t, t)
        return result

    def draw() -> dict[str, pt.Bodies]:
        ball = 15 * s
        thick = 10 * s
        hub = min(leg.tcp for leg in legs)
        plate = so.cylinder(max(1.5 * hub, 36 * s), thick)
        bars: pt.Bodies = []
        for leg in legs:
            reach = max(leg.tcp, 1.0)
            plate = so.fuse(plate, so.moved(so.box(reach, 1.1 * gap, thick, (reach / 2, 0, 0)), leg.at()))
            bars += pt.placed([(so.bolt(9 * s, 2 * gap), so.STEEL)], leg.at(leg.tcp))
        plate = so.fillet(plate, 2 * s, lambda e: abs(e.middle[2] - thick) < 0.01)
        result = {"Flansch": [(plate, so.BODY), *bars, *pt.flange(30 * s, 3 * s)]}
        rods = {length: pt.rod(length, 8 * s, 0.0 if total else ball) for length in lengths}  # shared
        pieces = []
        for length in cardan if total else ():
            piece = pt.fork(length, 0.8 * ball, 0.8 * ball)
            both = [*pt.shifted(piece, y=gap), *pt.shifted(piece, y=-gap)]
            pieces.append([*both, (so.bolt(7 * s, 2 * gap), so.STEEL)])
        for k, leg in enumerate(legs, 1):
            result[f"Stab {k}a"] = result[f"Stab {k}b"] = rods[leg.length]
            if total:
                result[f"Kardan {k} oben"], result[f"Kardan {k} unten"] = pieces
        return result

    m.solve = solve
    return draw


# ---------------------------------------------------------------------- delta robots


@dataclass
class Arm(Leg):
    """Rods that hang on an arm turned by a motor: 0 degrees = horizontally outwards, positive = down."""

    inner: float  # length of the arm
    base: float  # from the centre to the axis of the motor
    lift: float = 0.0  # height of the axis above the origin

    def elbow(self, q: float) -> Vec:
        a = math.radians(q)
        return polar(self.phi, self.base + self.inner * math.cos(a), self.lift - self.inner * math.sin(a))


def _delta(name: str, p: HangingParams, arms: list[Arm], cardan: tuple[float, float] = (0.0, 0.0)) -> Machine:
    m = Machine(name, p)
    m.view = VIEW
    s = scaled(sum(a.inner + a.length for a in arms) / 3, 680)
    gap = 34 * s
    for k, a in enumerate(arms, 1):
        m.part(f"M{k}", at=a.at(a.base, a.lift), axis=rot(so.Y, -60, 100))
        m.line(f"M{k}", (0, 0, 0), (a.inner, 0, 0))
        m.line("MCS", (0, 0, a.lift), polar(a.phi, a.base, a.lift), look="base")
    rods = _carry(m, arms, lambda q: [a.elbow(v) for a, v in zip(arms, q, strict=True)], gap, s, cardan)

    r1, r2, width = 27 * s, 16 * s, 24 * s
    top = max(a.lift for a in arms) + r1 + 8 * s  # lower side of the plate that carries the motors
    plate = 14 * s

    def draw() -> dict[str, pt.Bodies]:
        cover = so.cylinder(110 * s, plate, (0, 0, top))
        drives: pt.Bodies = []
        for a in arms:
            length = a.base + r1
            cover = so.fuse(cover, so.moved(so.box(length, 96 * s, plate, (length / 2, 0, top)), a.at()))
            drives += pt.placed(
                [
                    *pt.along(pt.motor(1.9 * r1, 78 * s), (0, 0.62 * width, 0), (0, 1, 0)),
                    (so.box(1.5 * r1, 10 * s, top - a.lift, (0, 0.62 * width + 9 * s, 0)), so.BODY),
                ],
                a.at(a.base, a.lift),
            )
        cover = so.fillet(cover, 10 * s, lambda e: abs(e.direction[2]) > 0.99)
        base = pt.shifted([(cover, so.BODY), *drives], z=p.height)
        if p.stand:
            reach = max(a.base + a.inner for a in arms) + 60 * s
            w = 40 * s
            ceiling = p.height + top + plate + w
            base += pt.stand(2 * reach, 2 * reach, ceiling, w)
            base += [pt.beam((-reach, y, ceiling - w / 2), (reach, y, ceiling - w / 2), w) for y in (-w, w)]
        result = {name: base, **rods()}
        for k, a in enumerate(arms, 1):
            bar = so.bolt(9 * s, 2 * gap, (a.inner, 0, 0))
            result[f"M{k}"] = [*pt.arm(a.inner, r1, r2, width), (bar, so.STEEL)]
        return result

    m.draw = draw
    m.start([q] * 3 for q in range(0, 91, 5))
    return m


class DeltaParams(HangingParams):
    inner: float = number("Inner arm length", 200, "Motorachse bis Ellbogen", symbol="L1", gt=0)
    outer: float = number("Outer arm length", 480, "Ellbogen bis Gelenk an der Platte", symbol="L2", gt=0)
    base: float = number("Displacement", 120, "Mitte bis Motorachse", symbol="D", ge=0)
    tcp: float = number("TCP displacement", 50, "Mitte der Greiferplatte bis Gelenk", symbol="d", ge=0)
    height: float = height(700)


class CardanDeltaParams(DeltaParams):
    upper: float = number(
        "Upper cardan length", 20, "Abstand der beiden Achsen im oberen Kardangelenk", symbol="Lo", ge=0
    )
    lower: float = number(
        "Lower cardan length", 20, "Abstand der beiden Achsen im unteren Kardangelenk", symbol="Lu", ge=0
    )


def _label(m: Machine, k: int, a: Arm, prime: str = "", beside: float = 60) -> None:
    """Names of the dimensions of one arm in the sketch."""
    m.line(f"M{k}", (0, 0, 0), (a.inner, 0, 0), text=f"L1{prime}")
    m.line(f"Stab {k}a", (0, 0, 0), (0, 0, a.length), look="rod", text=f"L2{prime}")
    if a.base:
        m.measure("MCS", f"D{prime}", (0, 0, a.lift), polar(a.phi, a.base, a.lift), (0, 0, beside))
    if a.tcp:
        m.measure("Flansch", f"d{prime}", (0, 0, 0), polar(a.phi, a.tcp), (0, 0, -0.3 * beside))


def delta(p: DeltaParams) -> Machine:
    arms = [Arm(phi, p.outer, p.tcp, p.inner, p.base) for phi in ring(3)]
    m = _delta("Delta-Roboter", p, arms)
    _label(m, 1, arms[0])
    return m


def cardan_delta(p: CardanDeltaParams) -> Machine:
    arms = [Arm(phi, p.outer, p.tcp, p.inner, p.base) for phi in ring(3)]
    m = _delta("Delta-Roboter Kardan", p, arms, (p.upper, p.lower))
    _label(m, 1, arms[0])
    return m


class DeltaTParams(HangingParams):
    inner13: float = number(
        "Inner arm length 1 and 3", 200, "Arm 1 und 3: Motorachse bis Ellbogen", symbol="L1", gt=0
    )
    outer13: float = number(
        "Outer arm length 1 and 3", 480, "Arm 1 und 3: Ellbogen bis Greiferplatte", symbol="L2", gt=0
    )
    inner2: float = number("Inner arm length 2", 200, "Arm 2: Motorachse bis Ellbogen", symbol="L1'", gt=0)
    outer2: float = number("Outer arm length 2", 520, "Arm 2: Ellbogen bis Greiferplatte", symbol="L2'", gt=0)
    base13: float = number(
        "Displacement of arm 1 and 3, Y", 100, "Ursprung bis Motorachse 1 und 3", symbol="D"
    )
    base2: float = number(
        "Displacement of arm 2, X", 120, "Ursprung bis Motorachse 2, waagerecht", symbol="D'"
    )
    lift2: float = number("Displacement of arm 2, Z", 60, "Ursprung bis Motorachse 2, senkrecht", symbol="Z'")
    tcp13: float = number(
        "TCP displacement of arm 1 and 3", 50, "Mitte der Greiferplatte bis Gelenk 1 und 3", symbol="d"
    )
    tcp2: float = number("TCP displacement of arm 2", 50, "Mitte der Greiferplatte bis Gelenk 2", symbol="d'")
    height: float = height(700)


def delta_t(p: DeltaTParams) -> Machine:
    """Arms 1 and 3 face each other in Y, arm 2 stands across at -X and may be higher."""
    first, third = (Arm(phi, p.outer13, p.tcp13, p.inner13, p.base13) for phi in (90, -90))
    second = Arm(180, p.outer2, p.tcp2, p.inner2, p.base2, p.lift2)
    m = _delta("Delta-Roboter T", p, [first, second, third])
    m.view = (0.9, -0.5, 0.5)
    _label(m, 1, first)
    _label(m, 2, second, "'")
    if p.lift2:
        m.measure("MCS", "Z'", (0, 0, 0), (0, 0, p.lift2), (30, 0, 0))
    return m


class DeltaYParams(HangingParams):
    inner1: float = number("Inner arm length 1", 200, "Arm 1: Motorachse bis Ellbogen", symbol="L1", gt=0)
    outer1: float = number("Outer arm length 1", 480, "Arm 1: Ellbogen bis Greiferplatte", symbol="L2", gt=0)
    base1: float = number("Joint displacement of arm 1", 120, "Ursprung bis Motorachse 1", symbol="D")
    tcp1: float = number("TCP displacement of arm 1", 50, "Mitte der Greiferplatte bis Gelenk 1", symbol="d")
    angle: float = number("Enclosed angle", 90, "Winkel zwischen Arm 2 und Arm 3", "°", "α", gt=0, lt=360)
    inner23: float = number(
        "Inner arm length 2 and 3", 200, "Arm 2 und 3: Motorachse bis Ellbogen", symbol="L1'", gt=0
    )
    outer23: float = number(
        "Outer arm length 2 and 3", 480, "Arm 2 und 3: Ellbogen bis Greiferplatte", symbol="L2'", gt=0
    )
    base23: float = number(
        "Joint displacement of arm 2 and 3", 120, "Ursprung bis Motorachse 2 und 3", symbol="D'"
    )
    tcp23: float = number(
        "TCP displacement of arm 2 and 3", 50, "Mitte der Greiferplatte bis Gelenk 2 und 3", symbol="d'"
    )
    height: float = height(700)


def delta_y(p: DeltaYParams) -> Machine:
    """Arm 1 stands at +X, arms 2 and 3 opposite to it with an angle between them."""
    half = p.angle / 2
    first = Arm(0, p.outer1, p.tcp1, p.inner1, p.base1)
    others = [Arm(180 + a, p.outer23, p.tcp23, p.inner23, p.base23) for a in (-half, half)]
    m = _delta("Delta-Roboter Y", p, [first, *others])
    _label(m, 1, first)
    _label(m, 3, others[1], "'")
    arc = [polar(180 - half + p.angle * k / 12, 0.55 * p.base23) for k in range(13)]
    m.line("MCS", *arc, look="measure", text="α")
    return m


# ---------------------------------------------------------------------- tripods


@dataclass
class Rail(Leg):
    """Rods that hang on a carriage. The joint moves on a straight line, its position is the axis value."""

    start: Vec  # joint at the axis value 0
    way: Vec  # unit vector
    back: Vec  # unit vector from the joint to its guide

    def joint(self, q: float) -> Vec:
        return self.start + q * self.way


class TripodParams(MachineParams):
    low: float = extra("Achse von", 420, "kleinster Wert der drei Achsen, bestimmt die Schienenlänge")
    high: float = extra("Achse bis", 800, "größter Wert der drei Achsen")


def _tripod(
    name: str, p: TripodParams, rails: list[Rail], cardan: tuple[float, float], s: float, back: float
) -> tuple[Machine, float]:
    """The machine without its base, and the width of its guides.

    back: distance of the guides from the lines on which the joints move.
    """
    if p.high <= p.low:
        raise ValueError("„Achse bis“ muss größer sein als „Achse von“")
    m = Machine(name, p)
    m.view = VIEW
    gap = 30 * s
    for k, r in enumerate(rails, 1):
        at = basis(r.back, np.cross(r.way, r.back), r.way, r.start)
        m.part(f"M{k}", at=at, axis=lin(so.Z, p.low, p.high))
        m.line("MCS", *(r.joint(q) + back * r.back for q in (p.low, p.high)), look="base")
        m.line(f"M{k}", (back, 0, 0), (0, 0, 0), look="plate")
        m.line(f"M{k}", (0, -gap, 0), (0, gap, 0), look="plate")
        m.tag(f"M{k}", (back, 0, 0))
    rods = _carry(m, rails, lambda q: [r.joint(v) for r, v in zip(rails, q, strict=True)], gap, s, cardan)
    w = 44 * s  # of the guides

    def draw() -> dict[str, pt.Bodies]:
        result = {name: [], **rods()}
        block = [
            *pt.shifted(pt.carriage(w, 64 * s, max(back - 0.62 * w, 6 * s)), x=back - 0.52 * w),
            (so.bolt(9 * s, 2 * gap), so.STEEL),
            (so.bolt(16 * s, 1.1 * w), so.DARK),
        ]
        for k in range(1, 4):
            result[f"M{k}"] = block
        return result

    m.draw = draw
    m.start([p.low + share * (p.high - p.low)] * 3 for share in (0.5, 0.4, 0.3, 0.2, 0.1, 0.0))
    return m, w


class VerticalTripodParams(TripodParams):
    arm: float = number("Arm length", 450, "Gelenk am Schlitten bis Gelenk an der Platte", symbol="L", gt=0)
    x1: float = number("Rail 1 X-position", 250, "Schiene 1", symbol="X1")
    y1: float = number("Rail 1 Y-position", 0, "Schiene 1", symbol="Y1")
    x2: float = number("Rail 2 X-position", -125, "Schiene 2", symbol="X2")
    y2: float = number("Rail 2 Y-position", 216.506, "Schiene 2", symbol="Y2")
    x3: float = number("Rail 3 X-position", -125, "Schiene 3", symbol="X3")
    y3: float = number("Rail 3 Y-position", -216.506, "Schiene 3", symbol="Y3")
    tcp: float = number("TCP displacement", 50, "Mitte der Greiferplatte bis Gelenk", symbol="d", ge=0)
    height: float = height(60)


def vertical_tripod(p: VerticalTripodParams) -> Machine:
    """Tripod with vertical guides, often called linear delta."""
    places = [(p.x1, p.y1), (p.x2, p.y2), (p.x3, p.y3)]
    rails = []
    for x, y in places:
        phi = heading(x, y)
        rails.append(Rail(phi, p.arm, p.tcp, np.array([x, y, 0.0]), np.array(so.Z), polar(phi, 1.0)))
    radius = max(math.hypot(x, y) for x, y in places)
    s = scaled(p.arm + radius, 700)
    back = 62 * s
    m, w = _tripod("Tripod", p, rails, (0.0, 0.0), s, back)
    guides = m.draw

    def draw() -> dict[str, pt.Bodies]:
        result = guides()
        bottom, top = 18 * s, p.height + p.high + 60 * s
        plate = so.cylinder(2 * (radius + back) + 2.4 * w, bottom)
        base = [(so.fillet(plate, 3 * s, lambda e: abs(e.middle[2] - bottom) < 0.01), so.BODY)]
        ends = []
        for r, (x, y) in zip(rails, places, strict=True):
            at = frames.translation([x, y, bottom]) @ frames.rotation(so.Z, r.phi)
            base += pt.placed(pt.rail(top - bottom, w), at @ frames.translation([back, 0, 0]))
            ends.append((at @ [back, 0, top - bottom, 1])[:3])
        base += [pt.beam(ends[k - 1], ends[k], 0.8 * w) for k in range(3)]
        return result | {m.name: base}

    m.draw = draw
    top = [r.joint(p.high) + back * r.back for r in rails]
    m.line("MCS", *top, top[0], look="base")
    m.line("Stab 1a", (0, 0, 0), (0, 0, p.arm), look="rod", text="L")
    m.measure("Flansch", "d", (0, 0, 0), polar(rails[0].phi, p.tcp), (0, 0, -30 * s))
    return m


class InclinedTripodParams(TripodParams):
    arm: float = number("Arm length", 500, "Länge der Stäbe von Gelenk zu Gelenk", symbol="L", gt=0)
    angle: float = number(
        "Rail angle", 45, "Neigung der Schienen gegen die Waagerechte", "°", "ρ", gt=0, lt=90
    )
    shift: float = number("Rail shift", 40, "Abstand der Gelenke von der Schiene", symbol="s", ge=0)
    upper: float = number(
        "Upper cardan length", 20, "Abstand der beiden Achsen im oberen Kardangelenk", symbol="Lo", ge=0
    )
    lower: float = number(
        "Lower cardan length", 20, "Abstand der beiden Achsen im unteren Kardangelenk", symbol="Lu", ge=0
    )
    side: float = number(
        "TCP side length", 90, "Seite des Dreiecks aus den Gelenken an der Greiferplatte", symbol="a", gt=0
    )
    low: float = extra("Achse von", 220, "kleinster Wert der drei Achsen, bestimmt die Schienenlänge", gt=0)
    high: float = extra("Achse bis", 560, "größter Wert der drei Achsen")
    height: float = height(450)


def inclined_tripod(p: InclinedTripodParams) -> Machine:
    """Tripod with guides that rise outwards. 0 is the virtual point where the three guides meet."""
    a = math.radians(p.angle)
    rails = []
    for phi in ring(3):
        way, up = polar(phi, math.cos(a), math.sin(a)), polar(phi, -math.sin(a), math.cos(a))
        # the joints lie below the guide, the origin of the MCS is where their three lines meet
        rails.append(Rail(phi, p.arm, p.side / math.sqrt(3), p.shift * math.tan(a) * way, way, up))
    s = scaled(p.arm + p.high * math.cos(a), 900)
    m, w = _tripod("Tripod schräg", p, rails, (p.upper, p.lower), s, p.shift)
    guides = m.draw

    def draw() -> dict[str, pt.Bodies]:
        result = guides()
        base: pt.Bodies = []
        long = p.high - p.low + 130 * s
        feet, ends = [], []
        for r in rails:
            foot = r.joint(p.low - 65 * s) + p.shift * r.back
            at = basis(r.back, np.cross(r.way, r.back), r.way, foot)
            at = frames.translation([0, 0, p.height]) @ at
            base += pt.placed(pt.rail(long, w), at)
            feet.append(at[:3, 3])
            ends.append((at @ [0, 0, long, 1])[:3])
        base += [pt.beam(ends[k - 1], ends[k], 0.8 * w) for k in range(3)]
        for x, y, z in ends:
            base.append((so.box(0.9 * w, 0.9 * w, z, (x, y, 0)), so.ALU))
            base.append((so.cylinder(1.4 * w, 0.3 * w, (x, y, 0)), so.DARK))
        hub = np.mean(feet, axis=0)
        base += [pt.beam(f, hub, 0.8 * w) for f in feet]
        return result | {m.name: base}

    m.draw = draw
    top = [r.joint(p.high) + p.shift * r.back for r in rails]
    m.line("MCS", *top, top[0], look="base")
    m.line("Stab 1a", (0, 0, 0), (0, 0, p.arm), look="rod", text="L")
    if p.shift:
        m.measure("MCS", "s", rails[0].joint(p.high), top[0], 40 * s * rails[0].way)
    foot = rails[0].joint(p.low) + p.shift * rails[0].back
    m.line("MCS", foot, foot + polar(0, 130 * s), look="helper")
    turn = np.radians(np.linspace(0, p.angle, 9))
    arc = [foot + polar(0, 80 * s * math.cos(t), 80 * s * math.sin(t)) for t in turn]
    m.line("MCS", *arc, look="measure", text="ρ")
    corners = [polar(r.phi, r.tcp) for r in rails]
    m.measure("Flansch", "a", corners[2], corners[0], (0, 0, -30 * s))
    return m
