"""A camera as a device in the network: HTTP and RTSP on the same port.

GET /              page with the live picture
GET /stream.mjpg   the same as a stream of JPEG pictures, ?fps=5 for fewer of them
GET /image.png     a single picture, taken after the request; also .bmp and .jpg
GET /info.json     size, camera matrix, distortion and pose
rtsp://...         the stream for programs like OpenCV, VLC and GStreamer
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import html
import json
import logging
import re
import secrets
import socket
from collections import deque
from collections.abc import AsyncIterator, Coroutine
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ..model import Camera, Obj
from .rtp import LARGEST, TYPE, Packer
from .studio import STILLS, Studio

log = logging.getLogger(__name__)

WAIT = 30.0  # seconds until a silent client is sent away
RETRY = 2.0  # seconds, if the port is in use
REASONS = {200: "OK", 404: "Not Found", 405: "Method Not Allowed", 461: "Unsupported Transport"}
REASONS |= {501: "Not Implemented", 503: "Service Unavailable"}

PAGE = """<!doctype html>
<html lang="de">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>{name}</title>
<style>
  body {{ margin: 0; height: 100dvh; display: grid; grid-template-rows: auto 1fr; background: #14181c;
    color: #dfe4e8; font: 15px system-ui, sans-serif }}
  header {{ display: flex; flex-wrap: wrap; gap: 4px 20px; padding: 10px 16px; align-items: baseline }}
  h1 {{ font-size: 17px; margin: 0 }}
  a {{ color: #5cc8cc }}
  img {{ width: 100%; height: 100%; object-fit: contain; min-height: 0; display: block }}
</style>
<header>
  <h1>{name}</h1>
  <span>{width} × {height} Pixel, bis zu {fps:g} Bilder/s</span>
  <a href="image.png">Einzelbild</a>
  <a href="info.json">Kameradaten</a>
  <a href="rtsp://{host}/">rtsp://{host}/</a>
</header>
<img src="stream.mjpg" alt="Livebild von {name}">
</html>
"""


class Station:
    """Takes pictures while somebody watches, and sends them to all viewers."""

    def __init__(self, camera: Obj, studio: Studio) -> None:
        self.camera, self.studio = camera, studio
        self.error = ""
        self._times: deque[float] = deque(maxlen=100)  # of the last pictures
        self._viewers = 0
        self._wanted = asyncio.Event()
        self._next: asyncio.Future[tuple[bytes, float]] = asyncio.get_running_loop().create_future()
        self._door: socket.socket | None = None
        self._tasks: set[asyncio.Task] = set()

    @property
    def settings(self) -> Camera:
        assert self.camera.camera is not None
        return self.camera.camera

    def open(self, host: str) -> None:
        self._start(self._run(host))

    def _start(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(self, host: str) -> None:
        """Open the port, then take pictures.

        Not with asyncio.start_server: it forgets a client who comes at the moment when it is closed.
        """
        port = self.settings.port
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        while self._door is None:
            try:
                self._door = socket.create_server((host, port), family=family)
            except OSError as e:
                in_use = e.errno == errno.EADDRINUSE
                why = "ein anderes Programm benutzt ihn" if in_use else e.strerror or str(e)
                self.error = f"Der Port {port} lässt sich nicht öffnen, {why}"
                log.warning("%s: port %s: %s", self.camera.name, port, e)
                await asyncio.sleep(RETRY)
        self.error = ""
        self._door.setblocking(False)
        asyncio.get_running_loop().add_reader(self._door, self._welcome, self._door)
        await self._film()

    def _welcome(self, door: socket.socket) -> None:
        with contextlib.suppress(OSError):  # gone again already
            client, _ = door.accept()
            client.setblocking(False)
            self._start(self._client(client))

    async def close(self) -> None:
        if self._door is not None:
            asyncio.get_running_loop().remove_reader(self._door)
            self._door.close()
            self._door = None
            await asyncio.sleep(0)  # the last client has to begin, only then he can be sent away properly
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ---------------------------------------------------------------- pictures

    async def _film(self) -> None:
        loop = asyncio.get_running_loop()
        due = loop.time()
        while True:
            if not self._viewers:
                self._wanted.clear()
                await self._wanted.wait()
                due = loop.time()
            try:
                jpeg = await self.studio.film(self.camera)
            except Exception as e:  # try again, the scene may be another one then
                self.error = str(e) or type(e).__name__
                log.exception("%s: no picture", self.camera.name)
                await asyncio.sleep(1)
                continue
            now, self.error = loop.time(), ""
            self._times.append(now)
            ready, self._next = self._next, loop.create_future()
            ready.set_result((jpeg, now))
            due = max(due + 1 / self.settings.fps, now)
            await asyncio.sleep(due - now)

    async def pictures(self, fps: float = 0.0) -> AsyncIterator[tuple[bytes, float]]:
        """The next picture each time the viewer is ready for it, with its time. fps: not more than that."""
        self._viewers += 1
        self._wanted.set()
        due = 0.0
        try:
            while True:
                jpeg, t = await asyncio.shield(self._next)
                if fps and t < due:
                    continue
                if fps:
                    due = (due if t < due + 1 / fps else t) + 1 / fps
                yield jpeg, t
        finally:
            self._viewers -= 1

    # ---------------------------------------------------------------- clients

    async def _client(self, client: socket.socket) -> None:
        try:
            reader, writer = await asyncio.open_connection(sock=client)
        except BaseException:
            client.close()
            raise
        try:
            request = (await asyncio.wait_for(reader.readline(), WAIT)).decode("latin-1").split()
            if len(request) == 3 and request[2].startswith("RTSP/"):
                await self._rtsp(request, reader, writer)
            elif len(request) == 3:
                await self._http(*request[:2], reader, writer)
            await writer.drain()
        except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError):
            pass  # the client is gone or does not speak HTTP
        finally:
            writer.close()

    async def _http(
        self, method: str, target: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        headers = await _headers(reader)
        url = urlsplit(target)
        kind, body, code = "text/plain; charset=utf-8", b"Nicht gefunden", 404
        if method not in ("GET", "HEAD"):
            body, code = b"Nur GET", 405
        elif url.path == "/":
            c = self.settings
            host = headers.get("host", f"localhost:{c.port}")
            page = PAGE.format(
                name=html.escape(self.camera.name),
                host=html.escape(host),
                width=c.width,
                height=c.height,
                fps=c.fps,
            )
            kind, body, code = "text/html; charset=utf-8", page.encode(), 200
        elif url.path == "/info.json":
            text = json.dumps(self.studio.info(self.camera), ensure_ascii=False, indent=2)
            kind, body, code = "application/json", text.encode(), 200
        elif url.path == "/stream.mjpg":
            await self._stream(method, parse_qs(url.query), writer)
            return
        elif (match := re.fullmatch(r"/image\.(\w+)", url.path)) and match[1] in STILLS:
            try:
                kind, body, code = STILLS[match[1]][0], await self.studio.still(self.camera, match[1]), 200
            except Exception as e:
                log.exception("%s: no picture", self.camera.name)
                body, code = str(e).encode(), 503
        head = f"HTTP/1.1 {code} {REASONS[code]}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
        writer.write(f"{head}Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode())
        if method != "HEAD":
            writer.write(body)

    async def _stream(self, method: str, query: dict[str, list[str]], writer: asyncio.StreamWriter) -> None:
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=picture\r\n"
            b"Cache-Control: no-store\r\nConnection: close\r\n\r\n"
        )
        if method == "HEAD":
            return
        async for jpeg, _ in self.pictures(float(query.get("fps", ["0"])[0])):
            head = f"--picture\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n"
            writer.write(head.encode() + jpeg + b"\r\n")
            await writer.drain()

    # ---------------------------------------------------------------- RTSP

    async def _rtsp(
        self, request: list[str], reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """A session, RFC 2326. The pictures come over the same TCP connection: nothing gets lost,
        and only one port has to be open in a firewall."""
        session = secrets.token_hex(4)
        channel = 0
        playing: asyncio.Task | None = None
        try:
            while len(request) == 3:
                method, url, _ = request
                headers = await _headers(reader)
                await reader.readexactly(int(headers.get("content-length", 0)))
                code, answer, body = 200, {"Session": session}, b""
                if method == "OPTIONS":
                    answer = {"Public": "OPTIONS, DESCRIBE, SETUP, PLAY, GET_PARAMETER, TEARDOWN"}
                elif method == "DESCRIBE":
                    body = self._sdp()
                    answer = {"Content-Type": "application/sdp", "Content-Base": f"{url.rstrip('/')}/"}
                elif method == "SETUP":
                    offers = headers.get("transport", "").split(",")
                    tcp = next((o for o in offers if "TCP" in o), None)
                    if tcp is None:
                        code, answer = 461, {}  # the client tries TCP next
                    else:
                        wish = re.search(r"interleaved=(\d+)", tcp)
                        channel = int(wish[1]) % 255 if wish else 0
                        ways = f"RTP/AVP/TCP;unicast;interleaved={channel}-{channel + 1}"
                        answer = {"Transport": ways, "Session": f"{session};timeout=60"}
                elif method == "PLAY":
                    answer["Range"] = "npt=now-"
                elif method not in ("GET_PARAMETER", "SET_PARAMETER", "TEARDOWN"):
                    code = 501
                lines = [f"RTSP/1.0 {code} {REASONS[code]}", f"CSeq: {headers.get('cseq', '0')}"]
                lines += [f"{k}: {v}" for k, v in answer.items()]
                lines += [f"Content-Length: {len(body)}"] * bool(body)
                writer.write("\r\n".join([*lines, "", ""]).encode() + body)
                await writer.drain()
                if method == "TEARDOWN":
                    return
                if method == "PLAY" and playing is None:
                    playing = asyncio.create_task(self._play(channel, writer))
                request = await _next_request(reader)
        finally:
            if playing is not None:
                playing.cancel()

    async def _play(self, channel: int, writer: asyncio.StreamWriter) -> None:
        packer = Packer()
        async for jpeg, t in self.pictures():
            packets = packer.pack(jpeg, t)
            writer.write(b"".join(b"$" + bytes([channel]) + len(p).to_bytes(2) + p for p in packets))
            await writer.drain()

    def _sdp(self) -> bytes:
        c = self.settings
        lines = [
            "v=0",
            "o=- 0 0 IN IP4 0.0.0.0",
            f"s={self.camera.name}",
            "c=IN IP4 0.0.0.0",
            "t=0 0",
            "a=control:*",
            f"m=video 0 RTP/AVP {TYPE}",
            f"a=framerate:{c.fps:g}",
            "a=control:track0",
        ]
        if max(c.width, c.height) > LARGEST:
            lines.insert(-1, f"a=x-dimensions:{c.width},{c.height}")  # an extension that GStreamer knows
        return "\r\n".join([*lines, ""]).encode()

    # ---------------------------------------------------------------- status

    def status(self) -> dict[str, Any]:
        """fps: pictures in the last second."""
        now = asyncio.get_running_loop().time()
        return {"fps": sum(t > now - 1 for t in self._times), "error": self.error or self.studio.problem}


async def _headers(reader: asyncio.StreamReader) -> dict[str, str]:
    result = {}
    for _ in range(100):
        line = (await asyncio.wait_for(reader.readline(), WAIT)).decode("latin-1").strip()
        if not line:
            return result
        name, _, value = line.partition(":")
        result[name.strip().lower()] = value.strip()
    raise ValueError("too many headers")


async def _next_request(reader: asyncio.StreamReader) -> list[str]:
    """First line of the next request. Reports of the client about the reception stand in between."""
    while True:
        first = await reader.read(1)
        if first == b"$":
            head = await reader.readexactly(3)
            await reader.readexactly(int.from_bytes(head[1:]))
        elif first not in (b"\r", b"\n"):
            return (first + await reader.readline()).decode("latin-1").split()
