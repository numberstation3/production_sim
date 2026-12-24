"""Data model of a project. Everything in the scene is an object with a number.

The number is also the index in the PLC (GVL_Sim.aObj[n]). What an object can do
depends on its optional parts: geometry, axis, sensor, camera, magazine, mount.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import frames

WORLD = 0  # number of the world, no object

Vec3 = tuple[float, float, float]
Positive = Annotated[float, Field(gt=0)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Pose(Model):
    """Position in mm, orientation in degrees: U, V, W about Z, Y, X."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    u: float = 0.0
    v: float = 0.0
    w: float = 0.0

    def mat(self) -> frames.Mat:
        return frames.pose_to_mat(self.x, self.y, self.z, self.u, self.v, self.w)

    @staticmethod
    def of(m: frames.Mat) -> Pose:
        # rounding keeps the project file readable, 1e-6 mm is far below any CAD tolerance
        return Pose(**dict(zip("xyzuvw", (round(c, 6) + 0.0 for c in frames.mat_to_pose(m)), strict=True)))


class Geometry(Model):
    type: Literal["mesh", "box", "cylinder", "rope"]  # rope: line to the origin of the parent, no solid
    asset: str = ""  # mesh: imported file
    node: int = 0  # mesh: node in the tree of the file, 0 = all of it
    size: Vec3 = (100.0, 100.0, 100.0)  # box: x, y, z; cylinder: diameter, -, height; rope: diameter
    color: str | None = None  # '#rrggbb', None = colours of the file
    offset: Pose = Pose()  # shape relative to the origin of the object


class AxisLink(Model):
    """Where the position of an axis comes from."""

    source: Literal["nc", "plc"] = "nc"
    name: str = ""  # nc: name of the NC axis; plc: symbol of a number or a BOOL
    actual: bool = True  # nc: actual position, else set position


class Axis(Model):
    type: Literal["rot", "lin"]
    dir: Vec3 = (0.0, 0.0, 1.0)  # direction in the frame of the object
    scale: float = 1.0  # position = scale * value + offset (mm or degrees)
    offset: float = 0.0
    min: float | None = None  # range of the real axis; a value from TwinCAT beyond it is reported
    max: float | None = None
    at_min: str = ""  # additional BOOL symbols in the PLC, TRUE at this end of the range, like limit switches
    at_max: str = ""
    # 0 = follows the value at once; else mm/s or deg/s, e.g. a cylinder driven by a BOOL
    speed: Annotated[float, Field(ge=0)] = 0.0
    value: float = 0.0  # position without a link (manual mode)
    link: AxisLink | None = None

    @field_validator("dir")
    @classmethod
    def _unit(cls, d: Vec3) -> Vec3:
        n = float(np.linalg.norm(d))
        if n < 1e-9:
            raise ValueError("direction must not be zero")
        return (d[0] / n, d[1] / n, d[2] / n)

    def mat(self, q: float) -> frames.Mat:
        if self.type == "rot":
            return frames.rotation(self.dir, q)
        return frames.translation([c * q for c in self.dir])


class Sensor(Model):
    """Beam along +X or a box around the origin; reports the objects it touches."""

    type: Literal["beam", "zone"]
    length: Positive = 200.0  # beam
    size: tuple[Positive, Positive, Positive] = (50.0, 50.0, 50.0)  # zone
    types: list[str] = []  # react only to these part types, empty = all
    removes: bool = False  # sink: removes what it detects
    symbol: str = ""  # additional BOOL symbol in the PLC, e.g. an input variable
    invert: bool = False  # the additional symbol is TRUE while nothing is detected


class Camera(Model):
    """Camera for image processing. The frame of the object is the optical one, as in OpenCV and HALCON:

    the origin is the projection centre, Z points in the viewing direction, X to the right and Y down
    in the picture. So the pose of the object is the extrinsic part.
    """

    width: Annotated[int, Field(ge=64, le=5120, multiple_of=8)] = 1440  # px
    height: Annotated[int, Field(ge=64, le=5120, multiple_of=8)] = 1080
    pixel: Positive = 3.45  # size of a pixel in um, only converts the focal length between px and mm
    fx: Positive = 2318.84  # focal length in px
    fy: Positive = 2318.84
    cx: float = 719.5  # principal point in px, 0 is the middle of the first pixel
    cy: float = 539.5
    distortion: tuple[float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 0.0)  # k1, k2, p1, p2, k3
    mono: bool = False
    fps: Annotated[float, Field(ge=0.1, le=60)] = 20.0
    exposure: Annotated[float, Field(ge=0.01, le=100)] = 1.0  # brightness
    light: Annotated[float, Field(ge=0, le=100)] = 0.0  # ring light, 1 = like the sun at the working distance
    noise: Annotated[float, Field(ge=0, le=100)] = 0.0  # standard deviation in grey levels
    distance: Positive = 500.0  # working distance in mm
    port: Annotated[int, Field(ge=0, le=65535)] = 0  # for HTTP and RTSP, the editor replaces 0 by a free one


