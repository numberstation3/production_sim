"""Simple devices and objects: axes, gripper, table, sensors, material."""

from __future__ import annotations

import math
from typing import Any

from pydantic import Field

from .. import solids as so
from ..model import Axis, Camera, Geometry, Magazine, Model, Obj, Pose, Sensor
from .base import Built, node, number

# ---------------------------------------------------------------------- linear axis


class LinearParams(Model):
    stroke: float = number("Hub", 600, "Verfahrweg des Schlittens", gt=0)
    carriage: float = number("Schlittenlänge", 120, "in Fahrtrichtung", gt=0)
    width: float = number("Breite", 100, "quer zur Fahrtrichtung", gt=0)
    height: float = number("Höhe", 80, "Montagefläche bis Oberkante Schlitten", gt=0)


def linear(p: LinearParams) -> Built:
    """Linear axis along X. The carriage stands at the origin when the axis is at 0."""
    w, h = p.width, p.height
    end = 0.14 * h + 6  # thickness of the end plates
    length = p.stroke + p.carriage + 20
    x0 = p.stroke / 2
    top = 0.22 * h  # carriage plate
    rail = 0.16 * h
    profile = h - top - rail
    profile_body = so.box(length, 0.8 * w, profile, (x0, 0, 0))
    grooves = [
        so.box(length + 2, 0.06 * w, 0.14 * profile, (x0, y * 0.38 * w, z * profile))
        for y in (-1, 1)
        for z in (0.22, 0.6)
    ]
    rails = [so.box(length, 0.1 * w, rail + 0.1, (x0, y * 0.27 * w, profile - 0.1)) for y in (-1, 1)]
    belt = so.box(length, 0.22 * w, 0.3 * rail, (x0, 0, profile))
    x1, x2 = x0 - length / 2 - end / 2, x0 + length / 2 + end / 2
    plates = [so.plate(end, 0.9 * w, h - 0.6 * top, 0.2 * end, (x, 0, 0)) for x in (x1, x2)]
    motor_d = 0.62 * h
    motor_at = x2 + end / 2
    motor = so.plate(
        1.5 * motor_d, motor_d, motor_d, 0.12 * motor_d, (motor_at + 0.75 * motor_d, 0, 0.12 * h)
    )
    cap = so.plate(
        0.45 * motor_d,
        0.94 * motor_d,
        0.94 * motor_d,
        0.12 * motor_d,
        (motor_at + 1.72 * motor_d, 0, 0.14 * h),
    )
    base = [
        (so.cut(profile_body, *grooves), so.ALU),
        *((r, so.STEEL) for r in rails),
        (belt, so.DARK),
        *((e, so.DARK) for e in plates),
        (motor, so.DARK),
        (cap, so.ACCENT),
    ]
    slab = so.plate(p.carriage, w, 0.72 * top, min(8.0, 0.1 * w), (0, 0, -0.72 * top))
    slab = so.fillet(slab, 0.06 * top, lambda e: abs(e.middle[2]) < 0.01)
    drill = [
        so.cylinder(0.07 * w, top, (x * 0.36 * p.carriage, y * 0.36 * w, -0.4 * top))
        for x in (-1, 1)
        for y in (-1, 1)
    ]
    shoes = [
        so.box(
            0.3 * p.carriage,
            0.24 * w,
            rail + 0.24 * top,
            (x * 0.3 * p.carriage, y * 0.27 * w, -top - 0.9 * rail),
        )
        for x in (-1, 1)
        for y in (-1, 1)
    ]
    shoes = [
        so.cut(s, so.box(p.carriage, 0.11 * w, rail, (0, y * 0.27 * w, -top - rail)))
        for s, y in zip(shoes, (-1, 1, -1, 1), strict=True)
    ]
    objects = [
        Obj(id=1, name="Linearachse", geometry=node(1)),
        Obj(
            id=2,
            name="Schlitten",
            parent=1,
            pose=Pose(z=h),
            axis=Axis(type="lin", dir=so.X, min=0, max=p.stroke),
            geometry=node(2),
        ),
    ]
    carriage = [(so.cut(slab, *drill), so.BODY), *((s, so.DARK) for s in shoes)]
    return Built(objects, lambda: so.asset("Linearachse", [("Profil", base), ("Schlitten", carriage)]))


# ---------------------------------------------------------------------- rotary table


class RotaryParams(Model):
    diameter: float = number("Durchmesser", 400, "Drehteller", gt=0)
    height: float = number("Höhe", 120, "Montagefläche bis Oberkante Teller", gt=0)


