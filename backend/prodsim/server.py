"""Web server: files of the browser part, REST for changes, WebSocket for the motion."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from functools import cache
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import Body, FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import archive, demo, plcif
from .ads import LinkError
from .camera.process import CameraProcess
from .demo.stand_in import DEMOS, StandIn
from .editor import Editor
from .engine import Engine
from .model import WORLD, Model, Obj, Pose, Scene
from .project import Workspace
from .recorder import Recorder, recording_file, recordings
from .sim import Event
from .templates import TEMPLATES, machine

log = logging.getLogger(__name__)

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "dist"
MAX_WAITING = 100  # messages for one browser, after that it gets a complete frame instead
STATUS_TIME = 0.25  # seconds


class Clients:
    """All connected browsers. send() can be called from any thread."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self._queues: dict[WebSocket, tuple[deque[bytes | str], asyncio.Event]] = {}

    def send(self, message: bytes | dict[str, Any]) -> None:
        data = message if isinstance(message, bytes) else json.dumps(message, ensure_ascii=False)
        if self.loop is not None and self._queues:
            self.loop.call_soon_threadsafe(self._put, data)

    def _put(self, data: bytes | str) -> None:
        for queue, ready in self._queues.values():
            queue.append(data)
            ready.set()

    def answer(self, ws: WebSocket, message: bytes | dict[str, Any]) -> None:
        """Send to one browser only. Called from its own task."""
        if ws in self._queues:
            queue, ready = self._queues[ws]
            queue.append(message if isinstance(message, bytes) else json.dumps(message, ensure_ascii=False))
            ready.set()

    async def serve(
        self, ws: WebSocket, first: Callable[[], list[bytes | str]], key: Callable[[], bytes]
    ) -> None:
        queue: deque[bytes | str] = deque()
        ready = asyncio.Event()
        self._queues[ws] = (queue, ready)
        try:
            for data in first():
                await self._send(ws, data)
            while True:
                await ready.wait()
                ready.clear()
                if len(queue) > MAX_WAITING:  # the browser is too slow, skip the old motion
                    texts = [d for d in queue if isinstance(d, str)]
                    queue.clear()
                    queue.extend([*texts, key()])
                while queue:
                    await self._send(ws, queue.popleft())
        finally:
            del self._queues[ws]

    @staticmethod
    async def _send(ws: WebSocket, data: bytes | str) -> None:
        if isinstance(data, bytes):
            await ws.send_bytes(data)
        else:
            await ws.send_text(data)


