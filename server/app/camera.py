"""Relais de la caméra.

La caméra n'accepte en général qu'un seul spectateur. Le serveur ouvre donc un
unique flux et le redistribue. Il l'ouvre quand quelqu'un regarde et le ferme
quelques secondes après le départ du dernier.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Generator

import httpx

from .errors import AppError
from .printer import Printer
from .words import tr

LOG = logging.getLogger("camera")

BOUNDARY = "image"
LINGER = 8
FIRST_FRAME_TIMEOUT = 12
MAX_BUFFER = 8 * 1024 * 1024


class Camera:
    def __init__(self, printer: Printer):
        self.printer = printer
        self._cond = threading.Condition()
        self._frame = b""
        self._number = 0
        self._viewers = 0
        self._last_view = 0.0
        self._thread: threading.Thread | None = None
        self._error = ""

    def snapshot(self) -> bytes:
        for frame in self.frames():
            return frame
        raise AppError(self._error or tr("Caméra indisponible"), 503)

    def frames(self) -> Generator[bytes]:
        with self._cond:
            self._viewers += 1
            seen = self._number
            if self._thread is None:
                self._error = ""
                self._thread = threading.Thread(target=self._read, name="camera", daemon=True)
                self._thread.start()
        try:
            while True:
                with self._cond:
                    ready = self._cond.wait_for(
                        lambda: self._number != seen or self._thread is None, FIRST_FRAME_TIMEOUT)
                    if not ready or self._number == seen:
                        return
                    seen, frame = self._number, self._frame
                yield frame
        finally:
            with self._cond:
                self._viewers -= 1
                self._last_view = time.monotonic()

    def stream(self) -> Generator[bytes]:
        frames = self.frames()
        first = next(frames, None)
        if first is None:
            raise AppError(self._error or tr("Caméra indisponible"), 503)

        def parts() -> Generator[bytes]:
            try:
                yield _part(first)
                for frame in frames:
                    yield _part(frame)
            finally:
                frames.close()

        return parts()

    def _unused(self) -> bool:
        with self._cond:
            return self._viewers == 0 and time.monotonic() - self._last_view > LINGER

    def _read(self) -> None:
        while True:
            self._session()
            # Éteindre avant de se déclarer arrêté : un spectateur arrivé entre
            # les deux verrait sinon sa caméra coupée juste après l'allumage.
            if self._viewers == 0:
                try:
                    self.printer.release_video()
                except AppError:
                    pass
            with self._cond:
                if self._viewers == 0 or self._error:
                    self._thread = None
                    self._cond.notify_all()
                    return

    def _session(self) -> None:
        settings = self.printer.settings
        url = f"http://{settings.printer_host}:{settings.camera_port}/?action=stream"
        try:
            self.printer.set_video(True)
            with httpx.stream("GET", url, timeout=httpx.Timeout(10)) as response:
                buffer = b""
                for chunk in response.iter_raw():
                    buffer += chunk
                    while (end := buffer.find(b"\xff\xd9")) >= 0:
                        start = buffer.find(b"\xff\xd8")
                        if 0 <= start < end:
                            with self._cond:
                                self._frame = buffer[start:end + 2]
                                self._number += 1
                                self._cond.notify_all()
                        buffer = buffer[end + 2:]
                    if len(buffer) > MAX_BUFFER:
                        raise AppError(tr("Flux caméra illisible"), 502)
                    if self._unused():
                        return
            self._error = tr("La caméra a coupé le flux")
        except (AppError, httpx.HTTPError) as err:
            self._error = err.message if isinstance(err, AppError) else tr("Caméra injoignable")
            LOG.warning("caméra : %s", err)


def _part(frame: bytes) -> bytes:
    head = f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(frame)}\r\n\r\n"
    return head.encode() + frame + b"\r\n"
