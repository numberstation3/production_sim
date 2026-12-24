"""The process of the cameras: python -m prodsim.camera http://localhost:8000"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from ..model import Scene
from .station import Station
from .studio import Studio

log = logging.getLogger(__name__)

STATUS_TIME = 0.5  # seconds
START_TIME = 20.0  # the web server may need that long until it answers


class Cameras:
    """All cameras of the open project."""

    def __init__(self, url: str, host: str, ws: ClientConnection) -> None:
        self.host, self.ws = host, ws
        self.studio = Studio(url, lambda n: ws.send(json.dumps({"type": "expose", "n": n})))
        self.stations: dict[int, Station] = {}

    async def run(self) -> None:
        reports = asyncio.create_task(self._report())
        try:
            async for message in self.ws:
                if isinstance(message, bytes):
                    self.studio.move(message)
                    continue
                m = json.loads(message)
                if m["type"] == "scene":
                    await self._load(Scene.model_validate(m["scene"] or {}))
        except ConnectionClosed:
            pass  # the simulator has ended
        finally:
            reports.cancel()
            for s in self.stations.values():
                await s.close()
            self.studio.close()

    async def _load(self, scene: Scene) -> None:
        await self.studio.load(scene)
        cameras = {o.id: o for o in scene.objects if o.camera}
        for i, s in list(self.stations.items()):
            if i not in cameras or cameras[i].camera.port != s.settings.port:
                await self.stations.pop(i).close()
        for i, o in cameras.items():
            if i in self.stations:
                self.stations[i].camera = o
            else:
                self.stations[i] = Station(o, self.studio)
                self.stations[i].open(self.host)

    async def _report(self) -> None:
        """Tell the simulator how the cameras are doing."""
        last = None
        while True:
            states = {i: s.status() for i, s in self.stations.items()}
            if states != last:
                last = states
                await self.ws.send(json.dumps({"type": "cameras", "states": states}, ensure_ascii=False))
            await asyncio.sleep(STATUS_TIME)


async def main(url: str, host: str) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + START_TIME
    while True:
        try:
            ws = await connect(url.replace("http", "ws", 1) + "/ws", max_size=None, compression=None)
            break
        except OSError:
            if loop.time() > end:
                raise
            await asyncio.sleep(0.2)
    async with ws:
        await Cameras(url, host, ws).run()


if __name__ == "__main__":
    p = argparse.ArgumentParser(
        prog="prodsim.camera", description="Kamerabilder für den Produktionssimulator"
    )
    p.add_argument("url", help="Adresse des Simulators, zum Beispiel http://localhost:8000")
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 = auch von anderen Rechnern erreichbar")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(os, "nice"):  # without a graphics card the pictures take all processors
        os.nice(10)  # the simulation goes first
    # the selector is the only loop that can watch the ports of the cameras on every system
    asyncio.run(main(args.url, args.host), loop_factory=asyncio.SelectorEventLoop)
