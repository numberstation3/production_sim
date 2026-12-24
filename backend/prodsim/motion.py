"""Frames with the motion: what browsers, cameras and recordings get from the simulation."""

from __future__ import annotations

import struct
from collections.abc import Iterable
from typing import TYPE_CHECKING

import numpy as np

from . import frames

if TYPE_CHECKING:
    from .sim import State

# Head (type 1, 1 = all objects, number, number of the request it answers, time) and records.
HEAD = struct.Struct("<BBHId")
RECORD = np.dtype(
    [
        ("id", "<u2"),
        ("flags", "<u2"),
        ("parent", "<u2"),
        ("error", "<u2"),
        ("found", "<u2"),
        ("count", "<u2"),
        ("pos", "<f4", (3,)),
        ("quat", "<f4", (4,)),
        ("q", "<f4"),
        ("dev", "<f4"),
    ]
)
EXISTS, ATTACHED, DETECT, COLLISION, MOUNT_OK, IN_POS = 1, 2, 4, 8, 16, 32


def frame(t: float, states: Iterable[State], key: bool, request: int = 0) -> bytes:
    """key: these are all objects."""
    states = list(states)
    r = np.zeros(len(states), RECORD)
    if states:
        world = np.array([s.world for s in states])
        r["pos"], r["quat"] = world[:, :3, 3], frames.quaternions(world)
        values = r[["id", "flags", "parent", "error", "found", "count", "q", "dev"]]
        for k, s in enumerate(states):
            flags = (
                s.exists * EXISTS
                | s.attached * ATTACHED
                | s.detect * DETECT
                | s.collision * COLLISION
                | s.mount_ok * MOUNT_OK
                | s.in_pos * IN_POS
            )
            values[k] = (s.obj.id, flags, s.parent, s.code, s.found, s.count, s.q, s.mount_dev)
    return HEAD.pack(1, key, len(states), request, t) + r.tobytes()


def decode(data: bytes, at: int = 0) -> tuple[float, bool, int, np.ndarray]:
    """Time, all objects?, number of the request, records."""
    _, key, count, request, t = HEAD.unpack_from(data, at)
    return t, bool(key), request, np.frombuffer(data, RECORD, count, at + HEAD.size)


class Motion:
    """Last state of all objects. The table is never changed, only replaced, so any thread can use it."""

    def __init__(self) -> None:
        self.time = 0.0
        self.table = np.zeros(1, RECORD)  # by the number of the object

    def apply(self, data: bytes) -> int:
        """Take over a frame, returns the number of the request it answers."""
        self.time, key, request, records = decode(data)
        size = max(int(records["id"].max(initial=0)) + 1, 1 if key else len(self.table))
        table = np.zeros(size, RECORD)
        if not key:
            table[: len(self.table)] = self.table
        table[records["id"]] = records
        self.table = table
        return request
