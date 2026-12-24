"""Recordings of the live mode and the analysis of the cycle time."""

from __future__ import annotations

import json
import re
import struct
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from .engine import ATTACHED, DETECT, EXISTS, HEAD, RECORD
from .model import Scene
from .sim import Event

GAP = 0.15  # an axis that stands still for a shorter time counts as moving, in seconds
STILL = 1e-3  # change of the position in mm or degrees that counts as a motion

LENGTH = struct.Struct("<I")
NAME = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d")


class Recorder:
    """Writes the frames for the browser into a file, together with the events."""

    def __init__(self, folder: Path, scene: Scene):
        folder.mkdir(parents=True, exist_ok=True)
        self.scene = scene
        self.name = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.path = folder / f"{self.name}.rec"
        self.events: list[Event] = []
        self._file = self.path.open("wb")
        self._begun = False
        self._lock = threading.Lock()

    def frame(self, data: bytes) -> None:
        """Write a frame, the first one must be complete."""
        with self._lock:
            self._begun = self._begun or bool(HEAD.unpack_from(data)[1])
            if self._begun and not self._file.closed:
                self._file.write(LENGTH.pack(len(data)) + data)

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._file.close()
        result = analyse(self.scene, read_frames(self.path), self.events)
        result["name"] = self.name
        self.path.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False), "utf-8")
        return result


def recordings(folder: Path) -> list[dict[str, Any]]:
    result = []
    for path in sorted(folder.glob("*.json"), reverse=True):
        info = json.loads(path.read_text("utf-8"))
        result.append({k: info[k] for k in ("name", "duration", "cycles")})
    return result


def recording_file(folder: Path, name: str) -> Path:
    path = folder / f"{name}.json"
    if not NAME.fullmatch(name) or not path.is_file():
        raise KeyError(name)
    return path


def read_frames(path: Path) -> Iterator[tuple[float, bool, np.ndarray]]:
    data = path.read_bytes()
    at = 0
    while at + LENGTH.size <= len(data):
        size = LENGTH.unpack_from(data, at)[0]
        at += LENGTH.size
        if at + size > len(data):
            return
        _, key, count, _, t = HEAD.unpack_from(data, at)
        yield t, bool(key), np.frombuffer(data, RECORD, count, at + HEAD.size)
        at += size


# ---------------------------------------------------------------------- analysis


def analyse(
    scene: Scene, frames: Iterator[tuple[float, bool, np.ndarray]], events: list[Event]
) -> dict[str, Any]:
    """When does which axis move, where does each part hang, what do the sensors see?

    Times are in seconds since the start of the recording.
    """
    objects = {o.id: o for o in scene.objects}
    axes = {i for i, o in objects.items() if o.axis}
    moving: dict[int, list[list[float]]] = {i: [] for i in axes}
    position: dict[int, float] = {}
    first: np.ndarray | None = None
    start = end = last = 0.0
    for t, _, records in frames:
        if first is None:
            first, start, last = records, t, t
        for r in records:
            i, q = int(r["id"]), float(r["q"])
            if i in axes:
                if abs(q - position.get(i, q)) > STILL:
                    spans = moving[i]
                    if spans and last - start - spans[-1][1] < GAP:
                        spans[-1][1] = t - start
                    else:
                        spans.append([last - start, t - start])
                    position[i] = q
                position.setdefault(i, q)
        end = last = t
    duration = end - start
    inside = [e for e in events if start <= e.t <= end]

    rows = []
    for group in _groups(scene):
        members = [i for i in group["axes"] if moving[i]]
        if members:
            spans = _union([s for i in members for s in moving[i]])
            rows.append({"id": group["id"], "kind": "axis", "spans": spans})
            if len(group["axes"]) > 1:
                rows += [{"id": i, "kind": "axis", "group": group["id"], "spans": moving[i]} for i in members]
    rows += _state_rows("part", first, ATTACHED, inside, ("attach",), ("release", "remove"), start, duration)
    rows += _state_rows("sensor", first, DETECT, inside, ("detect",), ("clear", "remove"), start, duration)
    order = {o.id: k for k, o in enumerate(scene.objects)}
    rows = [r for r in rows if r["id"] in objects]
    kinds = ("axis", "sensor", "part")
    rows.sort(key=lambda r: (kinds.index(r["kind"]), order[r.get("group", r["id"])], "group" in r))
    return {
        "duration": round(duration, 3),
        "cycles": [round(e.t - start, 3) for e in inside if e.kind == "cycle"],
        "collisions": [[round(e.t - start, 3), e.obj, e.other] for e in inside if e.kind == "collision"],
        "names": {i: o.name for i, o in objects.items()},
        "rows": [r | {"spans": [[round(s[0], 3), round(s[1], 3), *s[2:]] for s in r["spans"]]} for r in rows],
    }


def _groups(scene: Scene) -> list[dict[str, Any]]:
    """Axes that belong together: the axes of a template, all others one by one."""
    objects = {o.id: o for o in scene.objects}
    groups: dict[int, list[int]] = {}
    member = {i: o.id for o in scene.objects if o.template for i in o.template.ids}
    for o in scene.objects:
        if o.axis:
            top = member.get(o.id, o.id)
            groups.setdefault(top if top in objects else o.id, []).append(o.id)
    return [{"id": i, "axes": axes} for i, axes in groups.items()]


def _union(spans: list[list[float]]) -> list[list[float]]:
    result: list[list[float]] = []
    for a, b in sorted(spans):
        if result and a - result[-1][1] < GAP:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def _end_product(spans: dict[int, list[list[Any]]], root: int, t: float) -> None:
    """The parts of a removed product have no event of their own."""
    gone = [root]
    for i in gone:  # grows while it runs
        for part, own in spans.items():
            if own[-1][1] is None and own[-1][2] == i:
                own[-1][1] = t
                gone.append(part)


def _state_rows(
    kind: str,
    first: np.ndarray | None,
    flag: int,
    events: list[Event],
    on: tuple[str, ...],
    off: tuple[str, ...],
    start: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Rows of states that begin and end with events. The third value is the other object."""
    spans: dict[int, list[list[Any]]] = {}
    if first is not None:
        other = "parent" if flag == ATTACHED else "found"
        for r in first:
            if r["flags"] & flag and r["flags"] & EXISTS:
                spans[int(r["id"])] = [[0.0, None, int(r[other])]]
    for e in events:
        t = e.t - start
        if e.kind == "remove" and flag == ATTACHED:
            _end_product(spans, e.obj, t)
        running = spans.get(e.obj, [])
        if e.kind in on or e.kind in off:
            if running and running[-1][1] is None:
                running[-1][1] = t
            if e.kind in on:
                spans.setdefault(e.obj, []).append([t, None, e.other])
        elif e.kind == "reset":
            for all_spans in spans.values():
                if all_spans[-1][1] is None:
                    all_spans[-1][1] = t
    for all_spans in spans.values():
        if all_spans[-1][1] is None:
            all_spans[-1][1] = duration
    return [{"id": i, "kind": kind, "spans": s} for i, s in spans.items()]
