"""Link to TwinCAT over ADS: positions of the NC axes and GVL_Sim in the PLC.

The NC needs no PLC code: position, name and unit of each axis can be read from the
ADS port of the NC (501). GVL_Sim is only needed for attaching parts, for the
sensors and for the poses in the PLC; both work without the other.

Two threads use this module. A worker connects and looks up axes and variables,
which can take seconds. The simulation thread only exchanges data in every cycle.
"""

from __future__ import annotations

import ctypes
import logging
import os
import socket
import struct
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from pyads import ADSError, pyads_ex
from pyads.structs import AmsAddr, SAmsNetId

from . import plcif
from .model import AdsConfig, AxisLink, Obj, Scene
from .sim import Command, PlcData

Signals = Mapping[tuple[int, str], bool]  # see Sim.signals

log = logging.getLogger(__name__)

TCP_PORT = 48898
SYSTEM_PORT = 10000
RETRY = 2.0  # seconds between two attempts
WATCH = 0.3  # seconds, longer than the cycle of another simulator

# index groups
NC_GENERAL, NC_AXIS, NC_AXIS_STATE = 0x1100, 0x4000, 0x4100
SYM_HANDLE, SYM_VALUE, SYM_RELEASE, SYM_INFO = 0xF003, 0xF005, 0xF006, 0xF009
SYM_VERSION, SYM_UPLOAD, SYM_UPLOAD_INFO = 0xF008, 0xF00B, 0xF00C
SUM_READ, SUM_WRITE = 0xF080, 0xF081
SUM_MAX = 500  # commands in one request, recommendation of Beckhoff

ERR_NO_PORT = (6, 7)  # target port or target computer not found
ERR_NOT_SUPPORTED = (0x701, 0x702)  # service or index group
ERR_DEVICE = range(0x700, 0x740)  # the target has refused a request, the connection is fine
ERR_NO_SYMBOL = 0x710

CHANGED = "Das SPS-Programm wurde geändert"
REASONS = {  # of an interruption, all other errors keep the text of pyads
    0x006: "Der ADS-Port ist nicht mehr da, TwinCAT oder die SPS wurde angehalten",
    0x007: "Der Router von TwinCAT findet die Laufzeit nicht mehr",
    0x711: CHANGED,
    0x745: "TwinCAT hat nicht rechtzeitig geantwortet",
}

# ADST_... -> struct format
NUMBERS = {33: "?", 16: "b", 17: "B", 2: "h", 18: "H", 3: "i", 19: "I", 20: "q", 21: "Q", 4: "f", 5: "d"}


class LinkError(Exception):
    """Problem with a text for the user."""

    def __init__(self, text: str, hint: str = ""):
        super().__init__(text)
        self.hint = hint


ERRORS = (ADSError, RuntimeError, LinkError)  # pyads raises both of the first ones


@dataclass
class NcAxis:
    id: int
    name: str
    unit: str = ""


@dataclass
class Symbol:
    name: str
    type_name: str
    size: int
    ads_type: int
    comment: str = ""


@dataclass
class Step:
    """One line of the diagnosis."""

    title: str
    state: str = "wait"  # wait, ok, info, error
    text: str = ""
    hint: str = ""

    def set(self, state: str, text: str, hint: str = "") -> None:
        self.state, self.text, self.hint = state, text, hint


def net_id(text: str) -> SAmsNetId:
    parts = text.strip().split(".")
    try:
        numbers = [int(p) for p in parts]
        if len(numbers) != 6 or not all(0 <= n <= 255 for n in numbers):
            raise ValueError
    except ValueError:
        raise LinkError(
            f"„{text}“ ist keine gültige AmsNetId (sechs Zahlen, z. B. 192.168.0.1.1.1)"
        ) from None
    result = SAmsNetId()
    result.b = (ctypes.c_ubyte * 6)(*numbers)
    return result


# ---------------------------------------------------------------------- requests


