"""Computes pictures of the scene on the graphics card, without a window.

A picture is made in four steps: a tiny one that only tells which part of the scene is visible, the
shadows of the sun in this part, the scene as a pinhole camera sees it, and the sensor, which bends
the picture like the lens and adds brightness and noise.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

import moderngl
import numpy as np

from .. import frames
from ..cad import Asset
from ..model import Camera, Geometry, Obj
from ..motion import EXISTS
from . import lens

NEAR, FAR = 5.0, 50_000.0  # mm, nothing is visible closer or farther away
SHADOW = 2048  # size of the shadow map, a finer one takes most of the time of a picture
GLANCE = (128, 96)  # size of the tiny picture
NOTHING = 1e30  # in the tiny picture where no body is
SHARP = 1.6  # the picture before the lens is that much finer if the lens distorts
SAMPLES = {8: 2e6, 4: 6e6, 2: 16e6}  # per pixel for smooth edges: up to this number of pixels
PLAIN = "#b9c1c9"  # colour of a body without one
FLOOR = "#aeb4b9"
SKY = "#dfe4e8"
SUN = np.array([0.45, -0.7, 1.5]) / math.sqrt(0.45**2 + 0.7**2 + 1.5**2)
ROW = 256  # bodies in one row of the texture with their poses

_POSES = """
uniform sampler2D bodies;
uniform int first;
vec4 pose(int k) {
  int i = first + gl_InstanceID;
  return texelFetch(bodies, ivec2(4 * (i % 256) + k, i / 256), 0);
}
"""

_BODY = (
    "#version 330\n"
    + _POSES
    + """
uniform mat4 view;
in vec3 position; in vec3 normal; in vec3 color;
out vec3 at; out vec3 up; out vec3 paint;
void main() {
  vec4 x = pose(0), y = pose(1), z = pose(2), tint = pose(3), p = vec4(position, 1.0);
  at = vec3(dot(x, p), dot(y, p), dot(z, p));
  up = vec3(dot(x.xyz, normal), dot(y.xyz, normal), dot(z.xyz, normal));
  paint = mix(color, tint.rgb, tint.a);
  gl_Position = view * vec4(at, 1.0);
}"""
)

_LIGHT = """#version 330
uniform sampler2DShadow shadow;
uniform mat4 sun_view;
uniform vec3 sun;
uniform vec3 eye;
uniform float ring;  // ring light, multiplied with the square of the working distance
uniform float texel;  // of the shadow map in mm
uniform vec2 soft;  // step of the samples in the shadow map
in vec3 at; in vec3 up; in vec3 paint;
out vec4 result;

float sunlight(vec3 n) {
  vec3 p = (sun_view * vec4(at + n * 1.5 * texel, 1.0)).xyz * 0.5 + 0.5;
  if (any(lessThan(p.xy, vec2(0.0))) || any(greaterThan(p.xy, vec2(1.0)))) return 1.0;
  float sum = 0.0;
  for (int i = -2; i <= 2; i++)
    for (int k = -2; k <= 2; k++) sum += texture(shadow, vec3(p.xy + soft * vec2(i, k), min(p.z, 1.0)));
  return sum / 25.0;
}

void main() {
  vec3 n = normalize(up), v = eye - at;
  float distance = length(v);
  v /= distance;
  if (dot(n, v) < 0.0) n = -n;
  float day = max(dot(n, sun), 0.0);
  if (day > 0.0) day *= sunlight(n);
  float lamp = ring / (distance * distance);
  float facing = max(dot(n, v), 0.0);
  vec3 room = mix(vec3(0.24, 0.23, 0.22), vec3(0.46, 0.47, 0.48), 0.5 + 0.5 * n.z);
  vec3 light = room + 0.62 * day + 0.62 * lamp * facing;
  float gloss = 0.05 * pow(1.0 - facing, 4.0) + 0.10 * lamp * pow(facing, 60.0);
  gloss += 0.10 * day * pow(max(dot(n, normalize(sun + v)), 0.0), 60.0);
  result = vec4(paint * light + gloss, 1.0);
}"""

_GLANCE = """#version 330
uniform mat3 across;  // to the frame of the sun
in vec3 at; in vec3 up; in vec3 paint;
out vec2 result;
void main() { result = (across * at).xy; }"""

_SHADE = (
    "#version 330\n"
    + _POSES
    + """
