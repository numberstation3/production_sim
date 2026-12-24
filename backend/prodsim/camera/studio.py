"""Takes the pictures: knows the scene and its motion, computes in own threads."""

from __future__ import annotations

import asyncio
import io
import logging
import urllib.request
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
from PIL import Image

from .. import frames
from ..cad import Asset
from ..model import WORLD, Obj, Pose, Scene
from ..motion import Motion
from . import lens
from .render import Renderer

log = logging.getLogger(__name__)

QUALITY = 95  # of the JPEG pictures
# kinds of single pictures: MIME type, name in Pillow, options
STILLS: dict[str, tuple[str, str, dict[str, Any]]] = {
    "png": ("image/png", "PNG", {"compress_level": 1}),
    "bmp": ("image/bmp", "BMP", {}),
    "jpg": ("image/jpeg", "JPEG", {"quality": QUALITY, "subsampling": "4:4:4"}),
}


class Studio:
    """expose: asks the simulator for its state, the answer comes to move() with this number."""

    def __init__(self, url: str, expose: Callable[[int], Awaitable[None]]) -> None:
        self.url, self._expose = url, expose
        self.problem = ""
        self.scene = Scene()
        self.motion = Motion()
        self._version = 0  # of everything a picture shows
        self._assets: dict[str, Asset] = {}
        self._renderer: Renderer | None = None
        self._drawing = ThreadPoolExecutor(1, "drawing")  # OpenGL wants to stay in one thread
        self._coding = ThreadPoolExecutor(4, "coding")
        self._films: dict[int, tuple[Any, bytes]] = {}  # last picture of each camera with what it shows
        self._requests = 0
        self._waiting: dict[int, asyncio.Future[None]] = {}

    async def load(self, scene: Scene) -> None:
        """Take over a scene. Its motion comes with the next frame."""
        shapes = [o.geometry for o in scene.objects if o.geometry and o.geometry.asset]
        used = {g.asset for g in shapes}
        loop = asyncio.get_running_loop()
        missing = sorted(used - self._assets.keys())
        loaded = await asyncio.gather(*(loop.run_in_executor(self._coding, self._fetch, a) for a in missing))
        assets = {a: self._assets[a] for a in used & self._assets.keys()}
        self._assets = assets | {a: x for a, x in zip(missing, loaded, strict=True) if x is not None}
        await loop.run_in_executor(self._drawing, self._show, scene.objects, self._assets)
        self.scene = scene
        self._version += 1

    def _fetch(self, asset: str) -> Asset | None:
        try:
            files = []
            for kind in ("glb", "json"):
                with urllib.request.urlopen(f"{self.url}/api/assets/{asset}.{kind}", timeout=30) as r:
                    files.append(r.read())
            return Asset.read(*files, looks=True)
        except OSError as e:  # another project may be open already
            log.warning("no file %s: %s", asset, e)
            return None

    def _show(self, objects: list[Obj], assets: dict[str, Asset]) -> None:
        if self._renderer is None:
            try:
                self._renderer = Renderer()
                log.info("pictures by %s", self._renderer.name)
            except Exception as e:
                self.problem = f"Die Grafik für die Kamerabilder startet nicht: {e}"
                log.exception("no OpenGL")
                return
        self._renderer.forget_targets()
        self._renderer.show(objects, assets)

    def move(self, data: bytes) -> None:
        """Take over a frame with the motion."""
        request = self.motion.apply(data)
        self._version += 1
        if waiting := self._waiting.pop(request, None):
            waiting.set_result(None)

    async def fresh(self) -> None:
        """Wait for a state of the simulation that is not older than this call."""
        self._requests += 1
        number = self._requests
        waiting = self._waiting[number] = asyncio.get_running_loop().create_future()
        try:
            await self._expose(number)
            await asyncio.wait_for(waiting, 2)
        except TimeoutError:
            log.warning("the simulation does not answer")
        finally:
            self._waiting.pop(number, None)

    # ---------------------------------------------------------------- pictures

    async def film(self, camera: Obj) -> bytes:
        """Picture of the present state for a stream. All viewers can read three colours in 4:2:0."""
        shows = (self._version, camera)
        last = self._films.get(camera.id)
        if last and last[0] == shows and not camera.camera.noise:
            return last[1]
        picture = await self._draw(camera)
        options = {"quality": QUALITY, "subsampling": "4:2:0"}
        jpeg = await self._encode(picture, "JPEG", options, color=True)
        self._films[camera.id] = (shows, jpeg)
        return jpeg

    async def still(self, camera: Obj, kind: str) -> bytes:
        """A single picture, taken after this call."""
        await self.fresh()
        return await self._encode(await self._draw(camera), *STILLS[kind][1:])

    async def _draw(self, camera: Obj) -> np.ndarray:
        if self._renderer is None:
            raise RuntimeError(self.problem or "Die Szene ist noch nicht geladen")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._drawing, self._renderer.picture, camera, self.motion.table)

    async def _encode(self, picture: np.ndarray, kind: str, options: dict, color: bool = False) -> bytes:
        def work() -> bytes:
            image = Image.fromarray(picture)
            out = io.BytesIO()
            (image.convert("RGB") if color else image).save(out, kind, **options)
            return out.getvalue()

        return await asyncio.get_running_loop().run_in_executor(self._coding, work)

    # ---------------------------------------------------------------- data

    def info(self, camera: Obj) -> dict[str, Any]:
        """What an image processing program needs to know about the camera."""
        c = camera.camera
        table = self.motion.table
        worlds = frames.matrices(table["pos"], table["quat"])
        known = {o.id: o for o in self.scene.objects if o.id < len(worlds)}

        def world(oid: int) -> np.ndarray:
            return worlds[oid] if oid in known else np.eye(4)

        pose = frames.inv(world(camera.ref)) @ world(camera.id)
        return {
            "name": camera.name,
            "number": camera.id,
            "width": c.width,
            "height": c.height,
            "camera_matrix": lens.matrix(c).tolist(),
            "distortion": list(c.distortion),
            "pose": {
                "relative_to": "Welt" if camera.ref == WORLD else known[camera.ref].name,
                **Pose.of(pose).model_dump(),
                "matrix": np.round(pose, 6).tolist(),
            },
        }

    def close(self) -> None:
        self._drawing.shutdown(cancel_futures=True)
        self._coding.shutdown(cancel_futures=True)
