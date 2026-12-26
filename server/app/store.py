"""Ce qui se règle depuis l'appli, sans toucher au compose ni redémarrer.

Les variables d'environnement ne servent que de valeurs de départ. Ce fichier
contient le code d'accès de l'imprimante : il n'est lisible que par le serveur.
"""

from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .config import NOZZLES, Settings, machine_name
from .errors import AppError

HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252}[A-Za-z0-9])?")
SERIAL = re.compile(r"[A-Za-z0-9_-]{4,64}")
LEVELING_EVERY = 10


class Store:
    def __init__(self, settings: Settings):
        self.path = settings.data_dir / "settings.json"
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        self._base = settings
        self.current = self._merged()
        self.on_printer_change: Callable[[], None] = lambda: None

    def _merged(self) -> Settings:
        saved = self._data
        return replace(
            self._base,
            machine=machine_name(saved["nozzle"]) if saved.get("nozzle") in NOZZLES else self._base.machine,
            printer_host=saved.get("printer_host", self._base.printer_host),
            printer_serial=saved.get("printer_serial", self._base.printer_serial),
            printer_access_code=saved.get("printer_access_code") or self._base.printer_access_code,
        )

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
            json.dump(self._data, out, ensure_ascii=False, indent=1)
        tmp.replace(self.path)

    # ── Imprimante et buse ──────────────────────────────────────────────────

    def public(self) -> dict[str, Any]:
        now = self.current
        return {
            "printer_host": now.printer_host,
            "printer_serial": now.printer_serial,
            "access_code_set": now.printer_access_code != "123456",
            "nozzle": now.nozzle,
            "nozzles": list(NOZZLES),
        }

    def update(self, changes: dict[str, Any]) -> None:
        host = changes.get("printer_host")
        serial = changes.get("printer_serial")
        nozzle = changes.get("nozzle")
        if host and not HOST.fullmatch(host):
            raise AppError("Adresse de l'imprimante incorrecte : une IP comme 192.168.1.50 suffit")
        if serial and not SERIAL.fullmatch(serial):
            raise AppError("Numéro de série incorrect")
        if nozzle and nozzle not in NOZZLES:
            raise AppError(f"La buse doit être parmi : {', '.join(NOZZLES)}")
        with self._lock:
            before = self.current
            # Une autre imprimante a forcément un autre numéro de série.
            if host is not None and host != before.printer_host and serial is None:
                changes = {**changes, "printer_serial": ""}
            self._data.update({k: v for k, v in changes.items() if v is not None})
            if nozzle and nozzle != before.nozzle:
                self._data.setdefault("leveling", {})["nozzle_changed"] = True
            self._save()
            self.current = after = self._merged()
        if (before.printer_host, before.printer_serial, before.printer_access_code) != (
                after.printer_host, after.printer_serial, after.printer_access_code):
            self.on_printer_change()

    # ── Bobines ─────────────────────────────────────────────────────────────

    @staticmethod
    def _spool(tray: dict[str, Any]) -> str:
        return "|".join(str(tray.get(k) or "").strip().lower() for k in ("brand", "material", "name"))

    def chosen_preset(self, tray: dict[str, Any]) -> str | None:
        return self._data.get("spool_presets", {}).get(self._spool(tray))

    def choose_preset(self, tray: dict[str, Any], preset: str | None) -> None:
        """Retient le profil choisi pour ce type de bobine, ou l'oublie."""
        with self._lock:
            chosen = self._data.setdefault("spool_presets", {})
            if preset:
                chosen[self._spool(tray)] = preset
            else:
                chosen.pop(self._spool(tray), None)
            self._save()

    def last_trays(self) -> list[dict[str, Any]]:
        return self._data.get("last_trays", [])

    def remember_trays(self, trays: list[dict[str, Any]]) -> None:
        with self._lock:
            if trays and trays != self._data.get("last_trays"):
                self._data["last_trays"] = trays
                self._save()

    # ── Nivellement ─────────────────────────────────────────────────────────
    #
    # Constaté sur une vraie Carbon 2 (02.02.00.03) : case décochée, rien n'est
    # mesuré, même si le G-code contient sa ligne de nivellement. Case cochée,
    # tout le plateau est mesuré, puis la zone de la pièce après la chauffe.

    def leveling_advice(self, area: list[float] | None) -> dict[str, Any]:
        """Faut-il niveler avant cette impression, et pourquoi."""
        state = self._data.get("leveling", {})
        since, measured = state.get("since"), state.get("area")
        reason = None
        if state.get("nozzle_changed"):
            reason = "La buse a été changée"
        elif since is None:
            reason = "Aucun nivellement connu de l'appli"
        elif since >= LEVELING_EVERY:
            reason = f"{since} impressions depuis le dernier nivellement"
        elif area and measured and not (
                measured[0] <= area[0] and measured[1] <= area[1] and measured[2] >= area[2] and measured[3] >= area[3]):
            reason = "Pièce plus grande que la zone mesurée au dernier nivellement"
        return {"checked": reason is not None, "reason": reason, "since": since}

    def printed(self, leveled: bool, area: list[float] | None) -> None:
        with self._lock:
            if leveled:
                self._data["leveling"] = {"since": 0, "area": area}
            else:
                state = self._data.setdefault("leveling", {})
                if state.get("since") is not None:
                    state["since"] += 1
            self._save()
