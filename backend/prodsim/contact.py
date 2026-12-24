"""Contacts between the objects: collision check and virtual sensors (FCL).

Touching is not a collision. All shapes are made smaller by TOLERANCE for the
collision check, so parts may lie on a table or fit into each other exactly.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import fcl
import numpy as np

from . import frames
from .cad import Asset
from .model import Geometry, Scene, Sensor

TOLERANCE = 0.3  # mm
BEAM_RADIUS = 0.5  # mm
BESIDE = np.array([0.0123, 0.0071, 0.0])  # mm, away from edges that cross the middle of a face


@dataclass(slots=True)
class Shape:
    """Solid in the frame of its object."""

    geom: fcl.CollisionGeometry
    offset: frames.Mat  # FCL solids have their origin in the centre
    center: np.ndarray  # box around it
    half: np.ndarray
    faces: np.ndarray | None = None  # corners of all triangles, FCL knows a mesh as a hollow skin


def _box(size: tuple[float, float, float], offset: frames.Mat, shrink: float) -> Shape:
    x, y, z = (max(c - 2 * shrink, 1e-3) for c in size)
    return _shape(fcl.Box(x, y, z), offset, np.array([x, y, z]) / 2)


def _cylinder(d: float, h: float, offset: frames.Mat, shrink: float) -> Shape:
    r, h = max(d / 2 - shrink, 1e-3), max(h - 2 * shrink, 1e-3)
    return _shape(fcl.Cylinder(r, h), offset, np.array([r, r, h / 2]))


def _shape(geom: fcl.CollisionGeometry, offset: frames.Mat, half: np.ndarray) -> Shape:
    return Shape(geom, offset, offset[:3, 3].copy(), np.abs(offset[:3, :3]) @ half)


def _mesh(v: np.ndarray, t: np.ndarray, shrink: float) -> Shape | None:
    if len(t) == 0:
        return None
    # equal corners become one vertex, then every vertex moves inwards
    _, first, index = np.unique(np.round(v, 4), axis=0, return_index=True, return_inverse=True)
    v, t = v[first], index.reshape(-1)[t]
    normal = np.zeros_like(v)
    face = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    for k in range(3):
        np.add.at(normal, t[:, k], face)
    length = np.linalg.norm(normal, axis=1, keepdims=True)
    v = v - shrink * normal / np.where(length > 0, length, 1.0)
    model = fcl.BVHModel()
    model.beginModel(len(v), len(t))
    model.addSubModel(v, t)
    model.endModel()
    lo, hi = v.min(axis=0), v.max(axis=0)
    return Shape(model, np.eye(4), (lo + hi) / 2, (hi - lo) / 2, v[t])


def _within(faces: np.ndarray) -> bool:
    """Whether the origin lies in a body: up and down, faces close it off equally often.

    faces: corners of the triangles above and below, seen from outside counterclockwise
    """
    x, y, z = np.moveaxis(faces, 2, 0)
    turn = x * np.roll(y, -1, 1) - y * np.roll(x, -1, 1)  # on which side each edge passes the origin
    side = np.where((turn > 0).all(1), 1, np.where((turn < 0).all(1), -1, 0))  # 1 = outside is up
    turn, z, side = turn[side != 0], z[side != 0], side[side != 0]
    height = (np.roll(turn, -1, 1) * z).sum(1) / turn.sum(1)
    above, below = side[height > 0].sum(), -side[height < 0].sum()
    return bool(above == below != 0)


class Shapes:
    """Collision shapes by geometry. Equal parts share one shape."""

    def __init__(self, assets: Mapping[str, Asset]):
        self.assets = assets
        self._cache: dict[str, Shape | None] = {}

    def get(self, g: Geometry) -> Shape | None:
        key = g.model_dump_json(exclude={"color"})
        if key not in self._cache:
            self._cache[key] = self._build(g)
        return self._cache[key]

    def _build(self, g: Geometry) -> Shape | None:
        if g.type == "rope":
            return None
        offset = g.offset.mat()
        if g.type == "mesh":
            asset = self.assets.get(g.asset)
            if asset is None:
                return None
            v, t = asset.triangles(g.node)
            return _mesh(v @ offset[:3, :3].T + offset[:3, 3], t, TOLERANCE)
        h = g.size[2]
        offset = offset @ frames.translation([0, 0, h / 2])  # box and cylinder stand on their origin
        if g.type == "box":
            return _box(g.size, offset, TOLERANCE)
        return _cylinder(g.size[0], h, offset, TOLERANCE)


def _sensor_shape(s: Sensor) -> Shape:
    if s.type == "beam":  # along +X
        offset = frames.translation([s.length / 2, 0, 0]) @ frames.rotation([0, 1, 0], 90)
        return _cylinder(2 * BEAM_RADIUS, s.length, offset, 0.0)
    return _box(s.size, np.eye(4), 0.0)


class ContactWorld:
    def __init__(self, scene: Scene, shapes: Shapes):
        self.ids: list[int] = []
        self.objects: list[fcl.CollisionObject] = []
        self.row: dict[int, int] = {}
        offsets, centers, halves = [], [], []
        self.faces: list[np.ndarray | None] = []
        self.sensors: dict[int, Sensor] = {}
        for o in scene.objects:
            shape = _sensor_shape(o.sensor) if o.sensor else shapes.get(o.geometry) if o.geometry else None
            if shape is None:
                continue
            if o.sensor:
                self.sensors[o.id] = o.sensor
            self.row[o.id] = len(self.ids)
            self.ids.append(o.id)
            self.objects.append(fcl.CollisionObject(shape.geom, fcl.Transform()))
            offsets.append(shape.offset)
            centers.append(shape.center)
            halves.append(shape.half)
            self.faces.append(shape.faces)
        n = len(self.ids)
        self.offset = offsets
        self.center = np.array(centers).reshape(n, 3)
        self.half = np.array(halves).reshape(n, 3)
        self.lo = np.zeros((n, 3))
        self.hi = np.zeros((n, 3))
        self.enabled = np.ones(n, dtype=bool)
        by_id = {o.id: o for o in scene.objects}
        self.solid = np.array([i not in self.sensors and by_id[i].collide for i in self.ids], dtype=bool)
        self.part_type = {o.id: o.part_type for o in scene.objects}
        self.ignore = {frozenset(pair) for pair in scene.collision_ignore}
        self._moved = np.ones(n, dtype=bool)
        self._pairs: set[tuple[int, int]] = set()
        self._request = fcl.CollisionRequest(num_max_contacts=1, enable_contact=False)

    def move(self, i: int, world: frames.Mat) -> None:
        k = self.row.get(i)
        if k is None:
            return
        m = world @ self.offset[k]
        self.objects[k].setTransform(fcl.Transform(m[:3, :3], m[:3, 3]))
        c = world[:3, :3] @ self.center[k] + world[:3, 3]
        h = np.abs(world[:3, :3]) @ self.half[k]
        self.lo[k], self.hi[k] = c - h, c + h
        self._moved[k] = True

    def enable(self, i: int, on: bool) -> None:
        k = self.row.get(i)
        if k is not None and self.enabled[k] != on:
            self.enabled[k] = on
            self._moved[k] = True

    def recheck(self) -> None:
        """Check all pairs again, needed when objects were attached or released."""
        self._moved[:] = True

    def _near(self, k: int) -> np.ndarray:
        """Rows whose boxes overlap the box of row k."""
        return np.all((self.lo <= self.hi[k]) & (self.hi >= self.lo[k]), axis=1) & self.enabled

    def _hit(self, a: int, b: int) -> bool:
        return fcl.collide(self.objects[a], self.objects[b], self._request, fcl.CollisionResult()) > 0

    def _filled(self, k: int, b: int) -> bool:
        """Whether sensor k lies completely in the material of mesh b, away from all its faces."""
        faces = self.faces[b]
        if faces is None or (self.lo[k] < self.lo[b]).any() or (self.hi[k] > self.hi[b]).any():
            return False
        middle = (self.lo[k] + self.hi[k]) / 2 + BESIDE
        needle = fcl.Box(1e-3, 1e-3, 2 * (self.hi[b, 2] - self.lo[b, 2]))
        contacts = fcl.CollisionResult()
        many = fcl.CollisionRequest(num_max_contacts=10_000, enable_contact=True)
        fcl.collide(self.objects[b], fcl.CollisionObject(needle, fcl.Transform(middle)), many, contacts)
        m = self.objects[b].getTransform()
        found = faces[list({c.b1 for c in contacts.contacts})]
        return _within(found @ m.getRotation().T + m.getTranslation() - middle)

    def touched_by_sensor(self, i: int, exclude: set[int]) -> list[int]:
        """Objects in the beam or zone, the nearest one first."""
        k = self.row[i]
        near = self._near(k)
        near[[self.row[s] for s in self.sensors]] = False
        near[[self.row[j] for j in exclude if j in self.row]] = False
        hits = [j for j in np.flatnonzero(near) if self._hit(k, j) or self._filled(k, j)]
        m = self.objects[k].getTransform()
        start = m.getTranslation()
        if self.sensors[i].type == "beam":  # distance along the beam, Z of the cylinder
            beam = m.getRotation()[:, 2]
            hits.sort(key=lambda j: float(beam @ (self.lo[j] + self.hi[j]) / 2))
        else:
            hits.sort(key=lambda j: float(np.linalg.norm((self.lo[j] + self.hi[j]) / 2 - start)))
        return [self.ids[j] for j in hits]

    def collisions(self, together: Callable[[int, int], bool]) -> set[tuple[int, int]]:
        """Pairs that penetrate each other. Only pairs with a moved object are checked again.

        together: objects that belong together, a contact between them does not count.
        """
        moved = np.flatnonzero(self._moved & self.solid)
        self._moved[:] = False
        if len(moved) == 0:
            return set(self._pairs)
        again = {self.ids[k] for k in moved}
        pairs = {p for p in self._pairs if p[0] not in again and p[1] not in again}
        done: set[tuple[int, int]] = set()
        for a in moved:
            if not self.enabled[a]:
                continue
            i = self.ids[a]
            for b in np.flatnonzero(self._near(a) & self.solid):
                j = self.ids[b]
                pair = (min(i, j), max(i, j))
                if i == j or pair in done:
                    continue
                done.add(pair)
                if together(i, j) or frozenset((self.part_type[i], self.part_type[j])) in self.ignore:
                    continue
                if self._hit(a, b):
                    pairs.add(pair)
        self._pairs = pairs
        return set(pairs)
