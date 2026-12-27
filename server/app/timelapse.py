"""Crée la vidéo du timelapse dès qu'une impression est terminée.

Pendant l'impression, la machine ne garde que des images. Elle n'en fait une
vidéo que sur demande, au repos, et reste occupée plusieurs minutes.
"""

from __future__ import annotations

import logging
import threading
import time

from .errors import AppError
from .printer import Printer

LOG = logging.getLogger("timelapse")

WATCH = 3
PATIENCE = 60  # s laissées à l'imprimante pour noter la fin, puis pour commencer la vidéo
IDLE_MAX = 15 * 60  # s d'attente si la machine fait autre chose
DONE = 2077


class Timelapse:
    def __init__(self, printer: Printer):
        self.printer = printer
        self._lock = threading.Lock()
        self._filename = ""  # impression terminée dont la vidéo reste à demander
        self._deadline = 0.0
        self._idle_since: float | None = None
        self._asked_until = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="timelapse", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    def finished(self, filename: str) -> None:
        """Une impression vient d'aller au bout."""
        with self._lock:
            self._filename, self._deadline, self._idle_since = filename, time.monotonic() + IDLE_MAX, None

    @property
    def pending(self) -> bool:
        """Une vidéo va être créée, mais la machine ne l'annonce pas encore : il ne faut pas l'éteindre."""
        return bool(self._filename) or time.monotonic() < self._asked_until

    def _run(self) -> None:
        while not self._stop.wait(WATCH):
            if self._asked_until and self.printer.status().get("rendering"):
                self._asked_until = 0.0  # la machine l'annonce elle-même, jusqu'à la fin
            if filename := self._filename:
                try:
                    over = self._look(filename)
                except AppError as err:
                    LOG.info("vidéo de %s en attente : %s", filename, err)
                    over = time.monotonic() > self._deadline
                if over:
                    with self._lock:
                        if self._filename == filename:
                            self._filename = ""

    def _look(self, filename: str) -> bool:
        """Demande la vidéo si c'est le moment. Vrai quand il n'y a plus rien à faire."""
        now = time.monotonic()
        with self.printer.exclusive():
            status = self.printer.fresh()
            if status.get("printing") and status.get("step_code") != DONE:
                return True  # une autre impression a commencé : le bouton de l'historique reste là
            if not status.get("idle"):
                return now > self._deadline
            self._idle_since = self._idle_since or now
            last = next(iter(self.printer.history()), None)
            if last and last["filename"] == filename and last["result"] == "Terminée" and last["timelapse_to_render"]:
                # Demandée une seule fois, même si la réponse se perd.
                self._asked_until = now + PATIENCE
                self._filename = ""
                LOG.info("création de la vidéo de %s", filename)
                self.printer.render_timelapse(last["timelapse_to_render"])
                return True
        return now - self._idle_since > PATIENCE  # sans timelapse, il n'y a rien à créer
