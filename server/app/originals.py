"""Le modèle d'où vient chaque G-code de l'imprimante, pour pouvoir le retrancher.

Un G-code ne contient plus la pièce. On note donc sous son nom le modèle et le
plateau ; le modèle reste sur le serveur tant qu'un de ses G-codes existe.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


class Originals:
    def __init__(self, data_dir: Path):
        self.folder = data_dir / "originals"
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        return self.folder / (hashlib.sha256(name.encode()).hexdigest()[:32] + ".json")

    def keep(self, name: str, model_id: str, plate_index: int) -> None:
        path = self._path(name)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"name": name, "model_id": model_id, "plate_index": plate_index}), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def _read(path: Path) -> dict[str, Any] | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def get(self, name: str) -> dict[str, Any] | None:
        return self._read(self._path(name))

    def all(self) -> list[dict[str, Any]]:
        return [found for path in self.folder.glob("*.json") if (found := self._read(path))]

    def older(self, seconds: float) -> set[str]:
        """Les noms notés depuis plus longtemps que cela."""
        limit = time.time() - seconds
        return {o["name"] for o in self.all() if self._noted(o["name"]) < limit}

    def _noted(self, name: str) -> float:
        try:
            return self._path(name).stat().st_mtime
        except OSError:
            return time.time()

    def models_by_name(self) -> dict[str, str]:
        return {o["name"]: o["model_id"] for o in self.all()}

    def models(self) -> set[str]:
        """Les modèles à garder."""
        return set(self.models_by_name().values())

    def forget(self, name: str) -> None:
        self._path(name).unlink(missing_ok=True)
