"""Closed chains: where the rods of a parallel kinematic meet.

Lengths in mm, angles in degrees, frames as 4x4 matrices like in frames.py.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np

from ..frames import Mat

Vec = np.ndarray

ACCURACY = 1e-7  # mm


class Unreachable(ValueError):
    """The parts of a kinematic cannot follow its axes."""

    def __init__(self, text: str = "Diese Achsstellung ist mit den Maßen der Kinematik nicht möglich"):
        super().__init__(text)


def polar(phi: float, r: float, z: float = 0.0) -> Vec:
    a = math.radians(phi)
    return np.array([r * math.cos(a), r * math.sin(a), z])


def cross(a: Vec, b: Vec) -> Vec:
    """np.cross takes ten times as long for a single pair."""
    (ax, ay, az), (bx, by, bz) = a, b
    return np.array([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx])


def unit(v: Vec) -> Vec:
    n = math.sqrt(v @ v)
    if n < ACCURACY:
        raise Unreachable
    return v / n


def basis(x: Vec, y: Vec, z: Vec, at: Vec) -> Mat:
    """Frame with these axes."""
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, at
    return m


def aim(at: Vec, to: Vec, side: Vec) -> Mat:
    """Frame at a point with Z towards another one, Y as close as possible to the direction side."""
    z = unit(to - at)
    x = unit(cross(side, z))
    return basis(x, cross(z, x), z, at)


def two_circles(a: Vec, ra: float, b: Vec, rb: float) -> tuple[Vec, Vec]:
    """Points of a plane with the distance ra from a and rb from b.

    The first one lies on the left when looking from a to b, the second one on the right.
    """
    way = b[:2] - a[:2]
    d = math.sqrt(way @ way)
    if d < ACCURACY:
        raise Unreachable
    along = (ra * ra - rb * rb + d * d) / (2 * d)
    h2 = ra * ra - along * along
    if h2 < 0:
        raise Unreachable
    ex, h = way / d, math.sqrt(h2)
    foot, left = a[:2] + along * ex, np.array([-ex[1], ex[0]])
    return foot + h * left, foot - h * left


def three_spheres(centers: Sequence[Vec], radii: Sequence[float]) -> tuple[Vec, Vec]:
    """Points with these distances from three centres, on both sides of their plane."""
    (a, b, c), (ra, rb, rc) = centers, radii
    d = math.sqrt((b - a) @ (b - a))
    ex = unit(b - a)
    i = ex @ (c - a)
    ey = unit(c - a - i * ex)
    j = ey @ (c - a)
    x = (ra * ra - rb * rb + d * d) / (2 * d)
    y = (ra * ra - rc * rc + i * i + j * j - 2 * i * x) / (2 * j)
    h2 = ra * ra - x * x - y * y
    if h2 < 0:
        raise Unreachable
    foot, up = a + x * ex + y * ey, math.sqrt(h2) * cross(ex, ey)
    return foot + up, foot - up


def newton(f: Callable[[Vec], Vec], x: Vec) -> Vec:
    """Solution of f(x) = 0 close to x. f gives as many errors in mm as x has numbers."""
    step = 1e-6
    for _ in range(40):
        y = f(x)
        if np.abs(y).max() < ACCURACY:
            return x
        slope = np.array([f(x + d) - y for d in step * np.eye(len(x))]).T / step
        try:
            x = x - np.linalg.solve(slope, y)
        except np.linalg.LinAlgError:
            break
        if not np.isfinite(x).all() or np.abs(x).max() > 1e6:
            break
    raise Unreachable
