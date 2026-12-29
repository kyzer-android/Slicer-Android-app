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
from .words import FRENCH, tr

HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252}[A-Za-z0-9])?")
HOST_PORT = re.compile(HOST.pattern + r"(?::[0-9]{1,5})?")
MAX_DEVICES = 20
SERIAL = re.compile(r"[A-Za-z0-9_-]{4,64}")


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
        self.on_plug_change: Callable[[], None] = lambda: None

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
            "plug_host": self.plug["host"],
            "plug_user": self.plug["user"],
            "plug_password_set": bool(self.plug["password"]),
            "plug_id": self.plug["id"],
        }

    @property
    def plug(self) -> dict[str, str]:
        """La prise connectée : le MQTT de Home Assistant et l'appareil choisi."""
        return {key: self._data.get(f"plug_{key}") or "" for key in ("host", "user", "password", "id")}

    def update(self, changes: dict[str, Any]) -> None:
        host = changes.get("printer_host")
        serial = changes.get("printer_serial")
        nozzle = changes.get("nozzle")
        if host and not HOST.fullmatch(host):
            raise AppError(tr("Adresse de l'imprimante incorrecte : une IP comme 192.168.1.50 suffit"))
        if serial and not SERIAL.fullmatch(serial):
            raise AppError(tr("Numéro de série incorrect"))
        if changes.get("plug_host") and not HOST_PORT.fullmatch(changes["plug_host"]):
            raise AppError(tr("Adresse de Home Assistant incorrecte : une IP comme 192.168.1.20 suffit"))
        if nozzle and nozzle not in NOZZLES:
            raise AppError(tr("La buse doit être parmi : {1}", ", ".join(NOZZLES)))
        with self._lock:
            before, plug = self.current, self.plug
            # Une autre imprimante a forcément un autre numéro de série.
            if host is not None and host != before.printer_host and serial is None:
                changes = {**changes, "printer_serial": ""}
            self._data.update({k: v for k, v in changes.items() if v is not None})
            self._save()
            self.current = after = self._merged()
        if (before.printer_host, before.printer_serial, before.printer_access_code) != (
                after.printer_host, after.printer_serial, after.printer_access_code):
            self.on_printer_change()
        if self.plug != plug:
            self.on_plug_change()

    # ── Téléphones à prévenir ───────────────────────────────────────────────

    @property
    def devices(self) -> list[str]:
        """Les jetons Firebase, du plus ancien au plus récent."""
        return list(self._data.get("devices", []))

    def device_language(self, token: str) -> str:
        """Celle de l'appli sur ce téléphone. Avant l'anglais, elle n'était pas notée : c'était le français."""
        return self._data.get("device_languages", {}).get(token, FRENCH)

    def remember_device(self, token: str, language: str = FRENCH) -> None:
        with self._lock:
            known = self.devices
            if token not in known or self.device_language(token) != language:
                kept = (known if token in known else [*known, token])[-MAX_DEVICES:]
                self._data["devices"] = kept
                spoken = {**self._data.get("device_languages", {}), token: language}
                self._data["device_languages"] = {t: spoken[t] for t in kept if t in spoken}
                self._save()

    def forget_device(self, token: str) -> None:
        with self._lock:
            if token in self.devices:
                self._data["devices"] = [t for t in self.devices if t != token]
                self._data.get("device_languages", {}).pop(token, None)
                self._save()

    # ── Plateau ─────────────────────────────────────────────────────────────

    @property
    def plate(self) -> str:
        """La face de la dernière impression lancée d'ici, proposée pour la suivante."""
        return self._data.get("plate") or "textured"

    def remember_plate(self, plate: str) -> None:
        with self._lock:
            if plate != self._data.get("plate"):
                self._data["plate"] = plate
                self._save()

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
