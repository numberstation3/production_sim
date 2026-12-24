"""Frame math on 4x4 matrices.

Units: mm and degrees. Orientation U, V, W = rotation about Z, Y, X:
R = Rz(U) * Ry(V) * Rx(W). This is the TwinCAT default (DIN 9300, Z, Y', X'')
and the order of the pose types in the PLC (ST_SimPose).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

Mat = np.ndarray

IDENTITY = np.eye(4)
IDENTITY.setflags(write=False)


def pose_to_mat(x: float, y: float, z: float, u: float, v: float, w: float) -> Mat:
    cu, su = np.cos(np.radians(u)), np.sin(np.radians(u))
    cv, sv = np.cos(np.radians(v)), np.sin(np.radians(v))
    cw, sw = np.cos(np.radians(w)), np.sin(np.radians(w))
    return np.array(
        [
            [cu * cv, cu * sv * sw - su * cw, cu * sv * cw + su * sw, x],
            [su * cv, su * sv * sw + cu * cw, su * sv * cw - cu * sw, y],
            [-sv, cv * sw, cv * cw, z],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def mat_to_pose(m: Mat) -> tuple[float, float, float, float, float, float]:
    """Inverse of pose_to_mat, v in [-90, 90], u and w in (-180, 180]."""
    cv = float(np.hypot(m[0, 0], m[1, 0]))
    v = np.degrees(np.arctan2(-m[2, 0], cv))
    if cv > 1e-9:
        u = np.degrees(np.arctan2(m[1, 0], m[0, 0]))
        w = np.degrees(np.arctan2(m[2, 1], m[2, 2]))
    else:  # v = +-90 deg: u and w turn about the same axis, so u = 0
        u = 0.0
        w = np.degrees(np.arctan2(-m[1, 2], m[1, 1]))
    return float(m[0, 3]), float(m[1, 3]), float(m[2, 3]), float(u), float(v), float(w)


def inv(m: Mat) -> Mat:
    r = np.eye(4)
    r[:3, :3] = m[:3, :3].T
    r[:3, 3] = -m[:3, :3].T @ m[:3, 3]
    return r


def translation(d: Sequence[float]) -> Mat:
    m = np.eye(4)
    m[:3, 3] = d
    return m


def rotation(axis: Sequence[float], deg: float) -> Mat:
    """Rotation about a unit vector through the origin (Rodrigues)."""
    x, y, z = axis
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    t = 1.0 - c
    m = np.eye(4)
    m[:3, :3] = [
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
    ]
    return m


def rotation_angle(m: Mat) -> float:
    """Angle of the rotation part in degrees, 0..180."""
    c = (m[0, 0] + m[1, 1] + m[2, 2] - 1.0) / 2.0
    return float(np.degrees(np.arccos(np.clip(c, -1.0, 1.0))))


def quaternions(m: np.ndarray) -> np.ndarray:
    """Matrices (n, 4, 4) -> quaternions (n, 4) as x, y, z, w (order of three.js)."""
    r = m[:, :3, :3]
    xx, yy, zz = r[:, 0, 0], r[:, 1, 1], r[:, 2, 2]
    # squares of the four components times 4, take the largest one as the divisor
    q2 = np.stack([1 + xx - yy - zz, 1 - xx + yy - zz, 1 - xx - yy + zz, 1 + xx + yy + zz], axis=1)
    k = np.argmax(q2, axis=1)
    a, b, c = r[:, 2, 1], r[:, 0, 2], r[:, 1, 0]
    d, e, f = r[:, 1, 2], r[:, 2, 0], r[:, 0, 1]
    candidates = np.stack(
        [
            np.stack([q2[:, 0], c + f, b + e, a - d], axis=1),
            np.stack([c + f, q2[:, 1], a + d, b - e], axis=1),
            np.stack([b + e, a + d, q2[:, 2], c - f], axis=1),
            np.stack([a - d, b - e, c - f, q2[:, 3]], axis=1),
        ],
        axis=1,
    )
    q = candidates[np.arange(len(m)), k]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def matrices(pos: np.ndarray, quat: np.ndarray) -> np.ndarray:
    """Positions (n, 3) and quaternions (n, 4) -> matrices (n, 4, 4)."""
    x, y, z, w = np.asarray(quat, float).T
    m = np.zeros((len(pos), 4, 4))
    m[:, 0, :3] = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], axis=1)
    m[:, 1, :3] = np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], axis=1)
    m[:, 2, :3] = np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], axis=1)
    m[:, :3, 3] = pos
    m[:, 3, 3] = 1
    return m