class Simulator:
    """The open project with its editor, the engine and the browsers."""

    def __init__(self, workspace: Workspace, cameras: CameraProcess | None = None):
        self.workspace, self.cameras = workspace, cameras
        self.lock = RLock()  # for the editor and the open project
        self.clients = Clients()
        self.editor: Editor | None = None
        self.recorder: Recorder | None = None
        self.engine = Engine(self._frame, self._events)
        self.stand_in: StandIn | None = None  # answers instead of TwinCAT in the demo projects
        self._demo = ""  # which demo it plays
        self._note = ""
        self._last_status = ""

    # ------------------------------------------------ from the simulation thread

    def _frame(self, data: bytes) -> None:
        if (recorder := self.recorder) is not None:
            recorder.frame(data)
        self.clients.send(data)

    def _events(self, events: list[Event]) -> None:
        if (recorder := self.recorder) is not None:
            recorder.events += events
        self.clients.send(
            {"type": "events", "events": [[round(e.t, 3), e.kind, e.obj, e.other] for e in events]}
        )

    # ------------------------------------------------ messages

    def scene_message(self) -> dict[str, Any]:
        ed = self.editor
        if ed is None:
            return {"type": "scene", "project": None, "scene": None}
        return {
            "type": "scene",
            "project": ed.project.name,
            "scene": ed.scene.model_dump(mode="json"),
            "closed": {i: m.top for m in self.engine.sim.mechanisms for i in m.ids},
            "undo": bool(ed.undo_stack),
            "redo": bool(ed.redo_stack),
        }

    def status_message(self) -> dict[str, Any]:
        engine, link = self.engine, self.engine.link
        lost = link.lost
        return {
            "type": "status",
            "live": engine.live,
            "recording": self.recorder is not None,
            "period": round(engine.period * 1000, 1),
            "work": round(engine.work * 1000, 1),
            "note": self.stand_in.note if self.stand_in else self._note,
            "plc": engine.plc_seen,
            "cameras": self.cameras.states if self.cameras else {},
            "camera_note": self.cameras.note if self.cameras else "",
            "ads": {
                "online": link.online,
                "steps": [asdict(s) for s in link.steps],
                "duration": round(link.duration * 1000, 1),
                "lost": lost and {"time": round(lost[0], 1), "text": lost[1]},
                "errors": link.errors(),
                "raw": {i: round(v, 4) for i, v in engine.raw.items()},
            },
        }

    def watch(self) -> None:
        """Look after the cameras and send the status if something has changed."""
        if self.cameras is not None:
            self.cameras.watch()
        self.send_status()

    def send_status(self) -> None:
        """Send the status if something has changed; the times alone do not count."""
        message = self.status_message()
        compare = json.dumps(message | {"period": 0, "work": 0, "ads": message["ads"] | {"duration": 0}})
        if compare != self._last_status:
            self._last_status = compare
            self.clients.send(message)

    # ------------------------------------------------ actions

    def edit(self, action: Callable[[Editor], Any]) -> Any:
        """Change the layout and show the result everywhere."""
        with self.lock:
            ed = self.open_editor()
            if self.engine.live:
                raise ValueError("Im Live-Betrieb ist das Layout gesperrt")
            result = action(ed)
            self._start_stand_in(ed.scene)
            self.engine.load(ed.scene)
            self._show(ed.scene)
        return result

    def _show(self, scene: Scene) -> None:
        """Send a new scene to everyone, the cameras count as browsers."""
        if self.cameras is not None:
            self.cameras.need(any(o.camera for o in scene.objects))
        self.clients.send(self.scene_message())
        self.clients.send(self.engine.key_frame())

    def patch_scene(self, changes: dict[str, Any]) -> None:
        """Settings of the project. The collision check can be changed in live mode, too."""
        with self.lock:
            if not self.engine.live or not changes.keys() <= {"collision", "collision_ignore"}:
                self.edit(lambda ed: ed.patch_scene(changes))
                return
            ed = self.open_editor()
            ed.patch_scene(changes)
            self.engine.set_rules(ed.scene)
            self.clients.send(self.scene_message())

    def _start_stand_in(self, scene: Scene) -> None:
        """A demo project brings its own controller, as long as the address is not changed."""
        local = scene.ads.enabled and scene.ads.ip.strip() == demo.IP
        wanted = scene.demo if local and scene.demo in DEMOS else ""
        self._note = ""
        if self.stand_in is not None and wanted != self._demo:
            self.stand_in.close()
            self.stand_in = None
        if wanted and self.stand_in is None:
            try:
                self.stand_in = StandIn(DEMOS[wanted].program(lambda: self.open_editor().scene))
                self._demo = wanted
            except OSError as e:
                log.warning("stand-in for TwinCAT: %s", e)
                self._note = "Die Demo-Steuerung kann nicht starten, der ADS-Port 48898 ist schon belegt"

    def open_demo(self, kind: str) -> None:
        """Open one of the demo projects and start it. The first time it has to be made."""
        chosen = DEMOS[kind]
        if chosen.name not in self.workspace.projects():
            chosen.create(self.workspace)
        self.open(chosen.name)
        self.set_live(True)

    def open_editor(self) -> Editor:
        if self.editor is None:
            raise ValueError("Es ist kein Projekt geöffnet")
        return self.editor

    def open(self, name: str) -> None:
        project = self.workspace.open(name)
        with self.lock:
            editor = Editor(project)
            self.set_live(False)
            self.editor = editor
            self._start_stand_in(editor.scene)
            self.engine.load(editor.scene, project.assets)
            self._show(editor.scene)

    def load_file(self, data: bytes, file: str) -> str:
        """Open a project that was saved as a file and tell its name."""
        name = archive.unpack(self.workspace, data, file).name
        self.open(name)
        return name

    def rename(self, name: str, new: str) -> None:
        with self.lock:
            if not self._is_open(name):
                self.workspace.rename(self.workspace.open(name), new)
                return
            if self.recorder is not None:
                raise ValueError("Bitte zuerst die Aufnahme beenden, sie wird in diesem Projekt gespeichert")
            self.workspace.rename(self.open_editor().project, new)
            self.clients.send(self.scene_message())

    def delete(self, name: str) -> str:
        """Move a project to the trash and tell where it is now."""
        with self.lock:
            if self._is_open(name):
                self.set_live(False)
                self.editor = None
                self._start_stand_in(Scene())
                self.engine.load(Scene(), {})
                self._show(Scene())
            return str(self.workspace.delete(name))

    def _is_open(self, name: str) -> bool:
        return self.editor is not None and self.editor.project.name == name

    def set_live(self, live: bool) -> None:
        with self.lock:
            if live:
                self.open_editor()
            else:
                self.stop_recording()
            self.engine.set_live(live)
        self.clients.send(self.engine.key_frame())
        self.send_status()

    @property
    def recordings_folder(self) -> Path:
        return self.open_editor().project.folder / "recordings"

    def start_recording(self) -> None:
        with self.lock:
            if not self.engine.live:
                raise ValueError("Aufzeichnen geht nur im Live-Betrieb")
            if self.recorder is None:
                self.recorder = Recorder(self.recordings_folder, self.open_editor().scene)
                self.engine.recording = True
        self.send_status()

    def stop_recording(self) -> str | None:
        with self.lock:
            recorder, self.recorder = self.recorder, None
            self.engine.recording = False
        if recorder is None:
            return None
        recorder.stop()
        self.send_status()
        return recorder.name

    def command(self, message: dict[str, Any]) -> bytes | dict[str, Any] | None:
        """Fast commands from a browser or the cameras over the WebSocket, with an answer for this one."""
        match message:
            case {"type": "axis", "id": int(oid), "q": int() | float() as q}:
                self.engine.set_axis(oid, float(q))
            case {"type": "attach", "id": int(oid), "to": int() | None as to}:
                self.engine.attach(oid, to)
            case {"type": "jog", "n": int(n), "values": dict(values)}:
                return self.jog(n, values)
            case {"type": "expose", "n": int(n)}:
                return self.engine.fresh_frame(n)
            case {"type": "cameras", "states": dict(states)} if self.cameras is not None:
                self.cameras.report(states)
        return None

    def jog(self, n: int, values: dict[str, float]) -> dict[str, Any]:
        """Where closed kinematics would be with these positions of their axes. Changes nothing."""
        answer: dict[str, Any] = {"type": "jog", "n": n, "values": values}
        try:
            poses = self.engine.driven_poses({int(i): float(q) for i, q in values.items()})
        except ValueError as e:
            return answer | {"error": str(e)}
        return answer | {"poses": {i: pose.model_dump() for i, pose in poses.items()}}

    def close(self) -> None:
        self.stop_recording()
        if self.cameras is not None:
            self.cameras.close()
        self.engine.close()
        if self.stand_in is not None:
            self.stand_in.close()


