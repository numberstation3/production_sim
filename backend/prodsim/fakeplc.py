"""Stand-in for a TwinCAT runtime: answers ADS requests over TCP.

It is used by the tests and by the demo, so both use the real way over ADS. It knows
just the requests of the simulator and is no controller.
"""

from __future__ import annotations

import contextlib
import socket
import struct
import threading
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from . import plcif
from .ads import (
    NC_AXIS,
    NC_AXIS_STATE,
    NC_GENERAL,
    SUM_READ,
    SUM_WRITE,
    SYM_HANDLE,
    SYM_INFO,
    SYM_RELEASE,
    SYM_UPLOAD,
    SYM_UPLOAD_INFO,
    SYM_VALUE,
    SYM_VERSION,
    TCP_PORT,
)

NET_ID = "199.4.42.250.1.1"
RUN, STOP = 5, 6

NO_PORT, NO_SERVICE, NO_GROUP, NO_OFFSET = 0x06, 0x701, 0x702, 0x703
BAD_SIZE, NO_SYMBOL, OLD_HANDLE = 0x705, 0x710, 0x711


class Fault(Exception):
    def __init__(self, code: int):
        super().__init__(hex(code))
        self.code = code


class Device:
    """One ADS port. Sum commands are carried out here."""

    state = RUN
    knows_sum = True

    def __init__(self) -> None:
        self.lock = threading.RLock()  # held for one request or one PLC cycle

    def read(self, group: int, offset: int, size: int) -> bytes:
        raise Fault(NO_GROUP)

    def write(self, group: int, offset: int, data: bytes) -> None:
        raise Fault(NO_GROUP)

    def read_write(self, group: int, offset: int, size: int, data: bytes) -> bytes:
        if group not in (SUM_READ, SUM_WRITE) or not self.knows_sum:
            raise Fault(NO_GROUP)
        items = list(struct.iter_unpack("<3I", data[: 12 * offset]))
        data = data[12 * offset :]
        errors, result = [], []
        for g, o, n in items:
            code, value = 0, bytes(n)
            try:
                if group == SUM_READ:
                    value = self.read(g, o, n).ljust(n, b"\0")
                else:
                    self.write(g, o, data[:n])
                    data = data[n:]
            except Fault as e:
                code = e.code
            errors.append(struct.pack("<I", code))
            result.append(value if group == SUM_READ else b"")
        return b"".join(errors + result)


class System(Device):
    """System service, port 10000."""


@dataclass
class NcAxis:
    id: int
    name: str
    unit: str = "mm"
    actual: float = 0.0
    set: float = 0.0


class Nc(Device):
    def __init__(self, axes: list[NcAxis]):
        super().__init__()
        self.axes = axes

    def read(self, group: int, offset: int, size: int) -> bytes:
        if group == NC_GENERAL and offset == 0x03:
            return struct.pack("<I", len(self.axes))
        if group == NC_GENERAL and offset == 0x33:
            return b"".join(struct.pack("<I", a.id) for a in self.axes)[:size]
        for a in self.axes:
            values: dict[tuple[int, int], bytes] = {
                (NC_AXIS + a.id, 0x02): a.name.encode("cp1252") + b"\0",
                (NC_AXIS + a.id, 0x05): a.unit.encode("cp1252") + b"\0",
                (NC_AXIS_STATE + a.id, 0x0A): struct.pack("<d", a.set),
                (NC_AXIS_STATE + a.id, 0x10002): struct.pack("<d", a.actual),
            }
            if (group, offset) in values:
                return values[group, offset][:size]
        raise Fault(NO_OFFSET)


@dataclass
class Variable:
    type_name: str
    ads_type: int
    offset: int
    size: int


SIMPLE = {"BOOL": (33, 1), "INT": (2, 2), "REAL": (4, 4), "LREAL": (5, 8)}


