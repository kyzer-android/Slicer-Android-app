"""Profils ElegooSlicer : machine, impression (process) et filament.

Un profil ne contient que ses différences avec son parent (`inherits`). La
ligne de commande du slicer ne reconstitue pas cette chaîne de façon fiable :
un profil incomplet serait tranché avec des valeurs par défaut, sans erreur.
On fusionne donc toute la chaîne ici.

Adapté de nict41/nict41-s-HA-Apps (MIT, voir THIRD_PARTY_NOTICES.md).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .errors import AppError
from .words import tr

TYPES = ("machine", "process", "filament")
# Seuls ces dossiers servent à une Carbon 2 ; lire les autres marques
# ralentirait le démarrage et mélangerait des parents homonymes.
VENDORS = ("Elegoo", "OrcaFilamentLibrary")
MAX_DEPTH = 20
MAX_PRESET_BYTES = 1024 * 1024

Preset = dict[str, Any]


class PresetStore:
    def __init__(self, system_root: Path, user_root: Path, machine: str):
        self.machine = machine
        self.user_root = user_root
        self._system: dict[tuple[str, str], Preset] = {}
        for vendor in VENDORS:
            for path in sorted((system_root / vendor).rglob("*.json")):
                data = self._read(path)
                if data and data.get("type") in TYPES:
                    self._system.setdefault((data["type"], data["name"]), data)
        self._user: dict[tuple[str, str], Preset] = {}
        self.reload_user()

    @staticmethod
    def _read(path: Path) -> Preset | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and isinstance(data.get("name"), str) else None

    def reload_user(self) -> None:
        user = {}
        for kind in TYPES:
            for path in sorted((self.user_root / kind).glob("*.json")):
                if data := self._read(path):
                    user[(kind, data["name"])] = data
        self._user = user

    def _find(self, kind: str, name: str) -> tuple[Preset, bool]:
        key = (kind, name)
        if key in self._user:
            return self._user[key], True
        if key in self._system:
            return self._system[key], False
        raise AppError(tr("Profil {1} introuvable : {2}", kind, name), 404)

    def resolve(self, kind: str, name: str) -> Preset:
        """Le profil complet, avec tous ses parents fusionnés."""
        chain: list[tuple[str, Preset, bool]] = []
        current: str | None = name
        while current:
            if len(chain) >= MAX_DEPTH or any(current == seen for seen, _, _ in chain):
                raise AppError(tr("Héritage en boucle dans le profil {1}", name))
            data, is_user = self._find(kind, current)
            chain.append((current, data, is_user))
            current = data.get("inherits") or None

        merged: Preset = {}
        for _, data, _ in reversed(chain):
            merged.update(data)
        # Le slicer reconnaît l'imprimante par le nom du profil système.
        base = next(
            (n for n, d, user in chain if not user and d.get("instantiation") != "false"), ""
        )
        is_system = base == name
        merged.update(
            name=name,
            type=kind,
            instantiation="true",
            inherits="" if is_system else base,
        )
        merged["from"] = "system" if is_system else "User"
        return merged

    def compatible(self, kind: str) -> list[dict[str, Any]]:
        """Profils utilisables sur la machine configurée, les tiens d'abord."""
        out = []
        for source, is_user in ((self._user, True), (self._system, False)):
            for (k, name), data in source.items():
                if k != kind or (not is_user and data.get("instantiation") == "false"):
                    continue
                try:
                    full = self.resolve(kind, name)
                except AppError:
                    continue  # parent absent : inutilisable
                if self.machine not in (full.get("compatible_printers") or []):
                    continue
                item: dict[str, Any] = {"name": name, "user": is_user}
                if kind == "filament":
                    item["type"] = _first(full.get("filament_type"))
                    item["nozzle_temperature"] = _first(full.get("nozzle_temperature"))
                else:
                    item["layer_height"] = _first(full.get("layer_height"))
                out.append(item)
        return sorted(out, key=lambda p: (not p["user"], p["name"]))

    def require(self, kind: str, name: str) -> Preset:
        """Comme resolve(), mais refuse un profil prévu pour une autre machine."""
        full = self.resolve(kind, name)
        if kind != "machine" and self.machine not in (full.get("compatible_printers") or []):
            raise AppError(tr("Le profil « {1} » n'est pas prévu pour {2}", name, self.machine))
        return full

    def closest_process(self, layer_height: str) -> Preset:
        """Le profil Elegoo de même hauteur de couche, de préférence « Standard »."""
        def rank(name: str) -> tuple[float, bool, str]:
            height = float(self.resolve("process", name).get("layer_height") or 0.2)
            return abs(height - wanted), "Standard" not in name, name

        try:
            wanted = float(layer_height)
        except ValueError:
            wanted = 0.2
        names = [p["name"] for p in self.compatible("process") if not p["user"]]
        return self.require("process", min(names, key=rank))

    def for_tray(self, brand: str, material: str, name: str) -> str | None:
        """Le profil d'une bobine, d'après ce que l'imprimante sait d'elle."""
        found = {p["name"].lower(): p["name"] for p in self.compatible("filament")
                 if (p["type"] or "").upper() == material.upper()}
        wanted = []
        if brand.lower() == "elegoo":
            wanted += [f"elegoo {name.lower().removeprefix('elegoo ')} @ecc2", f"elegoo {material.lower()} @ecc2"]
        for candidate in wanted:
            if candidate in found:
                return found[candidate]
        generic = next((v for k, v in found.items() if k.startswith(f"generic {material.lower()} @")), None)
        return generic or self.suggest_filament(material)

    def suggest_filament(self, material: str) -> str | None:
        """Le profil Elegoo générique pour une matière (PLA, PETG...)."""
        names = {p["name"] for p in self.compatible("filament") if p["type"] == material}
        preferred = f"Elegoo {material} @ECC2"
        return preferred if preferred in names else (min(names, key=len) if names else None)

    def add_user(self, raw: bytes, kind: str) -> str:
        """Enregistre un profil exporté d'ElegooSlicer (.json)."""
        if kind not in ("process", "filament"):
            raise AppError(tr("Le type doit être process ou filament"))
        if len(raw) > MAX_PRESET_BYTES:
            raise AppError(tr("Profil trop volumineux"), 413)
        try:
            data = json.loads(raw)
        except ValueError:
            raise AppError(tr("Ce fichier n'est pas un profil JSON valide")) from None
        if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"]:
            raise AppError(tr("Ce fichier n'est pas un profil ElegooSlicer (champ « name » absent)"))
        name = data["name"]
        if (kind, name) in self._system:
            raise AppError(tr("« {1} » est déjà le nom d'un profil officiel : renomme le tien", name))
        folder = self.user_root / kind
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (re.sub(r"[^\w .@+-]+", "_", name)[:120] + ".json")
        path.write_bytes(raw)
        self.reload_user()
        try:
            self.require(kind, name)
        except AppError:
            path.unlink()
            self.reload_user()
            raise
        return name


def _first(value: Any) -> Any:
    return value[0] if isinstance(value, list) and value else value