class Mount(Model):
    """Nominal place of a part in the product."""

    to: str  # part type it belongs to
    pose: Pose = Pose()  # nominal pose relative to that part
    tol_mm: Positive = 0.5
    tol_deg: Positive = 1.0


class Magazine(Model):
    """Magazine, tray or feeder: a grid of places filled with equal parts."""

    nx: Annotated[int, Field(ge=1, le=100)] = 1
    ny: Annotated[int, Field(ge=1, le=100)] = 1
    nz: Annotated[int, Field(ge=1, le=100)] = 1
    dx: float = 50.0
    dy: float = 50.0
    dz: float = 50.0
    pool: Annotated[int, Field(ge=1, le=500)] = 1  # number of parts that exist at all
    auto: bool = True  # refill by itself when it is empty
    delay: Annotated[float, Field(ge=0)] = 0.5  # seconds until the refill

    # what the parts look like
    part_type: str = "Teil"
    geometry: Geometry | None = None
    mount: Mount | None = None
    part_pose: Pose = Pose()  # part relative to its place

    @property
    def places(self) -> int:
        return self.nx * self.ny * self.nz

    def place(self, slot: int) -> frames.Mat:
        """Place of a part, x runs fastest, then y, then z."""
        ix, rest = slot % self.nx, slot // self.nx
        iy, iz = rest % self.ny, rest // self.ny
        return frames.translation([ix * self.dx, iy * self.dy, iz * self.dz]) @ self.part_pose.mat()


class TemplateUse(Model):
    """Template that made this object and others, so its dimensions can be changed later."""

    kind: str
    params: dict[str, float | bool]
    ids: list[int]  # objects in the order of the template
    asset: str = ""


class Obj(Model):
    id: Annotated[int, Field(ge=1, le=65535)]
    name: str
    parent: int = WORLD  # parent in the layout; at runtime AttachedTo replaces it
    pose: Pose = Pose()  # relative to the parent
    ptype: str = ""  # part type, equal parts share it; empty = the name
    ref: int = WORLD  # stPose in the PLC is relative to this object
    stock_of: int | None = None  # belongs to the parts of this magazine
    visible: bool = True
    collide: bool = True
    geometry: Geometry | None = None
    axis: Axis | None = None
    sensor: Sensor | None = None
    camera: Camera | None = None
    magazine: Magazine | None = None
    mount: Mount | None = None
    template: TemplateUse | None = None

    @property
    def part_type(self) -> str:
        return self.ptype or self.name

    @property
    def outputs(self) -> list[tuple[str, str, bool]]:
        """BOOL symbols in the PLC that the simulator writes: what they tell, symbol, inverted."""
        s, a = self.sensor, self.axis
        found = [("detect", s.symbol, s.invert)] if s else []
        found += [("min", a.at_min, False), ("max", a.at_max, False)] if a else []
        return [output for output in found if output[1]]


class AdsConfig(Model):
    enabled: bool = False
    ip: str = "127.0.0.1"  # computer with the TwinCAT router
    net_id: str = "199.4.42.250.1.1"  # AmsNetId of the runtime (default of the usermode runtime)
    local_net_id: str = ""  # own AmsNetId, must match the route in TwinCAT; empty = own IP + .1.1
    nc_port: int = 501
    plc_port: int = 851
    gvl: str = "GVL_Sim"
    cycle_ms: Annotated[int, Field(ge=5, le=1000)] = 10


class Scene(Model):
    version: Literal[1] = 1
    objects: list[Obj] = []
    next_id: int = 1  # numbers are never reused, the PLC program refers to them
    spare: list[int] = []  # except these of former magazine parts, the PLC gets them from the magazine
    collision: bool = True
    # part types that may touch each other
    collision_ignore: list[tuple[str, str]] = []
    ads: AdsConfig = AdsConfig()
    demo: str = ""  # program in demo/stand_in.py that answers at 127.0.0.1 instead of TwinCAT

    @field_validator("demo", mode="before")
    @classmethod
    def _first_demo(cls, v: Any) -> Any:
        return "montage" if v is True else v  # from the time when there was only one

    def get(self, oid: int) -> Obj:
        for o in self.objects:
            if o.id == oid:
                return o
        raise KeyError(oid)
