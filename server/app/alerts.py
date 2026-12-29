"""Prévient quand une impression se termine, manque de filament ou tombe en panne.

Seulement pour une impression en cours, et une fois par événement : le reste se
voit déjà sur l'écran de la machine ou dans l'appli.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from .printer import Printer
from .words import tr

LOG = logging.getLogger("alerts")

TICK = 15  # s
CLEARED = 60  # s sans le problème avant de le signaler de nouveau
SILENCE = 5 * 60  # s sans réponse de l'imprimante, pour ne pas s'alarmer d'un Wi-Fi capricieux
DONE, STOPPING, EMPTY = 2077, (2503, 2504), 2505
EMPTY_CODES, SYSTEM_ERROR = (109, 1211), 803


class Print:
    """L'impression suivie."""

    def __init__(self, filename: str):
        self.filename = filename
        self.name = filename.removesuffix(".gcode")
        self.progress = 0
        self.all_layers = False
        self.told: dict[Any, float] = {}  # problème signalé -> dernière fois où il était là
        self.silent_since: float | None = None

    @property
    def complete(self) -> bool:
        return self.progress >= 100 or self.all_layers


class Alerts:
    def __init__(self, printer: Printer, send: Callable[[str, str], None]):
        self.printer = printer
        self._send = send
        self.on_complete: Callable[[str], None] = lambda _filename: None  # impression allée au bout
        self._print: Print | None = None
        self._over = False  # finie, mais la machine n'a pas encore quitté l'état « impression »
        self._ended = ""
        self._queue: queue.SimpleQueue[dict[str, Any] | None] = queue.SimpleQueue()
        self._last: Any = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.printer.on_status = self._changed
        self._thread = threading.Thread(target=self._run, name="alerts", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.printer.on_status = lambda: None
        self._queue.put(None)
        if self._thread:
            self._thread.join(timeout=5)

    def _changed(self) -> None:
        """Appelé à chaque message de l'imprimante : on ne garde que ce qui compte, l'envoi se fait ailleurs."""
        status = self.printer.status()
        job = status.get("job") or {}
        seen = [status.get(k) for k in ("online", "idle", "printing", "step_code", "faults")] + [
            job.get(k) for k in ("filename", "progress", "layer")]
        if seen != self._last:
            self._last = seen
            self._queue.put(status)

    def _run(self) -> None:
        while True:
            try:
                status = self._queue.get(timeout=TICK)
            except queue.Empty:
                status = self.printer.status()
            if status is None:
                return
            try:
                self.look(status, time.monotonic())
            except Exception:  # une alerte ratée ne doit pas arrêter les suivantes
                LOG.exception("alerte impossible")

    def look(self, status: dict[str, Any], now: float) -> None:
        current = self._print
        if not status["online"]:
            if current:
                self._silent(current, now)
            return
        job, step = status.get("job") or {}, status.get("step_code")
        working = status["printing"] and step != DONE and step not in STOPPING
        self._over = self._over and status["printing"] and job.get("filename") == self._ended
        if working and job.get("filename") and not self._over and (not current or current.filename != job["filename"]):
            current = self._print = Print(job["filename"])
            self.printer.stop_asked = False
        if not current:
            return
        current.silent_since = None
        current.told.pop("silence", None)
        if working:
            if job.get("progress") is not None:
                current.progress = job["progress"]
            layer, layers = job.get("layer"), job.get("layers")
            current.all_layers = bool(layer and layers and layer >= layers)
        self._problems(current, status, step, now)
        stopped = step in STOPPING or (self.printer.stop_asked and not status["printing"])
        complete = step == DONE or (not status["printing"] and current.complete)
        if not (stopped or complete or status["idle"]):
            return
        self._print, self._ended, self._over = None, current.filename, status["printing"]
        if stopped:
            return  # exprès, depuis l'appli ou l'écran de la machine
        if complete:
            self.on_complete(current.filename)
            self._send(tr("Impression terminée"), tr("« {1} » est prête.", current.name))
        else:
            self._send(tr("Impression arrêtée"), tr("« {1} » n'est plus en cours, elle en était à {2} %.", current.name, current.progress))

    def _silent(self, current: Print, now: float) -> None:
        current.silent_since = current.silent_since or now
        if now - current.silent_since >= SILENCE and "silence" not in current.told:
            current.told["silence"] = now
            self._send(tr("Imprimante injoignable"), tr("Elle ne répond plus depuis 5 minutes, pendant « {1} ».", current.name))

    def _problems(self, current: Print, status: dict[str, Any], step: Any, now: float) -> None:
        found: dict[Any, tuple[str, str]] = {}
        faults = {fault["code"]: fault["message"] for fault in status["faults"]}
        if step == EMPTY or any(code in faults for code in EMPTY_CODES):
            found["empty"] = (
                tr("Bobine vide"), tr("« {1} » est en pause. Recharge la bobine au même emplacement, puis touche Reprendre.", current.name))
        for code, message in faults.items():
            # Reprendre sur une bobine encore vide donne aussi une erreur système.
            if code not in EMPTY_CODES and not (code == SYSTEM_ERROR and ("empty" in found or "empty" in current.told)):
                found[code] = (tr("Problème d'impression"), tr("{1} (code {2})", message, code))
        for key, (title, text) in found.items():
            if key not in current.told:
                self._send(title, text)
            current.told[key] = now
        for key, last in list(current.told.items()):
            if key not in found and now - last >= CLEARED:
                del current.told[key]