class Plc(Device):
    """PLC program with GVL_Sim and some more variables."""

    def __init__(self, objects: int = 200, variables: Mapping[str, str] | None = None):
        super().__init__()
        self.version = 1
        self.variables: dict[str, Variable] = {}
        self._names: dict[str, str] = {}
        self._handles: dict[int, Variable] = {}
        size = 0

        def add(name: str, type_name: str, ads_type: int, n: int) -> int:
            nonlocal size
            self.variables[name.upper()] = Variable(type_name, ads_type, size, n)
            self._names[name.upper()] = name
            size += n + -n % 8
            return size - n - -n % 8

        for name, type_name in (variables or {}).items():
            add(name, type_name, *SIMPLE[type_name])
        ctrl = array = 0
        if objects:
            ctrl = add("GVL_Sim.stCtrl", "ST_SimCtrl", 65, plcif.CTRL.itemsize)
            kind = f"ARRAY [1..{objects}] OF ST_SimObject"
            array = add("GVL_Sim.aObj", kind, 65, plcif.OBJ.itemsize * objects)
        self.memory = bytearray(size)
        self.count = objects
        if objects:
            self.ctrl = np.frombuffer(self.memory, plcif.CTRL, 1, ctrl)[0:1].view(np.recarray)
            self.obj = np.frombuffer(self.memory, plcif.OBJ, objects, array)

    def change_program(self) -> None:
        """Like an online change: all handles become invalid."""
        with self.lock:
            self.version = self.version % 255 + 1
            self._handles.clear()

    def __getitem__(self, name: str) -> float:
        v = self.variables[name.upper()]
        kind = {33: "<?", 2: "<h", 4: "<f", 5: "<d"}[v.ads_type]
        return struct.unpack_from(kind, self.memory, v.offset)[0]

    def __setitem__(self, name: str, value: float) -> None:
        v = self.variables[name.upper()]
        kind = {33: "<?", 2: "<h", 4: "<f", 5: "<d"}[v.ads_type]
        struct.pack_into(kind, self.memory, v.offset, value)

    def _find(self, name: str) -> Variable:
        name = name.upper()
        if name in self.variables:
            return self.variables[name]
        start = "GVL_SIM.AOBJ["
        if self.count and name.startswith(start) and 1 <= (n := int(name[len(start) : -1])) <= self.count:
            v, size = self.variables[start[:-1]], plcif.OBJ.itemsize
            return Variable("ST_SimObject", 65, v.offset + (n - 1) * size, size)
        raise Fault(NO_SYMBOL)

    def _by_handle(self, handle: int, size: int) -> Variable:
        if handle not in self._handles:
            raise Fault(OLD_HANDLE)
        v = self._handles[handle]
        if size > v.size:
            raise Fault(BAD_SIZE)
        return v

    def _entry(self, name: str, v: Variable) -> bytes:
        texts = [t.encode("cp1252") for t in (name, v.type_name, "")]
        tail = b"".join(t + b"\0" for t in texts)
        head = (0x4040, v.offset, v.size, v.ads_type, 8, *(len(t) for t in texts))
        return struct.pack("<6I3H", 30 + len(tail), *head) + tail

    def read(self, group: int, offset: int, size: int) -> bytes:
        if group == SYM_VALUE:
            v = self._by_handle(offset, size)
            return bytes(self.memory[v.offset : v.offset + size])
        if group == SYM_VERSION:
            return bytes([self.version])
        entries = [self._entry(self._names[k], v) for k, v in self.variables.items()]
        if group == SYM_UPLOAD_INFO:
            return struct.pack("<2I", len(entries), sum(map(len, entries)))
        if group == SYM_UPLOAD:
            return b"".join(entries)[:size]
        raise Fault(NO_GROUP)

    def write(self, group: int, offset: int, data: bytes) -> None:
        if group == SYM_VALUE:
            v = self._by_handle(offset, len(data))
            self.memory[v.offset : v.offset + len(data)] = data
        elif group == SYM_RELEASE:
            self._handles.pop(struct.unpack("<I", data)[0], None)
        else:
            raise Fault(NO_GROUP)

    def read_write(self, group: int, offset: int, size: int, data: bytes) -> bytes:
        if group in (SYM_HANDLE, SYM_INFO):
            name = data.split(b"\0")[0].decode("cp1252")
            v = self._find(name)
            if group == SYM_INFO:
                return self._entry(name, v)
            handle = 0x100 + len(self._handles) + 0x1000 * self.version
            while handle in self._handles:
                handle += 1
            self._handles[handle] = v
            return struct.pack("<I", handle)
        return super().read_write(group, offset, size, data)

    @property
    def open_handles(self) -> int:
        return len(self._handles)


class Runtime:
    """TCP server with the devices by ADS port."""

    def __init__(self, devices: Mapping[int, Device], ip: str = "127.0.0.1", net_id: str = NET_ID):
        self.devices = {10000: System(), **devices}
        self.net_id = bytes(int(n) for n in net_id.split("."))
        self.clients: list[socket.socket] = []
        self._server = socket.create_server((ip, TCP_PORT))
        self._closed = False
        threading.Thread(target=self._accept, name="fakeplc", daemon=True).start()

    def close(self) -> None:
        self._closed = True
        self._server.shutdown(socket.SHUT_RDWR)
        self._server.close()
        for c in self.clients:
            with contextlib.suppress(OSError):
                c.shutdown(socket.SHUT_RDWR)
            c.close()

    def _accept(self) -> None:
        while not self._closed:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.clients.append(client)
            threading.Thread(target=self._serve, args=(client,), name="fakeplc-client", daemon=True).start()

    def _serve(self, client: socket.socket) -> None:
        stream = client.makefile("rb")
        try:
            while len(head := stream.read(6)) == 6:
                frame = stream.read(struct.unpack("<HI", head)[1])
                target, port, source, source_port, command, _, _, _, invoke = struct.unpack_from(
                    "<6sH6sHHHIII", frame
                )
                error, data = 0, b""
                device = self.devices.get(port)
                if target != self.net_id:
                    error = 0x07
                elif device is None:
                    error = NO_PORT
                else:
                    with device.lock:
                        data = _answer(device, command, frame[32:])
                reply = struct.pack(
                    "<6sH6sHHHIII", source, source_port, target, port, command, 5, len(data), error, invoke
                )
                client.sendall(struct.pack("<HI", 0, len(reply) + len(data)) + reply + data)
        except (OSError, ValueError):
            pass  # connection closed


def _answer(device: Device, command: int, data: bytes) -> bytes:
    """Result of a request, starts with the ADS error code."""
    try:
        if command == 2:
            value = device.read(*struct.unpack("<3I", data))
            return struct.pack("<2I", 0, len(value)) + value
        if command == 3:
            group, offset, _ = struct.unpack_from("<3I", data)
            device.write(group, offset, data[12:])
            return struct.pack("<I", 0)
        if command == 4:
            return struct.pack("<I2H", 0, device.state, 0)
        if command == 9:
            group, offset, size, _ = struct.unpack_from("<4I", data)
            value = device.read_write(group, offset, size, data[16:])
            return struct.pack("<2I", 0, len(value)) + value
        return struct.pack("<I", NO_SERVICE)
    except Fault as e:
        return struct.pack("<I", e.code) + (b"" if command == 3 else bytes(4))
