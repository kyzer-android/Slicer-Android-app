"""Les modèles mis en favori dans le navigateur de l'appli.

Le serveur les garde, avec leur image, pour qu'on les retrouve sur n'importe
quel téléphone. Il ne va jamais les chercher lui-même : l'appli lui envoie le
titre et l'image de la page que l'utilisateur est en train de regarder.
"""

from __future__ import annotations

import json
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from .errors import AppError

MAX_FAVOURITES = 1000
MAX_SIDE = 640  # pixels : la liste n'affiche que des vignettes


class Favourites:
    def __init__(self, folder: Path):
        self.folder = folder
        self._list = folder / "liste.json"
        self._lock = threading.Lock()
        try:
            self._items: list[dict[str, Any]] = json.loads(self._list.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._items = []
        except ValueError:
            # Illisible : mis de côté plutôt qu'écrasé au prochain ajout.
            self._list.replace(self._list.with_suffix(".abime"))
            self._items = []

    def _save(self, items: list[dict[str, Any]]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self._list.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._list)
        self._items = items

    def _picture(self, key: str) -> Path:
        return self.folder / f"{key}.jpg"

    def all(self) -> list[dict[str, Any]]:
        """Le dernier ajouté en premier."""
        return [{**item, "image": self._picture(item["id"]).is_file()} for item in reversed(self._items)]

    def add(self, key: str, url: str, title: str, picture: bytes | None) -> None:
        """Ajoute un modèle, ou le remet à jour s'il y est déjà."""
        image = _jpeg(picture) if picture else None
        with self._lock:
            others = [item for item in self._items if item["id"] != key]
            if len(others) >= MAX_FAVOURITES:
                raise AppError(f"Tu as déjà {MAX_FAVOURITES} favoris : enlève-en avant d'en ajouter", 409)
            self.folder.mkdir(parents=True, exist_ok=True)
            if image:
                self._picture(key).write_bytes(image)
            self._save([*others, {"id": key, "url": url, "title": title, "added": int(time.time())}])

    def remove(self, key: str) -> None:
        with self._lock:
            self._save([item for item in self._items if item["id"] != key])
            self._picture(key).unlink(missing_ok=True)

    def picture(self, key: str) -> Path:
        path = self._picture(key)
        if not path.is_file():
            raise AppError("Ce favori n'a pas d'image", 404)
        return path


def _jpeg(data: bytes) -> bytes:
    try:
        with Image.open(BytesIO(data)) as source:
            source.thumbnail((MAX_SIDE, MAX_SIDE))
            # Un fond transparent deviendrait noir.
            picture = source.convert("RGBA")
            flat = Image.new("RGB", picture.size, "white")
            flat.paste(picture, mask=picture)
            out = BytesIO()
            flat.save(out, "JPEG", quality=85)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise AppError("Image du favori illisible") from None