class Connection:
    """Route to the router of TwinCAT."""

    def __init__(self, cfg: AdsConfig, local: str):
        self.net = cfg.net_id.strip()
        self._linux = os.name != "nt"  # on Windows the router of TwinCAT does all this
        self._id = net_id(self.net)
        self._port = pyads_ex.adsPortOpenEx()
        if self._linux:
            pyads_ex.adsSetLocalAddress(net_id(local))
            try:
                pyads_ex.adsAddRoute(self._id, cfg.ip)
            except ADSError:
                pyads_ex.adsPortCloseEx(self._port)
                raise

    def close(self) -> None:
        if self._linux:
            pyads_ex.adsDelRoute(self._id)
        pyads_ex.adsPortCloseEx(self._port)


class Target:
    """Requests to one ADS port of the runtime.

    Each target has a local port of its own, because the library allows only one
    request at a time for a local port.
    """

    def __init__(self, net: str, port: int, timeout: int = 1000):
        self.addr = AmsAddr(net, port)
        self.handles: dict[str, int] = {}
        self._sum = True  # the port knows sum commands
        self._local = pyads_ex.adsPortOpenEx()
        pyads_ex.adsSyncSetTimeoutEx(self._local, timeout)

    def close(self) -> None:
        try:
            for handle in self.handles.values():
                pyads_ex.adsReleaseHandle(self._local, self.addr, handle)
        except ADSError:
            pass  # the connection or the program is gone, and the handles with it
        self.handles = {}
        pyads_ex.adsPortCloseEx(self._local)

    def state(self) -> int:
        return pyads_ex.adsSyncReadStateReqEx(self._local, self.addr)[0]

    def read(self, group: int, offset: int, size: int, exact: bool = True) -> bytes:
        kind = ctypes.c_ubyte * size
        data = pyads_ex.adsSyncReadReqEx2(
            self._local, self.addr, group, offset, kind, return_ctypes=True, check_length=exact
        )
        return bytes(data)

    def sum_read(self, items: Sequence[tuple[int, int, int]]) -> list[bytes]:
        """Read (group, offset, size) in one request, so all values are of the same cycle."""
        result: list[bytes] = []
        for k in range(0, len(items), SUM_MAX):
            part = list(items[k : k + SUM_MAX])
            if self._sum:
                try:
                    data = bytes(pyads_ex.adsSumReadBytes(self._local, self.addr, part))
                except ADSError as e:
                    if e.err_code not in ERR_NOT_SUPPORTED:
                        raise
                    self._sum = False
            if not self._sum:
                result += [self.read(*item) for item in part]
                continue
            _check(data, len(part))
            at = 4 * len(part)
            for _, _, size in part:
                result.append(data[at : at + size])
                at += size
        return result

    def sum_write(self, items: Sequence[tuple[int, int, bytes]]) -> None:
        for k in range(0, len(items), SUM_MAX):
            part = items[k : k + SUM_MAX]
            head = b"".join(struct.pack("<3I", group, offset, len(data)) for group, offset, data in part)
            buffer = bytearray(head + b"".join(data for _, _, data in part))
            reply = pyads_ex.adsSyncReadWriteReqEx2(
                self._local, self.addr, SUM_WRITE, len(part), None, buffer, None, check_length=False
            )
            _check(bytes(reply), len(part))

    def handle(self, name: str) -> int:
        if name not in self.handles:
            self.handles[name] = pyads_ex.adsGetHandle(self._local, self.addr, name)
        return self.handles[name]

    def symbol(self, name: str) -> Symbol | None:
        try:
            s = pyads_ex.adsGetSymbolInfo(self._local, self.addr, name)
        except ADSError as e:
            if e.err_code == ERR_NO_SYMBOL:
                return None
            raise
        return Symbol(s.name, s.symbol_type, s.size, s.dataType)

    def symbols(self) -> list[Symbol]:
        """All variables of the PLC program."""
        count, size = struct.unpack("<2I", self.read(SYM_UPLOAD_INFO, 0, 8))
        data = self.read(SYM_UPLOAD, 0, size, exact=False)
        result, at = [], 0
        for _ in range(count):
            length, _, _, size, kind, _, *lengths = struct.unpack_from("<6I3H", data, at)
            texts, start = [], at + 30
            for n in lengths:
                texts.append(data[start : start + n].decode("cp1252", "replace"))
                start += n + 1
            result.append(Symbol(texts[0], texts[1], size, kind, texts[2]))
            at += length
        return result


