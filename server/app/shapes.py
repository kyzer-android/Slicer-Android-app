"""Les versions légères des pièces envoyées à l'imprimante, pour les revoir en 3D."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

KEPT = 100


class Shapes:
    def __init__(self, data_dir: Path):
        self.folder = data_dir / "shapes"
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        return self.folder / (hashlib.sha256(name.encode()).hexdigest()[:32] + ".gz")

    def keep(self, name: str, source: Path) -> None:
        """Garde la pièce sous le nom de son fichier. Celle d'un ancien fichier du même nom est remplacée."""
        if not source.is_file():
            self.forget(name)
            return
        tmp = self._path(name).with_suffix(".tmp")
        tmp.write_bytes(source.read_bytes())
        tmp.replace(self._path(name))
        for old in sorted(self.folder.glob("*.gz"), key=lambda p: p.stat().st_mtime, reverse=True)[KEPT:]:
            old.unlink(missing_ok=True)

    def get(self, name: str) -> bytes | None:
        path = self._path(name)
        if not path.is_file():
            return None
        os.utime(path)  # les pièces regardées restent les dernières effacées
        return path.read_bytes()

    def weight(self, name: str) -> int:
        try:
            return self._path(name).stat().st_size
        except OSError:
            return 0

    def forget(self, name: str) -> None:
        self._path(name).unlink(missing_ok=True)