uniform mat4 sun_view;
in vec3 position;
void main() {
  vec4 p = vec4(position, 1.0);
  gl_Position = sun_view * vec4(dot(pose(0), p), dot(pose(1), p), dot(pose(2), p), 1.0);
}"""
)

_FULL = """#version 330
void main() {
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(2.0 * p - 1.0, 0.0, 1.0);
}"""

_SENSOR = """#version 330
uniform sampler2D straight;  // the picture without a lens
uniform vec4 field;  // what it shows at Z = 1: x0, y0, x1, y1
uniform vec4 lens;  // fx, fy, cx, cy
uniform float distortion[5];
uniform float exposure;
uniform float noise;  // of the grey levels 0 to 1
uniform bool mono;
uniform uint seed;
out vec4 result;

vec2 undistort(vec2 seen) {  // the same as in lens.py
  float k1 = distortion[0], k2 = distortion[1], p1 = distortion[2], p2 = distortion[3], k3 = distortion[4];
  vec2 q = seen;
  for (int i = 0; i < 10; i++) {
    float r2 = dot(q, q), radial = 1.0 + r2 * (k1 + r2 * (k2 + r2 * k3));
    float change = 2.0 * (k1 + r2 * (2.0 * k2 + r2 * 3.0 * k3));
    vec2 miss = q * radial + 2.0 * vec2(p1, p2) * q.x * q.y + vec2(p2, p1) * (r2 + 2.0 * q * q) - seen;
    float a = radial + q.x * q.x * change + 2.0 * p1 * q.y + 6.0 * p2 * q.x;
    float b = q.x * q.y * change + 2.0 * p1 * q.x + 2.0 * p2 * q.y;
    float d = radial + q.y * q.y * change + 6.0 * p1 * q.y + 2.0 * p2 * q.x;
    q -= vec2(d * miss.x - b * miss.y, a * miss.y - b * miss.x) / (a * d - b * b);
  }
  return q;
}

vec3 chance(uvec3 v) {  // pcg3d by Jarzynski and Olano, equally distributed in 0 to 1
  v = v * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  return (vec3(v) + 0.5) / 4294967296.0;
}

