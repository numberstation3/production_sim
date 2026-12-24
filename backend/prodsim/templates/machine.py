"""Builder for the kinematics of TwinCAT: objects, motion, bodies and a sketch from one description."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import numpy as np
from pydantic import Field

from .. import frames
from .. import solids as so
from ..cad import Asset
from ..frames import Mat
from ..model import Axis, Geometry, Model, Obj, Pose, Vec3
from .base import Built, extra, node
from .mechanics import Unreachable

FRONT, ISO = (0.0, -1.0, 0.0), (0.55, -1.0, 0.45)  # from where the sketch is seen
SOLID = ("arm", "arrow", "x", "y", "z")  # texts of the sketch keep away from these lines

Values = Sequence[float]  # positions of the axes M1, M2, ...


def height(default: float) -> Any:
    return extra("Höhe", default, "Aufstellfläche bis zum Ursprung des MCS", symbol="Höhe", ge=0)


class MachineParams(Model):
    """What all kinematics have in addition to the dimensions of the transformation."""

    height: float = height(300)
    body: bool = Field(True, title="Einfache Geometrie", description="Aus, wenn eigene CAD-Daten kommen")


WRIST = (-360, 360)  # usual range of an axis that turns the flange
ENDLESS = (None, None)


def rot(direction: Vec3, low: float | None = -180, high: float | None = 180, value: float = 0.0) -> Axis:
    return Axis(type="rot", dir=direction, min=low, max=high, value=round(value, 6))


def lin(direction: Vec3, low: float, high: float, value: float = 0.0) -> Axis:
    return Axis(type="lin", dir=direction, min=low, max=high, value=round(value, 6))


@dataclass
class Line:
    """A line of the sketch in the frame of an object."""

    of: str
    points: np.ndarray
    look: str  # base, arm, rod, rope, plate, measure
    text: str = ""


class Machine(Built):
    """The objects of a kinematic and how they move together.

    Object 1 is the base, object 2 the origin of the machine coordinates (MCS) of the
    TwinCAT transformation, the last one is the flange. The axes are in the order of the
    motors of the transformation.
    """

    def __init__(self, name: str, p: MachineParams, turn: tuple[float, float, float] = (0.0, 0.0, 0.0)):
        u, v, w = turn
        super().__init__([], self._make_asset if p.body else None)
        self.name = name
        self.view = ISO
        self.lines: list[Line] = []
        self.tags: dict[str, np.ndarray] = {}  # where the names of axes stand, if not at their origins
        # poses of the driven objects relative to their parents, without the motion of an own axis
        self.solve: Callable[[Values], dict[str, Mat]] | None = None
        self.draw: Callable[[], dict[str, list[so.Body]]] = dict  # bodies of the objects
        self.sketch_at: Values | None = None  # axes in the sketch, if not at their first values
        self.part(name, "")
        self.part("MCS", name, Pose(z=p.height, u=u, v=v, w=w).mat(), body=False)

    def part(
        self,
        name: str,
        parent: str = "MCS",
        at: Mat = frames.IDENTITY,
        axis: Axis | None = None,
        body: bool | Geometry = True,
    ) -> None:
        """Add an object. at: its frame in the parent, while the axis is at 0."""
        above = next((o.id for o in self.objects if o.name == parent), 0)
        o = Obj(id=len(self.objects) + 1, name=name, parent=above, pose=Pose.of(at), axis=axis)
        if isinstance(body, Geometry):
            o.geometry = body
        elif body and self.asset is not None:
            meshes = [p for p in self.objects if p.geometry and p.geometry.type == "mesh"]
            o.geometry = node(len(meshes) + 1)
        self.objects.append(o)

    def start(self, candidates: Iterable[Values]) -> None:
        """Let the axes stand at the first of these positions that the parts can reach."""
        assert self.solve is not None
        for values in candidates:
            try:
                self.solve(values)
            except Unreachable:
                continue
            for axis, value in zip([o.axis for o in self.objects if o.axis], values, strict=True):
                axis.value = round(float(value), 6)
            return
        raise ValueError("Mit diesen Maßen passen die Teile in keiner Stellung zusammen")

    def _make_asset(self) -> Asset:
        bodies = self.draw()
        names = [o.name for o in self.objects if o.geometry and o.geometry.type == "mesh"]
        return so.asset(self.name, [(name, bodies[name]) for name in names], 0.15)

    def worlds(self, values: Values | None = None) -> dict[str, Mat]:
        """Frames of all objects seen from the base. values: positions of the axes."""
        if values is None:
            values = [o.axis.value for o in self.objects if o.axis]
        driven = self.solve(values) if self.solve else {}
        position = iter(values)
        result: dict[str, Mat] = {}
        for o in self.objects:
            m = driven.get(o.name, o.pose.mat())
            if o.axis:
                m = m @ o.axis.mat(next(position))
            result[o.name] = result[self.objects[o.parent - 1].name] @ m if o.parent else m
        return result

    # ---------------------------------------------------------------- sketch

    def line(self, of: str, *points: Sequence[float], look: str = "arm", text: str = "") -> None:
        self.lines.append(Line(of, np.array(points, dtype=float), look, text))

    def measure(self, of: str, text: str, a: Sequence[float], b: Sequence[float], beside: Vec3 = (0, 0, 0)):
        """Dimension between two points, drawn beside them."""
        a, b, side = (np.array(v, dtype=float) for v in (a, b, beside))
        if side.any():
            for p in (a, b):
                self.lines.append(Line(of, np.array([p, p + 1.1 * side]), "helper"))
        self.lines.append(Line(of, np.array([a + side, b + side]), "measure", text))

    def tag(self, axis: str, at: Sequence[float]) -> None:
        """Another place for the name and the arrow of an axis, in its own frame."""
        self.tags[axis] = np.array(at, dtype=float)

    def sketch(self) -> dict[str, Any]:
        return Sketch(self).result()


class Sketch:
    """Line drawing of a machine for the screen: skeleton, dimensions and directions of the axes."""

    WIDTH, HEIGHT, MARGIN = 360.0, 300.0, 30.0

    def __init__(self, m: Machine):
        self.m = m
        self.world = m.worlds(m.sketch_at)
        out = np.array(m.view) / np.linalg.norm(m.view)
        right = np.cross([0, 0, 1], out)
        right /= np.linalg.norm(right)
        self.screen = np.array([right, -np.cross(out, right)])  # y of the screen points downwards
        lines = [self._flat(line.of, line.points) for line in m.lines]
        points = np.concatenate([*lines, self._flat("MCS", np.zeros((1, 3)))])
        low, high = points.min(axis=0), points.max(axis=0)
        room = np.array([self.WIDTH, self.HEIGHT]) - 2 * self.MARGIN
        self.scale = float(min(room / np.maximum(high - low, 1e-6)))
        self.shift = np.array([self.WIDTH, self.HEIGHT]) / 2 - self.scale * (low + high) / 2
        self.middle = np.array([self.WIDTH, self.HEIGHT]) / 2
        self.paths: list[dict[str, str]] = []
        self.dots: list[list[float]] = []
        self.wanted: list[tuple[str, str, list[np.ndarray]]] = []  # look, text, possible places
        self.taken: list[tuple[float, float, float, float]] = []  # x, y, half of the size there

    def _flat(self, of: str, points: np.ndarray) -> np.ndarray:
        m = self.world[of]
        return (points @ m[:3, :3].T + m[:3, 3]) @ self.screen.T

    def _project(self, of: str, points: np.ndarray) -> np.ndarray:
        return self._flat(of, points) * self.scale + self.shift

    def _path(self, look: str, points: Sequence[np.ndarray]) -> None:
        self.paths.append({"look": look, "d": "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)})
        if look in SOLID:
            for a, b in pairwise(points):
                steps = max(int(np.linalg.norm(b - a) / 5), 1)
                self.taken += [(*(a + (b - a) * k / steps), 2.0, 2.0) for k in range(steps + 1)]

    def _text(self, look: str, text: str, *places: np.ndarray) -> None:
        self.wanted.append((look, text, list(places)))

    def _write(self) -> list[dict[str, Any]]:
        """Each text at the first of its places that is free, otherwise where the least is in its way."""
        result = []
        order = {"axis": 0, "measure": 2}  # the names of the axes choose first
        for look, text, places in sorted(self.wanted, key=lambda w: order.get(w[0], 1)):
            width = 3.4 * len(text) + 1

            def crowd(at: np.ndarray, width: float = width) -> float:
                edge = np.minimum(at, 2 * self.middle - at) - (width, 7)
                total = 100 * float(np.sum(np.maximum(-edge, 0)))
                for x, y, w, h in self.taken:
                    total += max(w + width - abs(at[0] - x), 0) * max(h + 6 - abs(at[1] - y), 0)
                return round(total)

            x, y = (round(float(c), 1) for c in min(places, key=crowd))
            self.taken.append((x, y, width, 6.0))
            result.append({"look": look, "text": text, "x": x, "y": y})
        return result

    def _beside(self, at: np.ndarray, normal: np.ndarray, distance: float) -> np.ndarray:
        """Place for a text next to a line, on the side away from the middle of the picture."""
        n = float(np.linalg.norm(normal))
        normal = normal / n if n > 1e-6 else np.array([0.0, -1.0])
        return at + normal * (distance if normal @ (at - self.middle) >= 0 else -distance)

    def _along(self, a: np.ndarray, b: np.ndarray, distance: float) -> list[np.ndarray]:
        """Places for the name of a line: in its middle or nearer to an end, on both sides."""
        way = b - a
        places = []
        for part, far in ((0.5, 1.0), (0.65, 1.0), (0.35, 1.0), (0.5, 1.7)):
            at = a + part * way
            first = self._beside(at, np.array([-way[1], way[0]]), far * distance)
            places += [first, 2 * at - first]
        return places

    def _arrow(self, look: str, points: np.ndarray) -> None:
        self._path(look, points)
        back = points[-2] - points[-1]
        back = 6 * back / max(float(np.linalg.norm(back)), 1e-6)
        wing = np.array([-back[1], back[0]]) * 0.5
        self._path(look, [points[-1] + back + wing, points[-1], points[-1] + back - wing])

    def result(self) -> dict[str, Any]:
        for line in self.m.lines:
            points = self._project(line.of, line.points)
            if line.look == "measure" and len(points) == 2:
                self._measure(points, line.text)
                continue
            self._path(line.look, points)
            if line.look in ("arm", "rod"):
                self.dots += [[round(float(c), 1) for c in p] for p in (points[0], points[-1])]
            if line.text:
                n = len(points) // 2  # an arc has its name at the middle
                a, b = (points[0], points[-1]) if len(points) == 2 else (points[n - 1], points[n + 1])
                self._text("measure", line.text, *self._along(a, b, 13))
        self._frame()
        for o in self.m.objects:
            if o.axis:
                self._axis(o)
        return {
            "width": self.WIDTH,
            "height": self.HEIGHT,
            "size": self._size(),
            "paths": self.paths,
            "dots": self.dots,
            "texts": self._write(),
        }

    def _size(self) -> list[float]:
        """Room on the floor in X and Y, with the first object in the middle."""
        ways = [
            np.abs(line.points @ m[:3, :3].T + m[:3, 3])
            for line in self.m.lines
            for m in [self.world[line.of]]
        ]
        return [round(2 * float(c)) for c in np.concatenate(ways).max(axis=0)[:2]]

    def _measure(self, points: np.ndarray, text: str) -> None:
        a, b = points
        way = b - a
        length = max(float(np.linalg.norm(way)), 1e-6)
        tick = 4 * np.array([-way[1], way[0]]) / length
        self._path("measure", points)
        for p in points:
            self._path("measure", [p - tick, p + tick])
        ends = [self._beside(p, way, 11) for p in (b, a)]
        self._text("measure", text, *self._along(a, b, 11), *ends)

    def _frame(self) -> None:
        """The machine coordinates."""
        length = 30 / self.scale
        zero = self._project("MCS", np.zeros((1, 3)))[0]
        for name, direction in zip("xyz", np.eye(3), strict=True):
            tip = self._project("MCS", direction[None] * length)[0]
            way = (tip - zero) / max(float(np.linalg.norm(tip - zero)), 1e-6)
            if np.linalg.norm(tip - zero) > 8:
                self._arrow(name, np.array([zero, tip]))
                side = 9 * np.array([-way[1], way[0]])
                self._text(name, name.upper(), tip + 9 * way, tip + side, tip - side)

    def _axis(self, o: Obj) -> None:
        """Name of an axis and an arrow in its positive direction."""
        axis, origin = o.axis, self.m.tags.get(o.name, np.zeros(3))
        assert axis is not None
        z = np.array(axis.dir)
        zero, tip = self._project(o.name, np.array([origin, origin + z * 34 / self.scale]))
        way = tip - zero
        if axis.type == "lin" and np.linalg.norm(way) > 8:
            shift = self._beside(zero, np.array([-way[1], way[0]]), 11) - zero
            start, end = zero + 0.25 * way + shift, zero + 1.25 * way + shift
            self._arrow("arrow", np.array([start, end]))
            ahead = 13 * way / np.linalg.norm(way)
            self._text("axis", o.name, (start + end) / 2 + 1.2 * shift, start - ahead, end + ahead)
            return
        # a circular arrow that starts at the arm
        first = next((line.points for line in self.m.lines if line.of == o.name), None)
        x = first[-1] - first[0] if first is not None else np.eye(3)[int(abs(z[0]) > 0.9)]
        x = x - (x @ z) * z
        x = x if np.linalg.norm(x) > 1e-6 else np.cross(z, np.eye(3)[int(abs(z[0]) > 0.9)])
        x = 24 / self.scale * x / np.linalg.norm(x)
        turn = np.radians(np.linspace(18, 80, 12))[:, None]
        points = self._project(o.name, origin + np.cos(turn) * x + np.sin(turn) * np.cross(z, x))
        if np.linalg.norm(points[-1] - points[0]) > 8:
            self._arrow("arrow", points)
        # away from the middle of the picture if possible, otherwise on another side
        out = self._beside(zero, zero - self.middle, 17) - zero
        turns = [math.radians(a) for a in (0, 45, -45, 90, -90, 135, -135, 180)]
        rounds = [np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) @ out for a in turns]
        self._text("axis", o.name, *(zero + r for r in rounds))


def scaled(value: float, usual: float) -> float:
    """Size of the joints of a machine compared with one of the usual size."""
    return min(max(value / usual, 0.15), 10.0)


def ring(count: int) -> list[float]:
    """Directions in equal steps, in degrees."""
    return [360.0 / count * k for k in range(count)]


def heading(x: float, y: float) -> float:
    return math.degrees(math.atan2(y, x))