def rotary(p: RotaryParams) -> Built:
    """Rotary indexing table, the axis turns about Z."""
    d, h = p.diameter, p.height
    disc = min(0.16 * h, 0.08 * d)
    housing = so.fuse(so.plate(0.62 * d, 0.62 * d, 0.55 * h, 0.05 * d), so.cylinder(0.4 * d, h - disc - 2))
    ring = so.cylinder(0.42 * d, 0.05 * h, (0, 0, 0.75 * h))
    table = so.fillet(so.cylinder(d, disc, (0, 0, -disc)), 0.12 * disc, lambda e: abs(e.middle[2]) < 0.01)
    holes = [
        so.cylinder(0.02 * d + 2, 2 * disc, (0.42 * d * math.cos(a), 0.42 * d * math.sin(a), -1.5 * disc))
        for a in (math.radians(45 * k) for k in range(8))
    ]
    mark = so.box(0.05 * d, 0.012 * d, 0.6, (0.46 * d, 0, 0))
    objects = [
        Obj(id=1, name="Rundtisch", geometry=node(1)),
        Obj(id=2, name="Teller", parent=1, pose=Pose(z=h), axis=Axis(type="rot", dir=so.Z), geometry=node(2)),
    ]
    parts = [
        ("Gehäuse", [(housing, so.DARK), (ring, so.ACCENT)]),
        ("Teller", [(so.cut(table, *holes), so.ALU), (mark, so.ACCENT)]),
    ]
    return Built(objects, lambda: so.asset("Rundtisch", parts))


# ---------------------------------------------------------------------- gripper


class GripperParams(Model):
    stroke: float = number("Hub je Finger", 10, gt=0)
    opening: float = number("Öffnung", 40, "lichte Weite im geöffneten Zustand", gt=0)
    length: float = number("Fingerlänge", 45, ge=20)
    speed: float = number("Schließgeschwindigkeit", 100, "0 = folgt direkt der Achse", "mm/s", ge=0)


def gripper(p: GripperParams) -> Built:
    """Parallel gripper along +Z of its frame. Value 0 = open, 1 = closed (BOOL or cylinder)."""
    span = p.opening + 2 * p.stroke
    body_x, body_y = 44.0, max(span + 30, 70.0)
    body = so.plate(body_x, body_y, 46, 6, (0, 0, 10))
    body = so.fillet(body, 2, lambda e: abs(e.middle[2] - 56) < 0.01)
    slot = so.box(16, body_y + 2, 8, (0, 0, 50))
    adapter = so.cylinder(50, 10)
    tcp = 56 + p.length
    objects = [Obj(id=1, name="Greifer", geometry=node(1))]
    fingers = []
    for k, (name, side) in enumerate((("Finger links", 1), ("Finger rechts", -1))):
        block = so.box(14, 18, 12, (0, side * 9, 51))
        finger = so.plate(20, 9, tcp - 58, 2, (0, side * 4.5, 58))
        pad = so.box(18, 1.5, 14, (0, side * 0.75, tcp - 14.5))
        finger = so.cut(finger, so.box(22, 1.5, 16, (0, side * 0.75, tcp - 15)))
        # the frame of the finger lies in the middle of its gripping face
        shape = [
            (so.moved(b, so.frames.translation([0, 0, -tcp + 7])), c)
            for b, c in ((block, so.DARK), (finger, so.STEEL), (pad, so.ACCENT))
        ]
        fingers.append((name, shape))
        objects.append(
            Obj(
                id=2 + k,
                name=name,
                parent=1,
                pose=Pose(y=side * p.opening / 2, z=tcp - 7),
                axis=Axis(type="lin", dir=(0, -side, 0), scale=p.stroke, min=0, max=p.stroke, speed=p.speed),
                geometry=node(2 + k),
            )
        )
    objects.append(Obj(id=4, name="TCP", parent=1, pose=Pose(z=tcp - 7)))
    parts = [("Greifer", [(so.cut(body, slot), so.DARK), (adapter, so.ALU)]), *fingers]
    return Built(objects, lambda: so.asset("Greifer", parts))


# ---------------------------------------------------------------------- table


class TableParams(Model):
    x: float = number("Länge X", 1200, gt=0)
    y: float = number("Breite Y", 800, gt=0)
    height: float = number("Höhe", 800, "Boden bis Tischplatte", gt=0)