void main() {
  vec2 pixel = gl_FragCoord.xy - 0.5;  // the first row of the target is the top of the picture
  vec2 q = undistort((pixel - lens.zw) / lens.xy);
  vec3 c = texture(straight, (q - field.xy) / (field.zw - field.xy)).rgb * exposure;
  if (mono) c = vec3(dot(c, vec3(0.2126, 0.7152, 0.0722)));
  c = clamp(c, 0.0, 1.0);
  c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  if (noise > 0.0) {
    vec3 a = chance(uvec3(pixel, seed)), b = chance(uvec3(pixel, seed + 1u));
    vec3 normal = sqrt(-2.0 * log(a)) * cos(6.2831853 * b);
    c += noise * (mono ? normal.rrr : normal);
  }
  result = vec4(c, 1.0);
}"""


@dataclass
class Shape:
    """A mesh on the graphics card."""

    lit: moderngl.VertexArray
    glance: moderngl.VertexArray  # for the tiny picture
    dark: moderngl.VertexArray  # for the shadow
    buffers: list[moderngl.Buffer]
    points: np.ndarray
    corners: np.ndarray  # of the box around it, (8, 4)

    def release(self) -> None:
        for x in (self.lit, self.glance, self.dark, *self.buffers):
            x.release()


@dataclass
class Targets:
    """What a camera draws into."""

    scene: moderngl.Framebuffer
    straight: moderngl.Texture
    resolved: moderngl.Framebuffer
    sensor: moderngl.Framebuffer
    parts: list = field(default_factory=list)

    def release(self) -> None:
        for x in (self.scene, self.resolved, self.sensor, *self.parts):
            x.release()


Key = tuple  # what a mesh is made of


class Renderer:
    """Must always be used in the same thread."""

    def __init__(self) -> None:
        self.ctx = ctx = _context()
        self.name = ctx.info["GL_RENDERER"]
        self._light = ctx.program(_BODY, _LIGHT)
        self._glance = ctx.program(_BODY, _GLANCE)
        self._shade = ctx.program(_SHADE, "#version 330\nvoid main() {}")
        self._sensor = ctx.program(_FULL, _SENSOR)
        self._full = ctx.vertex_array(self._sensor, [])
        self._map = ctx.depth_texture((SHADOW, SHADOW))
        self._map.compare_func, self._map.repeat_x, self._map.repeat_y = "<=", False, False
        self._sun = ctx.framebuffer(depth_attachment=self._map)
        self._tiny = ctx.framebuffer(
            [ctx.renderbuffer(GLANCE, 2, dtype="f4")], ctx.depth_renderbuffer(GLANCE)
        )
        self._shapes: dict[Key, Shape] = {}
        self._targets: dict[tuple, Targets] = {}
        self._poses: moderngl.Texture | None = None
        self._seed = 0
        self.show([], {})

    # ---------------------------------------------------------------- scene

    def show(self, objects: Iterable[Obj], assets: Mapping[str, Asset]) -> None:
        """Take over the bodies of a scene. assets: all files it uses, with their colours."""
        bodies: list[tuple[Key, int, int, np.ndarray, tuple]] = []  # shape, object, rope to, pose, colour
        for o in objects:
            g = o.geometry
            if g is None or not o.visible:
                continue
            tint = (
                (0.0, 0.0, 0.0, 0.0)
                if g.type == "mesh" and not g.color
                else (*_linear(g.color or PLAIN), 1.0)
            )
            for key, mat in _meshes(g, assets):
                bodies.append((key, o.id, o.parent if g.type == "rope" else -1, g.offset.mat() @ mat, tint))
        floor = ("floor",)
        bodies.append((floor, 0, -1, np.eye(4), (*_linear(FLOOR), 1.0)))
        bodies.sort(key=lambda b: b[0])
        used = {b[0] for b in bodies}
        for key in [k for k in self._shapes if k not in used]:
            self._shapes.pop(key).release()
        for key in used - self._shapes.keys():
            self._shapes[key] = self._upload(*_mesh(key, assets))
        self._order = sorted(used)
        position = {key: k for k, key in enumerate(self._order)}
        self._shape = np.array([position[b[0]] for b in bodies])
        self._object = np.array([b[1] for b in bodies])
        self._rope = np.array([b[2] for b in bodies])
        self._local = np.array([b[3] for b in bodies])
        self._tint = np.array([b[4] for b in bodies], "f4")
        self._corners = np.array([self._shapes[b[0]].corners for b in bodies])
        self._is_floor = np.array([b[0] == floor for b in bodies])
        self._floor: float | None = None  # its height, known with the first picture

    def _upload(
        self, vertices: np.ndarray, normals: np.ndarray, colors: np.ndarray, triangles: np.ndarray
    ) -> Shape:
        data = np.hstack([vertices, normals, colors]).astype("<f4")
        points, index = self.ctx.buffer(data.tobytes()), self.ctx.buffer(triangles.astype("<u4").tobytes())
        lo, hi = vertices.min(axis=0), vertices.max(axis=0)
        corners = [[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        return Shape(
            self.ctx.vertex_array(self._light, [(points, "3f 3f 3f", "position", "normal", "color")], index),
            self.ctx.vertex_array(self._glance, [(points, "3f 24x", "position")], index),
            self.ctx.vertex_array(self._shade, [(points, "3f 24x", "position")], index),
            [points, index],
            vertices,
            np.array(corners),
        )

    # ---------------------------------------------------------------- picture

    def picture(self, camera: Obj, table: np.ndarray) -> np.ndarray:
        """Picture (height, width, 3) or (height, width). table: state of all objects, see Motion."""
        c = camera.camera
        assert c is not None
        numbers = np.minimum(self._object, len(table) - 1)
        there = (
            (table["flags"][numbers] & EXISTS != 0) & (numbers == self._object) & (self._object != camera.id)
        )
        world = frames.matrices(table["pos"], table["quat"])
        shown = np.flatnonzero(there | self._is_floor)
        mats = world[self._object[shown]] @ self._local[shown]
        self._stretch_ropes(shown, mats, world)
        floor = self._is_floor[shown]
        corners = np.einsum("nij,nkj->nki", mats, self._corners[shown])[..., :3]
        if self._floor is None:
            self._floor = self._lowest(shown[~floor], mats[~floor], corners[~floor])
        mats[floor] = frames.translation([0.0, 0.0, self._floor])
        self._write_poses(mats, self._tint[shown])
        count = np.bincount(self._shape[shown], minlength=len(self._order))
        first = np.cumsum(count) - count
        draws = [
            (self._shapes[k], int(n), int(f)) for k, n, f in zip(self._order, count, first, strict=True) if n
        ]

        eye = world[camera.id] if camera.id < len(world) else np.eye(4)
        return self._draw(c, eye, corners[~floor].reshape(-1, 3), draws)

    def _lowest(self, bodies: np.ndarray, mats: np.ndarray, corners: np.ndarray) -> float:
        """Height of the floor: 0, or lower if a body reaches below."""
        result = -1.0  # tolerance
        for k, m, box in zip(bodies, mats, corners, strict=True):
            if box[:, 2].min() < result:
                points = self._shapes[self._order[self._shape[k]]].points
                result = min(result, float((points @ m[2, :3]).min() + m[2, 3]))
        return result if result < -1.0 else 0.0

    def _stretch_ropes(self, shown: np.ndarray, mats: np.ndarray, world: np.ndarray) -> None:
        """Each rope reaches from its own origin to the origin of the object it belongs to."""
        for k in np.flatnonzero(self._rope[shown] >= 0):
            start, end = mats[k, :3, 3], world[self._rope[shown[k]], :3, 3]
            mats[k] = _along(start, end)

    def _write_poses(self, mats: np.ndarray, tints: np.ndarray) -> None:
        rows = -(-len(mats) // ROW)
        if self._poses is None or self._poses.size[1] < rows:
            if self._poses is not None:
                self._poses.release()
            self._poses = self.ctx.texture((4 * ROW, rows), 4, dtype="f4")
            self._poses.filter = (moderngl.NEAREST, moderngl.NEAREST)
        data = np.zeros((self._poses.size[1] * ROW, 4, 4), "<f4")
        data[: len(mats), :3], data[: len(mats), 3] = mats[:, :3], tints
        self._poses.write(data.tobytes())

    def _sun_view(self, across: np.ndarray, bodies: np.ndarray, draws: list) -> tuple[np.ndarray, np.ndarray]:
        """View of the sun on what the camera sees, and the size of this part in mm.

        across: rotation to the frame of the sun, bodies: corners of the boxes around all bodies."""
        self._tiny.use()
        self._tiny.clear(NOTHING, NOTHING, depth=1.0)
        for shape, n, first in draws:
            self._glance["first"] = first
            shape.glance.render(instances=n)
        seen = np.frombuffer(self._tiny.read(components=2, dtype="f4"), "<f4").reshape(-1, 2)
        seen = seen[seen[:, 0] < NOTHING / 2]
        throw = bodies @ across.T  # only there can be a shadow
        lo, hi = np.array([-1.0, -1.0, -1.0]), np.array([1.0, 1.0, 1.0])
        if len(seen) and len(throw):
            lo, hi = throw.min(axis=0) - 1.0, throw.max(axis=0) + 1.0
            # what lies between the points of the tiny picture
            edge = 0.03 * (seen.max(axis=0) - seen.min(axis=0)) + 1.0
            lo[:2] = np.maximum(lo[:2], seen.min(axis=0) - edge)
            hi[:2] = np.maximum(np.minimum(hi[:2], seen.max(axis=0) + edge), lo[:2] + 1.0)
        m = np.eye(4)
        m[:3, :3] = across * (2 / (hi - lo))[:, None]
        m[:3, 3] = -(hi + lo) / (hi - lo)
        return m, hi[:2] - lo[:2]

    def _draw(self, c: Camera, eye: np.ndarray, bodies: np.ndarray, draws: list) -> np.ndarray:
        ctx, light, shade, sensor = self.ctx, self._light, self._shade, self._sensor
        glance = self._glance
        bent = any(c.distortion)
        x0, y0, x1, y1 = lens.field(c)
        scale = SHARP if bent else 1.0
        size = (round((x1 - x0) * c.fx * scale), round((y1 - y0) * c.fy * scale))
        limit = ctx.info["GL_MAX_TEXTURE_SIZE"]
        size = (min(size[0], limit), min(size[1], limit))
        t = self._target(size, (c.width, c.height), 1 if c.mono else 3)
        view = _pinhole(x0, y0, x1, y1) @ frames.inv(eye)

        ctx.enable(moderngl.DEPTH_TEST)
        assert self._poses is not None
        self._poses.use(0)
        for program in (glance, shade, light):
            program["bodies"] = 0
        for program in (glance, light):
            program["view"].write(view.T.astype("<f4").tobytes())
        across = _sun_frame(eye)
        glance["across"].write(across.T.astype("<f4").tobytes())
        sun_view, part = self._sun_view(across, bodies, draws)
        texel = float(part.max()) / SHADOW

        for program in (light, shade):
            program["sun_view"].write(sun_view.T.astype("<f4").tobytes())
        self._sun.use()
        self._sun.clear(depth=1.0)
        for shape, n, first in draws:
            shade["first"] = first
            shape.dark.render(instances=n)

        self._map.use(1)
        light["shadow"] = 1
        light["sun"] = tuple(SUN)
        light["eye"] = tuple(eye[:3, 3])
        light["ring"] = c.light * c.distance**2
        light["texel"] = texel
        light["soft"] = tuple(1.2 * texel / part)
        t.scene.use()
        t.scene.clear(*_linear(SKY), depth=1.0)
        for shape, n, first in draws:
            light["first"] = first
            shape.lit.render(instances=n)
        ctx.copy_framebuffer(t.resolved, t.scene)

        ctx.disable(moderngl.DEPTH_TEST)
        t.straight.use(2)
        sensor["straight"] = 2
        sensor["field"] = (x0, y0, x1, y1)
        sensor["lens"] = (c.fx, c.fy, c.cx, c.cy)
        sensor["distortion"] = c.distortion
        sensor["exposure"], sensor["noise"], sensor["mono"] = c.exposure, c.noise / 255, c.mono
        self._seed = (self._seed + 2) % 2**32
        sensor["seed"] = self._seed
        t.sensor.use()
        self._full.render(vertices=3)
        shape = (c.height, c.width) if c.mono else (c.height, c.width, 3)
        data = t.sensor.read(components=1 if c.mono else 3, alignment=1)
        return np.frombuffer(data, np.uint8).reshape(shape)

    def _target(self, size: tuple[int, int], sensor: tuple[int, int], channels: int) -> Targets:
        key = (size, sensor, channels)
        if key not in self._targets:
            pixels = size[0] * size[1]
            wish = next((n for n, most in SAMPLES.items() if pixels <= most), 0)
            samples = min(self.ctx.max_samples, wish)
            color = self.ctx.renderbuffer(size, 4, samples=samples, dtype="f2")
            depth = self.ctx.depth_renderbuffer(size, samples=samples)
            straight = self.ctx.texture(size, 4, dtype="f2")
            straight.repeat_x = straight.repeat_y = False
            out = self.ctx.renderbuffer(sensor, 1 if channels == 1 else 4)
            self._targets[key] = Targets(
                self.ctx.framebuffer([color], depth),
                straight,
                self.ctx.framebuffer([straight]),
                self.ctx.framebuffer([out]),
                [color, depth, straight, out],
            )
        return self._targets[key]

    def forget_targets(self) -> None:
        """Free the memory of cameras that may have another size now."""
        for t in self._targets.values():
            t.release()
        self._targets = {}


# ---------------------------------------------------------------------- helpers


def _context() -> moderngl.Context:
    """OpenGL without a window. Without a graphics card Mesa computes with the processor."""
    options = (
        {"backend": "egl", "libgl": "libGL.so.1", "libegl": "libEGL.so.1"} if sys.platform == "linux" else {}
    )
    return moderngl.create_context(standalone=True, require=330, **options)


def _sun_frame(eye: np.ndarray) -> np.ndarray:
    """Rotation to a frame that looks along the rays of the sun, turned like the picture of the camera."""
    x = max((eye[:3, 0], eye[:3, 1]), key=lambda a: np.linalg.norm(np.cross(a, SUN)))
    y = np.cross(x, SUN)
    y /= np.linalg.norm(y)
    return np.stack([np.cross(SUN, y), y, -SUN])


def _pinhole(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """From the frame of the camera to OpenGL. The top of the picture is the first row in the memory."""
    return np.array(
        [
            [2 / (x1 - x0), 0, -(x0 + x1) / (x1 - x0), 0],
            [0, 2 / (y1 - y0), -(y0 + y1) / (y1 - y0), 0],
            [0, 0, (FAR + NEAR) / (FAR - NEAR), -2 * FAR * NEAR / (FAR - NEAR)],
            [0, 0, 1, 0],
        ]
    )


def _linear(color: str) -> tuple[float, float, float]:
    """'#rrggbb' -> linear RGB."""
    c = np.array([int(color[k : k + 2], 16) for k in (1, 3, 5)]) / 255
    return tuple(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).tolist())


def _along(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """Pose with Z from start to end, stretched to this length."""
    d = end - start
    length = max(float(np.linalg.norm(d)), 1e-3)
    z = d / length if length > 1e-3 else np.array([0.0, 0.0, 1.0])
    x = np.cross([0.0, 1.0, 0.0] if abs(z[1]) < 0.9 else [1.0, 0.0, 0.0], z)
    x /= np.linalg.norm(x)
    m = np.eye(4)
    m[:3, :4] = np.stack([x, np.cross(z, x), z * length, start], axis=1)
    return m


def _meshes(g: Geometry, assets: Mapping[str, Asset]) -> list[tuple[Key, np.ndarray]]:
    """The meshes of a body with their poses in it."""
    if g.type == "box":
        return [(("box", *g.size), np.eye(4))]
    if g.type != "mesh":
        return [((g.type, g.size[0], g.size[2] if g.type == "cylinder" else 1.0), np.eye(4))]
    if g.asset not in assets:
        return []
    asset, result, todo = assets[g.asset], [], [(g.node, np.eye(4))]
    while todo:
        k, m = todo.pop()
        if asset.nodes[k].mesh is not None:
            result.append((("mesh", g.asset, asset.nodes[k].mesh), m))
        todo += [(n, m @ asset.nodes[n].mat) for n in asset.children(k)]
    return result


def _mesh(key: Key, assets: Mapping[str, Asset]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Vertices, normals, colours and triangles."""
    if key[0] == "mesh":
        m = assets[key[1]].meshes[key[2]]
        return m.vertices, m.normals, m.colors, m.triangles
    if key[0] == "floor":
        v, n, t = _box(60_000.0, 60_000.0, 0.0)
    elif key[0] == "box":
        v, n, t = _box(*key[1:])
    else:
        v, n, t = _cylinder(key[1] / 2, key[2])
    return v, n, np.zeros_like(v), t