def _check(reply: bytes, count: int) -> None:
    for code in struct.unpack_from(f"<{count}I", reply):
        if code:
            raise ADSError(code)


# ---------------------------------------------------------------------- NC


def nc_axes(nc: Target) -> list[NcAxis]:
    def text(offset: int, size: int) -> str:
        data = nc.read(NC_AXIS + i, offset, size, exact=False)
        return data.split(b"\0")[0].decode("cp1252", "replace").strip()

    count = struct.unpack("<I", nc.read(NC_GENERAL, 0x03, 4))[0]
    result = []
    if count:
        for i in struct.unpack(f"<{count}I", nc.read(NC_GENERAL, 0x33, 4 * count)):
            result.append(NcAxis(i, text(0x02, 256), text(0x05, 16)))
    return result


class NcPart:
    """Positions of the NC axes."""

    def __init__(self, target: Target, scene: Scene):
        self.target = target
        self.axes = nc_axes(target)
        self.errors: dict[int, str] = {}  # by object
        self.objects: list[int] = []
        self._items: list[tuple[int, int, int]] = []
        by_name = {a.name.lower(): a for a in self.axes}
        for o, link in _links(scene, "nc"):
            axis = by_name.get(link.name.lower())
            if axis is None:
                self.errors[o.id] = (
                    f"NC-Achse „{link.name}“ gibt es nicht" if link.name else _nothing_chosen(o)
                )
                continue
            self.objects.append(o.id)
            self._items.append((NC_AXIS_STATE + axis.id, 0x10002 if link.actual else 0x0A, 8))

    def read(self) -> dict[int, float]:
        values = self.target.sum_read(self._items)
        return {oid: struct.unpack("<d", v)[0] for oid, v in zip(self.objects, values, strict=True)}


# ---------------------------------------------------------------------- PLC