# ---------------------------------------------------------------------- requests


class TemplateRequest(Model):
    kind: str
    params: dict[str, float | bool] = Field(default_factory=dict)
    parent: int = WORLD
    pose: Pose | None = None


class AssetRequest(Model):
    asset: str
    split: str = "one"
    parent: int = WORLD
    pose: Pose | None = None


class OriginRequest(Model):
    frame: Pose
    with_axis: bool = False


class NameRequest(Model):
    name: str


def create_app(
    workspace: Workspace,
    project: str | None = None,
    only_local: bool = True,
    show_demo: str | None = None,
    cameras: CameraProcess | None = None,
) -> FastAPI:
    sim = Simulator(workspace, cameras)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        sim.clients.loop = asyncio.get_running_loop()
        if show_demo:
            await run_in_threadpool(sim.open_demo, show_demo)
        elif project is not None:
            await run_in_threadpool(sim.open, project)

        async def status() -> None:
            while True:
                await asyncio.sleep(STATUS_TIME)
                sim.watch()

        task = asyncio.create_task(status())
        yield
        task.cancel()
        await run_in_threadpool(sim.close)

    app = FastAPI(title="Produktionssimulator", lifespan=lifespan)
    app.state.sim = sim
    if only_local:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def same_origin(request: Request, call_next: Callable) -> Response:
        """Other web pages in the same browser must not control the simulator."""
        if not _same_origin(request.headers):
            return JSONResponse({"detail": "Anfrage von einer fremden Seite"}, 403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    @app.exception_handler(LinkError)
    async def refused(_request: Request, e: Exception) -> JSONResponse:
        return JSONResponse({"detail": _message(e)}, 400)

    @app.exception_handler(OSError)
    async def disk(_request: Request, e: OSError) -> JSONResponse:
        """For example no space left. A change that cannot be saved is not done."""
        log.error("disk: %s", e)
        return JSONResponse({"detail": f"Lesen oder Speichern ist nicht möglich: {e.strerror or e}"}, 500)

    @app.exception_handler(KeyError)
    async def missing(_request: Request, e: KeyError) -> JSONResponse:
        return JSONResponse({"detail": f"Nicht gefunden: {e.args[0] if e.args else ''}"}, 404)

    # ------------------------------------------------ project

    @app.get("/api/projects")
    def projects() -> dict[str, Any]:
        found = [{"name": name, "saved": saved} for name, saved in workspace.projects().items()]
        return {"projects": found, "folder": str(workspace.root)}

    @app.post("/api/projects")
    def create_project(r: NameRequest) -> None:
        sim.open(workspace.create(r.name).name)

    @app.post("/api/projects/file")
    async def load_project(request: Request, name: str) -> str:
        return await run_in_threadpool(sim.load_file, await request.body(), name)

    @app.get("/api/projects/{name}/file")
    def project_file(name: str) -> Response:
        data = archive.pack(workspace.open(name))
        header = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.zip"}
        return Response(data, media_type="application/zip", headers=header)

    @app.patch("/api/projects/{name}")
    def rename_project(name: str, r: NameRequest) -> None:
        sim.rename(name, r.name)

    @app.delete("/api/projects/{name}")
    def delete_project(name: str) -> str:
        return sim.delete(name)

    @app.post("/api/projects/{name}/open")
    def open_project(name: str) -> None:
        sim.open(name)

    @app.post("/api/projects/{name}/copy")
    def copy_project(name: str, r: NameRequest) -> None:
        sim.open(workspace.copy(name, r.name).name)

    @app.post("/api/demo/{kind}")
    def open_demo(kind: str) -> None:
        sim.open_demo(kind)

    @app.get("/api/templates")
    def templates() -> list[dict[str, Any]]:
        return template_list()

    @app.post("/api/templates/{kind}/sketch")
    def sketch(kind: str, params: dict[str, float | bool]) -> dict[str, Any] | None:
        """Drawing of a kinematic with these dimensions; refused if it cannot be built like that."""
        made = machine(kind, params)
        return made.sketch() if made else None

    # ------------------------------------------------ layout

    @app.post("/api/objects/template")
    def insert_template(r: TemplateRequest) -> int:
        return sim.edit(lambda ed: ed.insert_template(r.kind, r.params, r.parent, r.pose))

    @app.post("/api/objects/asset")
    def insert_asset(r: AssetRequest) -> int:
        return sim.edit(lambda ed: ed.insert_asset(r.asset, r.split, r.parent, r.pose))

    @app.patch("/api/objects")
    def patch_objects(changes: dict[int, dict[str, Any]]) -> None:
        sim.edit(lambda ed: ed.patch_all(changes))

    @app.patch("/api/objects/{oid}")
    def patch_object(oid: int, changes: dict[str, Any], keep_world: bool = False) -> None:
        sim.edit(lambda ed: ed.patch(oid, changes, keep_world))

    @app.delete("/api/objects/{oid}")
    def delete_object(oid: int) -> None:
        sim.edit(lambda ed: ed.delete([oid]))

    @app.post("/api/objects/{oid}/duplicate")
    def duplicate(oid: int) -> int:
        return sim.edit(lambda ed: ed.duplicate(oid))

    @app.post("/api/objects/{oid}/split")
    def split(oid: int) -> None:
        sim.edit(lambda ed: ed.split(oid))

    @app.post("/api/objects/{oid}/origin")
    def origin(oid: int, r: OriginRequest) -> None:
        sim.edit(lambda ed: ed.move_origin(oid, r.frame, r.with_axis))

    @app.post("/api/objects/{oid}/template")
    def change_template(oid: int, params: dict[str, float | bool]) -> None:
        sim.edit(lambda ed: ed.change_template(oid, params))

    @app.get("/api/objects/{oid}/pose")
    def relative_pose(oid: int, to: int = WORLD) -> Pose:
        """Present pose of an object relative to another one."""
        with sim.engine.lock:
            return sim.engine.sim.relative_pose(oid, to)

    @app.patch("/api/scene")
    def patch_scene(changes: dict[str, Any]) -> None:
        sim.patch_scene(changes)

    @app.post("/api/undo")
    def undo() -> None:
        sim.edit(lambda ed: ed.undo())

    @app.post("/api/redo")
    def redo() -> None:
        sim.edit(lambda ed: ed.redo())

    # ------------------------------------------------ files

    @app.post("/api/assets")
    async def import_asset(request: Request, name: str, scale: float = 1.0) -> dict[str, Any]:
        data = await request.body()
        assets = sim.open_editor().project.assets

        def work() -> dict[str, Any]:
            asset_id = sim.open_editor().project.import_file(data, name, scale)
            v, t = assets[asset_id].triangles(0)
            return {
                "asset": asset_id,
                "triangles": len(t),
                "min": v.min(axis=0).tolist(),
                "max": v.max(axis=0).tolist(),
            }

        return await run_in_threadpool(work)

    @app.get("/api/assets/{file}")
    def asset_file(file: str) -> FileResponse:
        folder = sim.open_editor().project.assets.folder
        path = folder / file
        if path.parent != folder or path.suffix not in (".glb", ".json") or not path.is_file():
            raise KeyError(file)
        kind = "model/gltf-binary" if path.suffix == ".glb" else "application/json"
        # the name is made from the content, so the file never changes
        return FileResponse(
            path, media_type=kind, headers={"Cache-Control": "private, max-age=31536000, immutable"}
        )

    # ------------------------------------------------ operation

    @app.post("/api/live")
    def live(on: bool = Body(embed=True)) -> None:
        sim.set_live(on)

    @app.post("/api/reset")
    def reset() -> None:
        sim.engine.reset()

    @app.get("/api/ads/axes")
    def ads_axes() -> list[dict[str, Any]]:
        return [asdict(a) for a in sim.engine.link.axes()]

    @app.get("/api/ads/symbols")
    def ads_symbols() -> list[dict[str, str]]:
        return [
            {"name": s.name, "type": s.type_name, "comment": s.comment}
            for s in sim.engine.link.symbols()
            if not s.name.upper().startswith("GVL_SIM.")
        ]

    @app.post("/api/ads/reconnect")
    def ads_reconnect() -> None:
        sim.engine.link.reconnect()

    @app.get("/api/plc/E_SimObj.TcDUT")
    def plc_enum() -> Response:
        ed = sim.open_editor()
        header = {"Content-Disposition": 'attachment; filename="E_SimObj.TcDUT"'}
        return Response(object_enum(ed), media_type="application/xml", headers=header)

    # ------------------------------------------------ recordings

    @app.post("/api/recording")
    def record(on: bool = Body(embed=True)) -> str | None:
        return sim.start_recording() if on else sim.stop_recording()

    @app.get("/api/recordings")
    def list_recordings() -> list[dict[str, Any]]:
        return recordings(sim.recordings_folder)

    @app.get("/api/recordings/{name}")
    def recording(name: str) -> FileResponse:
        return FileResponse(recording_file(sim.recordings_folder, name), media_type="application/json")

    @app.get("/api/recordings/{name}/frames")
    def recording_frames(name: str) -> FileResponse:
        path = recording_file(sim.recordings_folder, name).with_suffix(".rec")
        return FileResponse(path, media_type="application/octet-stream")

    @app.delete("/api/recordings/{name}")
    def delete_recording(name: str) -> None:
        path = recording_file(sim.recordings_folder, name)
        path.with_suffix(".rec").unlink(missing_ok=True)
        path.unlink()

    # ------------------------------------------------ motion

    @app.websocket("/ws")
    async def websocket(ws: WebSocket) -> None:
        if not _same_origin(ws.headers):
            await ws.close(1008)
            return
        await ws.accept()

        def first() -> list[bytes | str]:
            messages = (sim.scene_message(), sim.status_message())
            return [*(json.dumps(m, ensure_ascii=False) for m in messages), sim.engine.key_frame()]

        sender = asyncio.create_task(sim.clients.serve(ws, first, sim.engine.key_frame))
        try:
            while True:
                message = json.loads(await ws.receive_text())
                answer = await run_in_threadpool(sim.command, message)
                if answer is not None:
                    sim.clients.answer(ws, answer)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            sender.cancel()

    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True))
    else:

        @app.get("/")
        def no_frontend() -> Response:
            text = "Die Oberfläche ist noch nicht gebaut. Bitte ./start.sh verwenden."
            return Response(text, 503, media_type="text/plain; charset=utf-8")

    return app


