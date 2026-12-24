"""Starts the process of the cameras and looks after it."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from typing import Any

log = logging.getLogger(__name__)

RETRY = 5.0  # seconds between two starts if it ends by itself


class CameraProcess:
    """Runs as long as the project has a camera."""

    def __init__(self, url: str, host: str) -> None:
        """url: address of the simulator, host: where the cameras can be reached."""
        self.command = [sys.executable, "-m", "prodsim.camera", url, "--host", host]
        self.states: dict[str, Any] = {}  # by the number of the camera, reported by the process
        self.note = ""
        self._process: subprocess.Popen | None = None
        self._wanted = False
        self._started = -RETRY
        self._lock = threading.Lock()

    def need(self, wanted: bool) -> None:
        with self._lock:
            self._wanted = wanted
            if not wanted:
                self._stop()
        self.watch()

    def watch(self) -> None:
        """Start it if it does not run, call this regularly."""
        with self._lock:
            if self._process is not None and self._process.poll() is not None:
                code, self._process = self._process.returncode, None
                self.note, self.states = f"Der Kameraprozess ist abgebrochen (Code {code})", {}
                log.warning("the camera process has ended with code %s", code)
            if self._wanted and self._process is None and time.monotonic() - self._started >= RETRY:
                self._started = time.monotonic()
                # in an own session, so Ctrl+C in the terminal only reaches the simulator
                self._process = subprocess.Popen(self.command, start_new_session=True)

    def report(self, states: dict[str, Any]) -> None:
        self.states, self.note = states, ""

    def _stop(self) -> None:
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(3)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        self._process, self.states, self.note, self._started = None, {}, "", -RETRY

    def close(self) -> None:
        self.need(False)
