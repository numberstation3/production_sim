"""Bodies of the machines: arms, rods, motors, rails and frames, all in mm.

Arms lie along X, everything else is made along Z and turned with along().
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from .. import frames
from .. import solids as so
from ..solids import ACCENT, ALU, BODY, DARK, STEEL, Body, Point, TopoDS_Shape
from .mechanics import aim

Bodies = list[Body]


def placed(bodies: Bodies, m: frames.Mat) -> Bodies:
    return [(so.moved(shape, m), color) for shape, color in bodies]


def shifted(bodies: Bodies, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> Bodies:
    return placed(bodies, frames.translation([x, y, z]))


def along(bodies: Bodies, a: Point, b: Point, side: Point | None = None) -> Bodies:
    """Bodies made along Z, put at a and turned towards b. side: where their Y points to."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    if side is None:
        side = so.Y if abs((b - a)[1]) < 0.9 * np.linalg.norm(b - a) else so.X
    return placed(bodies, aim(a, b, np.array(side, dtype=float)))


def upright(bodies: Bodies) -> Bodies:
    """Turn joints about Y into joints about Z."""
    return placed(bodies, frames.rotation(so.X, 90))


# ---------------------------------------------------------------------- links


def arm(length: float, r1: float, r2: float, width: float, color: str = BODY) -> Bodies:
    """Arm along X between two joints that turn about Y, its ends have the radius r1 and r2."""
    sin = (r1 - r2) / length
    cos = math.sqrt(max(1 - sin * sin, 0.0))
    outline = [
        (r1 * sin, r1 * cos),
        (length + r2 * sin, r2 * cos),
        (length + r2 * sin, -r2 * cos),
        (r1 * sin, -r1 * cos),
    ]
    body = so.fuse(so.prism(outline, width), so.bolt(2 * r1, width), so.bolt(2 * r2, width, (length, 0, 0)))
    body = so.fillet(body, 0.12 * width, lambda e: abs(abs(e.middle[1]) - width / 2) < 0.01)
    return [(body, color), (pin(1.2 * r1, width), DARK), (pin(1.2 * r2, width, (length, 0, 0)), DARK)]


def pin(d: float, width: float, at: Point = (0, 0, 0)) -> TopoDS_Shape:
    """The two visible ends of a joint about Y in a part with this width."""
    return so.cut(so.bolt(d, 1.08 * width, at), so.bolt(d + 1, width, at))


def rod(length: float, d: float, ball: float = 0.0) -> Bodies:
    """Rod along Z between two joints. ball: diameter of ball joints, 0 = none."""
    balls = [(so.sphere(ball, (0, 0, z)), DARK) for z in (0, length)] if ball else []
    return [(so.cylinder(d, length), STEEL), *balls]


def fork(length: float, d: float, width: float) -> Bodies:
    """Piece of a cardan joint along Z: it turns about Y at its start and about X at its end."""
    if length < 0.5:
        return [(so.bolt(d, width), DARK)]
    return [
        (so.cylinder(0.7 * d, length), DARK),
        (so.bolt(d, width), DARK),
        (
            so.moved(so.bolt(d, 1.2 * d), frames.translation([0, 0, length]) @ frames.rotation(so.Z, 90)),
            STEEL,
        ),
    ]


# ---------------------------------------------------------------------- drives


def motor(d: float, length: float) -> Bodies:
    """Motor with gear along Z, the gear starts at the origin."""
    side = 0.86 * d
    return [
        (so.cylinder(d, 0.3 * length), STEEL),
        (so.plate(side, side, 0.6 * length, 0.14 * d, (0, 0, 0.3 * length)), DARK),
        (so.plate(0.92 * side, 0.92 * side, 0.1 * length, 0.12 * d, (0, 0, 0.9 * length)), ACCENT),
    ]


def rail(length: float, w: float) -> Bodies:
    """Linear guide along Z from the origin. The carriage runs on the side -X at x = -w / 2."""
    profile = so.box(w, w, length, (0.1 * w, 0, 0))
    grooves = [so.box(0.12 * w, 0.16 * w, length + 2, (0.6 * w, y * 0.25 * w, -1)) for y in (-1, 1)]
    end = 0.25 * w
    return [
        (so.cut(profile, *grooves), ALU),
        (so.box(0.16 * w, 0.36 * w, length, (-0.44 * w, 0, 0)), STEEL),
        (so.plate(1.25 * w, 1.15 * w, end, 0.1 * w, (0.05 * w, 0, -end)), DARK),
        (so.plate(1.25 * w, 1.15 * w, end, 0.1 * w, (0.05 * w, 0, length)), DARK),
    ]


def carriage(w: float, height: float, depth: float) -> Bodies:
    """Carriage for a rail with the width w, centred at the origin; it reaches from x = 0 to -depth."""
    block = so.plate(height, 1.1 * w, depth, 0.12 * w, (0, 0, 0))
    turned = frames.rotation(so.Y, -90)  # its thickness along -X, its height along Z
    return [(so.moved(block, turned), BODY)]


def barrel(length: float, d: float) -> Bodies:
    """Housing of an electric cylinder along Z with a ball joint at the origin."""
    return [
        (so.sphere(1.05 * d), STEEL),
        (so.cylinder(d, length - 0.5 * d, (0, 0, 0.5 * d)), DARK),
        (so.cylinder(1.12 * d, 0.3 * d, (0, 0, length - 0.3 * d)), ACCENT),
    ]


def piston(length: float, d: float) -> Bodies:
    """Its rod: the ball joint is the origin, the rod lies below it along -Z."""
    return [(so.cylinder(0.5 * d, length, (0, 0, -length)), STEEL), (so.sphere(0.95 * d), STEEL)]


# ---------------------------------------------------------------------- frames


def beam(a: Point, b: Point, w: float, color: str = ALU) -> Body:
    """Square profile between two points."""
    length = float(np.linalg.norm(np.subtract(b, a)))
    return along([(so.box(w, w, length), color)], a, b)[0]


def stand(x: float, y: float, height: float, w: float, legs: Sequence[tuple[int, int]] = ()) -> Bodies:
    """Frame of profiles, its upper side is at the height. legs: corners with a leg, default all four."""
    corners = legs or [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]
    x, y, foot = x / 2, y / 2, 0.35 * w
    result: Bodies = []
    for sx, sy in corners:
        result.append((so.box(w, w, height - foot, (sx * x, sy * y, foot)), ALU))
        result.append((so.cylinder(1.3 * w, foot, (sx * x, sy * y, 0)), DARK))
    for sy in (-1, 1) if y else (0,):
        result.append((so.box(2 * x - w, w, w, (0, sy * y, height - w)), ALU))
    for sx in (-1, 1) if y else ():
        result.append((so.box(w, 2 * y - w, w, (sx * x, 0, height - w)), ALU))
    return result


def flange(d: float, t: float) -> Bodies:
    """Disc along Z that ends at the origin, with a mark in the direction of X."""
    holes = [
        so.cylinder(0.1 * d, t, (0.33 * d * math.cos(a), 0.33 * d * math.sin(a), -0.5 * t))
        for a in (math.radians(45 + 90 * k) for k in range(4))
    ]
    disc = so.cut(so.cylinder(d, t, (0, 0, -t)), *holes, so.cylinder(0.25 * d, t, (0, 0, -0.5 * t)))
    return [(disc, DARK), (so.box(0.08 * d, 0.06 * d, 0.7 * t, (0.485 * d, 0, -0.85 * t)), ACCENT)]