class PlcPart:
    """GVL_Sim and single variables of the PLC program.

    first: this simulator does not write into it yet, so look whether another one does.
    """

    def __init__(self, target: Target, scene: Scene, first: bool = True):
        self.target = target
        self._version = _version(target)
        self._cycle = 0
        self.errors: dict[int, str] = {}  # by object
        self.size = 0  # number of objects in the PLC, 0 = the program has no GVL_Sim that fits
        self.outdated = False  # GVL_Sim has another layout, only the single variables are used
        self.occupied = False  # another simulator writes into it, this one only reads the variables
        self._written: dict[int, bytes] = {}  # by handle
        gvl = scene.ads.gvl
        ctrl, array = target.symbol(f"{gvl}.stCtrl"), target.symbol(f"{gvl}.aObj")
        if ctrl and array:
            row = target.symbol(f"{gvl}.aObj[1]")
            sizes = (ctrl.size, row.size if row else 0)
            self.outdated = sizes != (plcif.CTRL.itemsize, plcif.OBJ.itemsize)
        if ctrl and array and not self.outdated:
            self._ctrl = target.handle(f"{gvl}.stCtrl")
            self.occupied = first and self._others()
        if ctrl and array and not self.outdated and not self.occupied:
            self.size = array.size // plcif.OBJ.itemsize
            self._array = target.handle(f"{gvl}.aObj")
            self._rows = [target.handle(f"{gvl}.aObj[{n}]") for n in range(1, self.size + 1)]
            for o in scene.objects:
                if o.id > self.size:
                    self.errors[o.id] = (
                        f"Die Nummer {o.id} ist größer als MAX_OBJ ({self.size}) in GVL_SimConst"
                    )

        self._axes: list[tuple[int, int, struct.Struct]] = []  # object, handle, format
        used: dict[str, str] = {}  # variable -> what it is already used for
        for o, link in _links(scene, "plc"):
            used.setdefault(link.name.lower(), f"steuert schon „{o.name}“")
            if not link.name:
                self.errors[o.id] = _nothing_chosen(o)
            elif kind := self._number(o.id, link.name):
                self._axes.append((o.id, target.handle(link.name), kind))
        self._outputs: dict[tuple[int, str], tuple[int, bool]] = {}  # signal -> handle, inverted
        for o in scene.objects:
            for what, name, invert in o.outputs:
                if use := used.get(name.lower()):  # writing it would undo a command or another signal
                    self.errors[o.id] = f"SPS-Variable „{name}“ {use}"
                elif not self.occupied and self._writable(o.id, name):
                    self._outputs[o.id, what] = (target.handle(name), invert)
                used.setdefault(name.lower(), f"gehört schon zu „{o.name}“")

    def _others(self) -> bool:
        """Whether another simulator is at work: it counts its cycles in nLifeCount."""

        def count() -> int:
            data = self.target.read(SYM_VALUE, self._ctrl, plcif.CTRL.itemsize)
            return int(np.frombuffer(data, plcif.CTRL)["nLifeCount"][0])

        before, end = count(), time.monotonic() + WATCH
        while before and time.monotonic() < end:
            time.sleep(0.01)
            if count() != before:
                return True
        return False

    def _number(self, oid: int, name: str) -> struct.Struct | None:
        s = self.target.symbol(name)
        if s is None:
            self.errors[oid] = f"SPS-Variable „{name}“ gibt es nicht"
            return None
        kind = struct.Struct("<" + NUMBERS.get(s.ads_type, ""))
        if kind.size == 0 or kind.size != s.size:
            self.errors[oid] = (
                f"SPS-Variable „{name}“ hat den Typ {s.type_name}, nötig ist BOOL oder eine Zahl"
            )
            return None
        return kind

    def _writable(self, oid: int, name: str) -> bool:
        kind = self._number(oid, name)
        if kind is None:
            return False
        if kind.size != 1:
            self.errors[oid] = f"SPS-Variable „{name}“ ist kein BOOL"
            return False
        # A constant refuses it. Without this test every cycle would break the connection.
        handle = self.target.handle(name)
        try:
            self.target.sum_write([(SYM_VALUE, handle, self.target.read(SYM_VALUE, handle, 1))])
        except ADSError as e:
            if e.err_code not in ERR_DEVICE:
                raise
            self.errors[oid] = f"SPS-Variable „{name}“ lässt sich nicht beschreiben"
            return False
        return True

    def read(self) -> tuple[dict[int, float], PlcData | None]:
        """Values of the linked variables by object, and the commands of GVL_Sim."""
        self._cycle += 1
        if self._version is not None and self._cycle % 100 == 0 and _version(self.target) != self._version:
            raise LinkError(CHANGED)
        items = [(SYM_VALUE, handle, kind.size) for _, handle, kind in self._axes]
        if self.size:
            items.append((SYM_VALUE, self._ctrl, plcif.CTRL.itemsize))
            items.append((SYM_VALUE, self._array, plcif.OBJ.itemsize * self.size))
        values = self.target.sum_read(items)
        axes = {oid: float(kind.unpack(v)[0]) for (oid, _, kind), v in zip(self._axes, values, strict=False)}
        if not self.size:
            return axes, None
        ctrl = np.frombuffer(values[-2], plcif.CTRL)[0]
        a = np.frombuffer(values[-1], plcif.OBJ)
        commands = {}
        for k in np.flatnonzero(a["bAttach"] | a["bRemove"] | a["bRefill"]):
            c = a[k]
            commands[int(k) + 1] = Command(
                bool(c["bAttach"]), int(c["AttachedTo"]), bool(c["bRemove"]), bool(c["bRefill"])
            )
        return axes, PlcData(commands, bool(ctrl["bReset"]), bool(ctrl["bCycle"]))

    def write(self, ctrl: bytes, objects: Mapping[int, bytes], signals: Signals) -> None:
        """Write what has changed. ctrl and objects: the state part of the structures."""
        data: dict[int, bytes] = {}
        if self.size:
            data[self._ctrl] = ctrl
            if not self._written:  # clear what an old project may have left behind
                data |= dict.fromkeys(self._rows, bytes(plcif.OBJ_STATE.itemsize))
            data |= {self._rows[n - 1]: b for n, b in objects.items() if n <= self.size}
        for output, (handle, invert) in self._outputs.items():
            if output in signals:
                data[handle] = bytes([signals[output] != invert])
        data = {h: b for h, b in data.items() if self._written.get(h) != b}
        if data:
            self.target.sum_write([(SYM_VALUE, h, b) for h, b in data.items()])
            self._written |= data