@cache
def template_list() -> list[dict[str, Any]]:
    """All templates for the browser, the kinematics with their sketches."""
    result = []
    for kind, t in TEMPLATES.items():
        made = machine(kind, {})
        result.append(
            {
                "kind": kind,
                "title": t.title,
                "group": t.group,
                "hint": t.hint,
                "tc_type": t.tc_type,
                "tc_function": t.tc_function,
                "note": t.note,
                "params": t.form(),
                "sketch": made.sketch() if made else None,
            }
        )
    return result


def _same_origin(headers: Any) -> bool:
    origin = headers.get("origin")
    return origin is None or urlsplit(origin).netloc == headers.get("host")


def _message(e: Exception) -> str:
    """Text for the user; pydantic lists all problems of a wrong value."""
    problems = getattr(e, "errors", None)
    if callable(problems):
        return "; ".join(f"{'.'.join(str(p) for p in x['loc'])}: {x['msg']}" for x in problems())
    return str(e)


def _remark(scene: Scene, o: Obj) -> str:
    """What this object is, as a comment for the PLC program."""
    place = f'on "{scene.get(o.parent).name}"' if o.parent != WORLD else "in the world"
    if o.axis:
        kind = "rotary axis" if o.axis.type == "rot" else "linear axis"
        if (link := o.axis.link) and link.name:
            source = f'the NC axis "{link.name}"' if link.source == "nc" else link.name
            return f"{kind}, follows {source}"
    elif o.sensor:
        kind = "light barrier" if o.sensor.type == "beam" else "sink" if o.sensor.removes else "zone sensor"
    elif o.magazine:
        return f'magazine with "{o.magazine.part_type}"'
    elif o.mount:
        return f'part, its place is on "{o.mount.to}"'
    elif o.camera:
        kind = "camera"
    elif o.template and (o.template.kind == "gripper" or TEMPLATES[o.template.kind].tc_type):
        kind = "gripper" if o.template.kind == "gripper" else "robot"
    else:
        kind = "object" if o.geometry else "coordinate system"
    return f"{kind} {place}"