def _box(x: float, y: float, z: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Box that stands on the origin."""
    vs, ns, ts = [], [], []
    half = np.array([x, y, z]) / 2
    for axis in range(3):
        for side in (-1.0, 1.0):
            n = np.zeros(3)
            n[axis] = side
            a, b = np.roll(n, 1), np.roll(n, 2)
            corners = [n + i * a + k * b for i, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            ts += [[len(vs) + c for c in t] for t in ((0, 1, 2), (0, 2, 3))]
            vs += [c * half + (0, 0, half[2]) for c in corners]
            ns += [n] * 4
    return np.array(vs), np.array(ns), np.array(ts)


def _cylinder(r: float, h: float, n: int = 64) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cylinder that stands on the origin."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.stack([np.cos(a), np.sin(a), 0 * a], axis=1)
    up = np.array([0.0, 0.0, 1.0])
    low, high = ring * r, ring * r + up * h
    v = np.concatenate([low, high, low, high, [0 * up], [up * h]])
    normals = np.concatenate([ring, ring, np.tile(-up, (n, 1)), np.tile(up, (n, 1)), [-up], [up]])
    k, m = np.arange(n), (np.arange(n) + 1) % n
    sides = [np.stack(t, axis=1) for t in ((k, m, m + n), (k, m + n, k + n))]
    caps = [
        np.stack([m + 2 * n, k + 2 * n, np.full(n, 4 * n)], axis=1),
        np.stack([k + 3 * n, m + 3 * n, np.full(n, 4 * n + 1)], axis=1),
    ]
    return v, normals, np.concatenate([*sides, *caps])