def _version(target: Target) -> int | None:
    """Counts the changes of the PLC program."""
    try:
        return target.read(SYM_VERSION, 0, 1)[0]
    except ADSError as e:
        if e.err_code in ERR_NOT_SUPPORTED:
            return None
        raise


def _links(scene: Scene, source: str) -> list[tuple[Obj, AxisLink]]:
    linked = [(o, o.axis.link) for o in scene.objects if o.axis and o.axis.link]
    return [(o, link) for o, link in linked if link.source == source]


def _nothing_chosen(o: Obj) -> str:
    return f"Für „{o.name}“ ist noch nichts ausgewählt"


# ---------------------------------------------------------------------- link


class Link:
    """Keeps the connection. The methods can be called at any time from any thread.

    Only the worker opens and closes the connection. After an error the simulation
    thread just drops its parts and wakes up the worker.
    """

    def __init__(self) -> None:
        self.steps = _steps()
        self.duration = 0.0  # seconds for the last exchange
        self._scene = Scene()
        self._needs = _needs(self._scene)
        self._conn: Connection | None = None
        self._nc: NcPart | None = None
        self._plc: PlcPart | None = None
        self._broken = False
        self._since = 0.0  # time when the connection was made
        self.lost: tuple[float, str] | None = None  # last interruption: time of day and reason
        self._lock = threading.Lock()  # for the parts and their requests
        self._wake = threading.Event()
        self._stop = False
        self._thread = threading.Thread(target=self._work, name="ads", daemon=True)
        self._thread.start()

    # ------------------------------------------------ interface

    def load(self, scene: Scene) -> None:
        """Take over a changed scene. Axes and variables are only looked up if they changed."""
        needs = _needs(scene)
        if needs != self._needs:
            if needs[0] != self._needs[0]:
                self.lost = None  # it was another connection
            self._scene, self._needs = scene.model_copy(deep=True), needs
            self._wake.set()

    def reconnect(self) -> None:
        self.lost = None
        self._broken = True
        self._wake.set()

    @property
    def online(self) -> bool:
        return not self._broken and (self._nc is not None or self._plc is not None)

    def errors(self) -> dict[int, str]:
        """Problems by object, e.g. an axis that does not exist."""
        parts = [p for p in (self._nc, self._plc) if p is not None]
        return {oid: text for p in parts for oid, text in p.errors.items()}

    def axes(self) -> list[NcAxis]:
        nc = self._nc
        return nc.axes if nc is not None else []

    def symbols(self) -> list[Symbol]:
        """Variables of the PLC program that fit to an axis or a sensor."""
        if self._plc is None:
            raise LinkError("Keine Verbindung zu einem SPS-Programm")
        target = Target(self._plc.target.addr.netid, self._plc.target.addr.port, 5000)
        try:
            found = target.symbols()
        except ERRORS as e:
            raise LinkError(f"Die Variablen der SPS sind nicht lesbar: {e}") from e
        finally:
            target.close()
        return sorted((s for s in found if s.ads_type in NUMBERS), key=lambda s: s.name.lower())

    def read(self) -> tuple[dict[int, float], PlcData | None]:
        """Raw values of the axes by object, and the commands of the PLC (None = no data)."""
        axes: dict[int, float] = {}
        commands = None
        with self._lock:
            if self._broken:
                return {}, None
            start = time.perf_counter()
            try:
                # The PLC comes first: when it attaches a part after a motion, the axes
                # that are read afterwards have certainly reached their target.
                if self._plc is not None:
                    axes, commands = self._plc.read()
                if self._nc is not None:
                    axes |= self._nc.read()
            except ERRORS as e:
                self._lost(e)
                return {}, None
            self.duration = time.perf_counter() - start
        return axes, commands

    def write(self, ctrl: bytes, objects: Mapping[int, bytes], signals: Signals) -> None:
        with self._lock:
            if self._plc is None or self._broken:
                return
            start = time.perf_counter()
            try:
                self._plc.write(ctrl, objects, signals)
            except ERRORS as e:
                self._lost(e)
                return
            self.duration += time.perf_counter() - start

    def close(self) -> None:
        self._stop = True
        self._wake.set()
        self._thread.join(10)

    def _lost(self, e: Exception) -> None:
        log.warning("ADS connection lost: %s", e)
        self.lost = (time.time(), _reason(e))
        self._broken = True
        if time.monotonic() - self._since > RETRY:
            self._wake.set()  # else the error may come again at once, so do not hurry

    # ------------------------------------------------ worker

    def _work(self) -> None:
        looked_up: tuple | None = None  # what the present parts were made for
        while not self._stop:
            scene, needs = self._scene, self._needs
            cfg = scene.ads
            if self._broken or not cfg.enabled or (looked_up and looked_up[0] != needs[0]):
                self._disconnect()
                self._broken = False
            steps = list(self.steps) if self._conn else _steps()
            if cfg.enabled:
                try:
                    if self._conn is None:
                        self._since = time.monotonic()
                    self._connect(scene, needs != looked_up, steps)
                    looked_up = needs
                except ERRORS as e:
                    k = next(k for k, step in enumerate(steps) if step.state == "wait")
                    steps[k].set("error", str(e), getattr(e, "hint", ""))
                    steps[k + 1 :] = _steps()[k + 1 :]
                    self._disconnect()
            self.steps = steps
            self._wake.wait(RETRY if cfg.enabled else None)
            self._wake.clear()
        self._disconnect()

    def _connect(self, scene: Scene, changed: bool, steps: list[Step]) -> None:
        """Do what is missing at the moment."""
        if self._conn is None:
            self._conn = _open(scene.ads, steps)
        if changed or self._nc is None:
            steps[2] = _steps()[2]
            self._swap("_nc", _look_up_nc(scene, steps[2]))
        if changed or self._plc is None or not self._plc.size:
            steps[3] = _steps()[3]
            writing = self._plc is not None and self._plc.size > 0
            self._swap("_plc", _look_up_plc(scene, steps[3], not writing))

    def _disconnect(self) -> None:
        self._swap("_nc", None)
        self._swap("_plc", None)
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _swap(self, name: str, part: NcPart | PlcPart | None) -> None:
        with self._lock:
            old = getattr(self, name)
            setattr(self, name, part)
        if old is not None:
            old.target.close()