def object_enum(ed: Editor) -> str:
    """Enumeration with the numbers of the objects for the PLC program."""
    objects = {o.id: o for o in ed.scene.objects if o.stock_of is None}
    names = plcif.identifiers({i: o.name for i, o in objects.items()})
    entries = [("World := 0", "no object: attach a part to it to let it go")]
    for i, o in sorted(objects.items()):
        changed = names[i].replace("_", " ") != o.name  # e.g. ae instead of a German umlaut
        entries.append((f"{names[i]} := {i}", (f'"{o.name}", ' if changed else "") + _remark(ed.scene, o)))
    width = max(len(code) for code, _ in entries) + 2
    lines = [
        f"\t{code + ',' * (n < len(entries)):{width}}// {' '.join(remark.split()).replace(']]>', ']]')}"
        for n, (code, remark) in enumerate(entries, 1)
    ]
    guid = uuid.uuid5(uuid.NAMESPACE_URL, f"prodsim/{ed.project.name}/E_SimObj")
    text = f"""<?xml version="1.0" encoding="utf-8"?>
<TcPlcObject Version="1.1.0.1" ProductVersion="3.1.4026.12">
  <DUT Name="E_SimObj" Id="{{{guid}}}">
    <Declaration><![CDATA[// Numbers of the objects in the simulator project "{ed.project.name}".
// This file is generated, do not edit it.
// Parts of magazines are not listed, the magazine gives their number in nObject.
{{attribute 'qualified_only'}}
{{attribute 'strict'}}
TYPE E_SimObj :
(
{chr(10).join(lines)}
) UINT;
END_TYPE
]]></Declaration>
  </DUT>
</TcPlcObject>
"""
    return text.replace("\n", "\r\n")