def table(p: TableParams) -> Built:
    """Work table. Its origin is the middle of the table top."""
    top = min(30.0, 0.2 * p.height)
    leg = min(45.0, 0.1 * p.x, 0.1 * p.y)
    slab = so.fillet(so.plate(p.x, p.y, top, 6, (0, 0, -top)), 1.5, lambda e: abs(e.middle[2]) < 0.01)
    foot = min(30.0, 0.1 * p.height)
    length = p.height - top - foot
    bodies = [(slab, so.BODY)]
    x, y = p.x / 2 - leg * 1.2, p.y / 2 - leg * 1.2
    for sx in (-1, 1):
        for sy in (-1, 1):
            bodies.append((so.plate(leg, leg, length, 4, (sx * x, sy * y, -top - length)), so.ALU))
            bodies.append((so.cylinder(0.35 * leg, foot, (sx * x, sy * y, -p.height)), so.STEEL))
            bodies.append((so.cylinder(0.95 * leg, 0.25 * foot, (sx * x, sy * y, -p.height)), so.DARK))
    for z in (-top - leg, -top - 0.8 * length):
        bodies += [(so.box(2 * x - leg, 0.9 * leg, 0.9 * leg, (0, sy * y, z)), so.ALU) for sy in (-1, 1)]
        bodies += [(so.box(0.9 * leg, 2 * y - leg, 0.9 * leg, (sx * x, 0, z)), so.ALU) for sx in (-1, 1)]
    objects = [Obj(id=1, name="Arbeitstisch", pose=Pose(z=p.height), geometry=node(1))]
    return Built(objects, lambda: so.asset("Arbeitstisch", [("Tisch", bodies)]))


# ---------------------------------------------------------------------- simple objects


def _pixels(title: str, default: int) -> Any:
    schema = {"unit": "px"}
    return Field(default, title=title, ge=64, le=5120, multiple_of=8, json_schema_extra=schema)


class BoxParams(Model):
    x: float = number("X", 100, gt=0)
    y: float = number("Y", 100, gt=0)
    z: float = number("Z", 50, gt=0)


class CylinderParams(Model):
    d: float = number("Durchmesser", 50, gt=0)
    h: float = number("Höhe", 50, gt=0)


class BeamParams(Model):
    length: float = number("Reichweite", 200, gt=0)


class ZoneParams(Model):
    x: float = number("X", 100, gt=0)
    y: float = number("Y", 100, gt=0)
    z: float = number("Z", 100, gt=0)


class CameraParams(Model):
    width: int = _pixels("Breite", 1440)
    height: int = _pixels("Höhe", 1080)
    pixel: float = number("Pixelgröße", 3.45, "aus dem Datenblatt der Kamera", "µm", gt=0)
    focal: float = number("Brennweite", 8, "aus dem Datenblatt des Objektivs", gt=0)
    distance: float = number("Arbeitsabstand", 500, "vom Objektiv zum Teil", gt=0)


class MagazineParams(Model):
    nx: int = Field(4, title="Anzahl X", ge=1, le=100)
    ny: int = Field(3, title="Anzahl Y", ge=1, le=100)
    nz: int = Field(1, title="Anzahl Z (Lagen)", ge=1, le=100)
    dx: float = number("Abstand X", 60)
    dy: float = number("Abstand Y", 60)
    dz: float = number("Abstand Z", 30)


class NoParams(Model):
    pass


def box(p: BoxParams) -> Built:
    return Built([Obj(id=1, name="Quader", geometry=Geometry(type="box", size=(p.x, p.y, p.z)))])


def cylinder(p: CylinderParams) -> Built:
    return Built([Obj(id=1, name="Zylinder", geometry=Geometry(type="cylinder", size=(p.d, p.d, p.h)))])


def beam(p: BeamParams) -> Built:
    return Built([Obj(id=1, name="Lichtschranke", sensor=Sensor(type="beam", length=p.length))])


def zone(p: ZoneParams) -> Built:
    return Built([Obj(id=1, name="Bereichssensor", sensor=Sensor(type="zone", size=(p.x, p.y, p.z)))])


def sink(p: ZoneParams) -> Built:
    sensor = Sensor(type="zone", size=(p.x, p.y, p.z), removes=True)
    return Built([Obj(id=1, name="Teilesenke", sensor=sensor)])


def camera(p: CameraParams) -> Built:
    """Looks down from the working distance above the origin."""
    f = round(p.focal / p.pixel * 1000, 3)
    middle = {"cx": (p.width - 1) / 2, "cy": (p.height - 1) / 2}
    size = {"width": p.width, "height": p.height, "pixel": p.pixel, "distance": p.distance}
    return Built(
        [
            Obj(
                id=1,
                name="Kamera",
                pose=Pose(z=p.distance, w=180),
                camera=Camera(fx=f, fy=f, **middle, **size),
            )
        ]
    )


def magazine(p: MagazineParams) -> Built:
    m = Magazine(**p.model_dump(), pool=p.nx * p.ny * p.nz)
    return Built([Obj(id=1, name="Magazin", magazine=m)])


def frame(p: NoParams) -> Built:
    return Built([Obj(id=1, name="Koordinatensystem")])