def _reason(e: Exception) -> str:
    """Why the connection was lost, for the user."""
    return REASONS.get(getattr(e, "err_code", 0)) or str(e).removeprefix("ADSError: ").rstrip(". ")


def _needs(scene: Scene) -> tuple:
    """Everything in the scene that has to be looked up in the NC or the PLC."""
    objects = tuple(
        (
            o.id,
            o.axis.link.model_dump_json() if o.axis and o.axis.link else "",
            *o.outputs,
        )
        for o in scene.objects
    )
    return scene.ads.model_dump_json(), objects


def _steps() -> list[Step]:
    return [Step("TwinCAT-Rechner"), Step("ADS-Route"), Step("NC-Achsen"), Step("SPS-Programm")]


def _open(cfg: AdsConfig, steps: list[Step]) -> Connection:
    local = _probe(cfg, steps[0])
    hint = (
        f"In TwinCAT muss eine Route zu diesem Rechner eingetragen sein: AmsNetId {local}, IP-Adresse "
        f"{local.removesuffix('.1.1')}, Transport TCP/IP. Der Weg dahin steht in docs/03_ads.md."
    )
    try:
        conn = Connection(cfg, local)
    except ADSError as e:
        raise LinkError(f"Der Router von TwinCAT nimmt die Verbindung nicht an: {e}", hint) from e
    system = Target(conn.net, SYSTEM_PORT)
    try:
        state = system.state()
    except ADSError as e:
        conn.close()
        if e.err_code in ERR_NO_PORT:
            raise LinkError(
                f"Der Router antwortet, kennt aber die AmsNetId {conn.net} nicht",
                "Bitte die AmsNetId der Laufzeit prüfen (Usermode-Runtime: 199.4.42.250.1.1).",
            ) from e
        raise LinkError("Der Router von TwinCAT beantwortet keine ADS-Anfragen", hint) from e
    finally:
        system.close()
    mode = {5: "Run-Modus", 15: "Config-Modus"}.get(state, f"Zustand {state}")
    steps[1].set("ok", f"{conn.net} antwortet ({mode}), eigene AmsNetId {local}")
    return conn


