"""Geometry of a camera: from points in its frame to pixels and back, with the lens model of OpenCV.

"Straight" points are X / Z and Y / Z in the frame of the camera, "seen" points are the same
after the distortion of the lens. Pixels are (u, v), (0, 0) is the middle of the first one.
"""

from __future__ import annotations

import numpy as np

from ..model import Camera

STEPS = 10  # of the inverse of the distortion, the shader in render.py uses it too


def matrix(c: Camera) -> np.ndarray:
    return np.array([[c.fx, 0.0, c.cx], [0.0, c.fy, c.cy], [0.0, 0.0, 1.0]])


def distort(c: Camera, points: np.ndarray) -> np.ndarray:
    """Straight points (..., 2) -> seen points."""
    k1, k2, p1, p2, k3 = c.distortion
    x, y = points[..., 0], points[..., 1]
    r2 = x * x + y * y
    radial = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
    return np.stack(
        [
            x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x),
            y * radial + 2 * p2 * x * y + p1 * (r2 + 2 * y * y),
        ],
        axis=-1,
    )


def undistort(c: Camera, points: np.ndarray) -> np.ndarray:
    """Seen points (..., 2) -> straight points, by Newton's method."""
    q = np.array(points, float)
    for _ in range(STEPS):
        miss = distort(c, q) - points
        a, b, d = _slope(c, q)
        with np.errstate(divide="ignore", invalid="ignore"):
            det = a * d - b * b
            step = np.stack([d * miss[..., 0] - b * miss[..., 1], a * miss[..., 1] - b * miss[..., 0]], -1)
            q = q - step / det[..., None]
    return q


def _slope(c: Camera, points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Derivatives of distort: dx/dx, dx/dy = dy/dx, dy/dy."""
    k1, k2, p1, p2, k3 = c.distortion
    x, y = points[..., 0], points[..., 1]
    r2 = x * x + y * y
    radial = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
    change = 2 * (k1 + r2 * (2 * k2 + r2 * 3 * k3))
    return (
        radial + x * x * change + 2 * p1 * y + 6 * p2 * x,
        x * y * change + 2 * p1 * x + 2 * p2 * y,
        radial + y * y * change + 6 * p1 * y + 2 * p2 * x,
    )


def project(c: Camera, points: np.ndarray) -> np.ndarray:
    """Points (..., 3) in the frame of the camera in mm -> pixels (..., 2)."""
    points = np.asarray(points, float)
    return distort(c, points[..., :2] / points[..., 2:]) * (c.fx, c.fy) + (c.cx, c.cy)


def rays(c: Camera, pixels: np.ndarray) -> np.ndarray:
    """Pixels (..., 2) -> directions (..., 3) in the frame of the camera, with Z = 1."""
    seen = (np.asarray(pixels, float) - (c.cx, c.cy)) / (c.fx, c.fy)
    straight = undistort(c, seen)
    return np.concatenate([straight, np.ones((*straight.shape[:-1], 1))], axis=-1)


def field(c: Camera) -> tuple[float, float, float, float]:
    """Straight points that the picture shows: smallest x and y, largest x and y."""
    n = 65
    u, v = np.linspace(-0.5, c.width - 0.5, n), np.linspace(-0.5, c.height - 0.5, n)
    sides = [(u, 0 * u - 0.5), (u, 0 * u + c.height - 0.5), (0 * v - 0.5, v), (0 * v + c.width - 0.5, v)]
    border = np.concatenate([np.stack(s, axis=1) for s in sides])
    r = rays(c, border)
    return (*r[:, :2].min(axis=0).tolist(), *r[:, :2].max(axis=0).tolist())


def check(c: Camera) -> None:
    """A strong distortion folds the picture near its border, such values do not come from a real lens."""
    u, v = np.meshgrid(np.linspace(0, c.width - 1, 33), np.linspace(0, c.height - 1, 33))
    seen = (np.stack([u, v], axis=-1) - (c.cx, c.cy)) / (c.fx, c.fy)
    straight = undistort(c, seen)
    way = straight * np.linspace(0, 1, 9)[:, None, None, None]  # from the middle to each point
    a, b, d = _slope(c, way)
    good = np.isfinite(straight).all() and (a > 0).all() and (a * d - b * b > 0).all()
    if not good or np.abs((distort(c, straight) - seen) * (c.fx, c.fy)).max() > 0.01:
        raise ValueError(
            "Mit dieser Verzeichnung faltet sich das Bild am Rand. Bitte k1, k2, p1, p2 und k3 prüfen, "
            "sie gelten für Punkte bei Z = 1 wie in OpenCV"
        )
