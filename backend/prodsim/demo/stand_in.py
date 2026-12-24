"""The demo projects and the thread that controls the one that is open."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import NamedTuple

from .. import demo
from ..fakeplc import Runtime
from ..project import Project, Workspace
from . import cell, transfer
from .program import CYCLE, Program


class Demo(NamedTuple):
    name: str  # of the project
    create: Callable[[Workspace], Project]
    program: type[Program]


DEMOS = {  # by the kind in Scene.demo, also for the command line
    "montage": Demo(cell.NAME, cell.create, cell.Assembly),
    "umsetzen": Demo(transfer.NAME, transfer.create, transfer.Transfer),
}


class StandIn:
    """Runs the program of a demo in a thread, reachable over ADS."""

    def __init__(self, program: Program):
        self.program = program
        self._runtime = Runtime({501: program.nc, 851: program.plc}, demo.IP)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="demo", daemon=True)
        self._thread.start()

    @property
    def note(self) -> str:
        return self.program.note

    def close(self) -> None:
        self._stop.set()
        self._thread.join(2)
        self._runtime.close()

    def _run(self) -> None:
        due = time.perf_counter()
        while not self._stop.is_set():
            self.program.cycle()
            due = max(due + CYCLE, time.perf_counter() - 0.05)
            time.sleep(max(due - time.perf_counter(), 0))