def _probe(cfg: AdsConfig, step: Step) -> str:
    """Check the TCP port of the router and return the own AmsNetId."""
    if os.name == "nt":
        step.set("ok", "Router von TwinCAT auf diesem Rechner")
        return ""
    where = f"{cfg.ip}, TCP-Port {TCP_PORT}"
    try:
        with socket.create_connection((cfg.ip, TCP_PORT), timeout=2.0) as s:
            local = s.getsockname()[0]
    except TimeoutError:
        raise LinkError(
            f"Keine Antwort von {where}",
            "Läuft der Rechner und stimmt die IP-Adresse? Die Windows-Firewall muss eingehende "
            f"Verbindungen auf TCP {TCP_PORT} erlauben.",
        ) from None
    except ConnectionRefusedError:
        raise LinkError(
            f"{where} ist geschlossen",
            "Der Rechner antwortet, aber kein TwinCAT-Router. Läuft TwinCAT?",
        ) from None
    except OSError as e:
        raise LinkError(
            f"{where} ist nicht erreichbar: {e.strerror or e}", "Stimmt die IP-Adresse?"
        ) from None
    step.set("ok", where)
    return cfg.local_net_id.strip() or f"{local}.1.1"


def _look_up_nc(scene: Scene, step: Step) -> NcPart | None:
    target = Target(scene.ads.net_id, scene.ads.nc_port)
    try:
        part = NcPart(target, scene)
    except ERRORS as e:
        target.close()
        if getattr(e, "err_code", 0) not in ERR_NO_PORT:
            raise
        text = "Keine NC gefunden. Läuft TwinCAT im Run-Modus und gibt es eine NC-Konfiguration?"
        step.set("error" if _links(scene, "nc") else "info", text)
        return None
    text = f"{len(part.axes)} Achsen gefunden, {len(part.objects)} verknüpft"
    step.set("error" if part.errors else "ok", ". ".join([text, *part.errors.values()]))
    return part


def _look_up_plc(scene: Scene, step: Step, first: bool) -> PlcPart | None:
    cfg = scene.ads
    target = Target(cfg.net_id, cfg.plc_port)
    try:
        state = target.state()
        part = PlcPart(target, scene, first)
    except ERRORS as e:
        target.close()
        if getattr(e, "err_code", 0) not in ERR_NO_PORT:
            raise
        step.set("info", f"Auf Port {cfg.plc_port} läuft kein SPS-Programm")
        return None
    text = {5: "SPS läuft", 6: "SPS ist gestoppt"}.get(state, f"SPS im Zustand {state}")
    hint = ""
    if part.size:
        text += f", {cfg.gvl} mit {part.size} Objekten"
    elif part.outdated:
        text += f", aber {cfg.gvl} ist anders aufgebaut, als der Simulator es erwartet"
        hint = "Bitte die Bausteine aus dem Ordner plc/Sim neu in das SPS-Projekt übernehmen."
    elif part.occupied:
        text += f", aber ein anderer Simulator schreibt schon in {cfg.gvl}"
        hint = "Dieser hier liest nur mit. Er übernimmt, sobald der andere beendet oder getrennt ist."
    else:
        text += f", aber ohne {cfg.gvl}. Zum Anhängen und für Sensoren die Bausteine aus plc/Sim einbinden"
    wrong = part.errors or part.outdated or part.occupied
    kind = "error" if wrong else "ok" if part.size else "info"
    step.set(kind, ". ".join([text, *part.errors.values()]), hint)
    return part
