"""Comment chaque G-code a été tranché, dans un petit fichier texte par pièce.

L'imprimante ne donne que la durée, le poids et les couleurs, et le tranchage est
effacé une fois la pièce imprimée. Ces fichiers restent, pour relancer la pièce en
connaissance de cause. Une ligne par réglage : « layer = 0.2 ».
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

KEPT = 500
SAFE = re.compile(r"[A-Za-z0-9 .()+_-]+\.gcode")  # les noms donnés par gcode_name
# Le slicer donne une température par type de plateau.
BED_TEMPERATURE = {"textured": "textured_plate_temp", "smooth": "hot_plate_temp"}


def describe(config: dict[str, str], tools: list[int], plate: str) -> dict[str, str]:
    """Les réglages utiles, lus dans le G-code produit : ce sont ceux qui seront vraiment imprimés."""
    def used(key: str, separator: str) -> str:
        """Les valeurs des filaments qui servent, sans répétition."""
        values = [v.strip().strip('"') for v in config.get(key, "").split(separator)]
        return ", ".join(dict.fromkeys(values[t] for t in tools if t < len(values) and values[t]))

    def short(name: str) -> str:
        return re.sub(r" @[^,]*", "", name)

    found = {
        "filament": short(used("filament_settings_id", ";")),
        "profile": short(config.get("print_settings_id", "").strip('"')),
        "layer": config.get("layer_height", ""),
        "walls": config.get("wall_loops", ""),
        "infill": config.get("sparse_infill_density", ""),
        "supports": {"0": "no", "1": "yes"}.get(config.get("enable_support", ""), ""),
        "nozzle": used("nozzle_temperature", ","),
        "bed": used(BED_TEMPERATURE[plate], ","),
    }
    return {key: value for key, value in found.items() if value}


class Slicings:
    def __init__(self, data_dir: Path):
        self.folder = data_dir / "slicings"
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path | None:
        return self.folder / f"{name}.txt" if SAFE.fullmatch(name) else None

    def keep(self, name: str, details: dict[str, str] | None, sliced: int) -> None:
        """Remplace les infos d'un ancien fichier du même nom."""
        path = self._path(name)
        if path is None:
            return
        if not details:
            self.forget(name)
            return
        date = datetime.fromtimestamp(sliced, timezone.utc).isoformat(timespec="seconds")
        lines = [f"{key} = {' '.join(str(value).split())}" for key, value in {"date": date, **details}.items()]
        tmp = path.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(path)
        for old in sorted(self.folder.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)[KEPT:]:
            old.unlink(missing_ok=True)

    def get(self, name: str) -> dict[str, Any] | None:
        path = self._path(name)
        try:
            text = path.read_text(encoding="utf-8") if path else ""
        except (OSError, ValueError):
            return None
        found: dict[str, Any] = dict(line.split(" = ", 1) for line in text.splitlines() if " = " in line)
        try:
            found["date"] = int(datetime.fromisoformat(found["date"]).timestamp())
        except (KeyError, ValueError):
            found.pop("date", None)
        return found or None

    def forget(self, name: str) -> None:
        if path := self._path(name):
            path.unlink(missing_ok=True)
