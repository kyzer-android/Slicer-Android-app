"""Les modèles mis en favori dans le navigateur de l'appli.

Le serveur les garde, avec leur image, pour qu'on les retrouve sur n'importe
quel téléphone. Il ne va jamais les chercher lui-même : l'appli lui envoie le
titre et l'image de la page que l'utilisateur est en train de regarder.

Un favori porte le numéro de son dossier. Si ce dossier n'existe plus, il est
simplement « non rangé » : supprimer un dossier n'efface donc jamais un favori.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import unicodedata
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from .errors import AppError
from .words import tr

MAX_FAVOURITES = 1000
MAX_FOLDERS = 100
MAX_SIDE = 640  # pixels : la liste n'affiche que des vignettes


class Favourites:
    def __init__(self, folder: Path):
        self.folder = folder
        self._list = folder / "liste.json"
        self._folder_list = folder / "dossiers.json"
        self._lock = threading.Lock()
        self._items = _read(self._list)
        self._folders = _read(self._folder_list)

    def _save(self, items: list[dict[str, Any]]) -> None:
        _write(self._list, items)
        self._items = items

    def _save_folders(self, folders: list[dict[str, Any]]) -> None:
        _write(self._folder_list, folders)
        self._folders = folders

    def _picture(self, key: str) -> Path:
        return self.folder / f"{key}.jpg"

    def all(self) -> list[dict[str, Any]]:
        """Le dernier ajouté en premier."""
        known = {folder["id"] for folder in self._folders}
        return [
            {**item, "image": self._picture(item["id"]).is_file(), "folder": item.get("folder") if item.get("folder") in known else None}
            for item in reversed(self._items)
        ]

    def add(self, key: str, url: str, title: str, picture: bytes | None) -> None:
        """Ajoute un modèle, ou le remet à jour s'il y est déjà."""
        image = _jpeg(picture) if picture else None
        with self._lock:
            others = [item for item in self._items if item["id"] != key]
            folder = next((item.get("folder") for item in self._items if item["id"] == key), None)
            if len(others) >= MAX_FAVOURITES:
                raise AppError(tr("Tu as déjà {1} favoris : enlève-en avant d'en ajouter", MAX_FAVOURITES), 409)
            self.folder.mkdir(parents=True, exist_ok=True)
            if image:
                self._picture(key).write_bytes(image)
            self._save([*others, {"id": key, "url": url, "title": title, "added": int(time.time()), "folder": folder}])

    def remove(self, key: str) -> None:
        with self._lock:
            self._save([item for item in self._items if item["id"] != key])
            self._picture(key).unlink(missing_ok=True)

    def move(self, key: str, folder: str | None) -> None:
        """Range un favori dans un dossier, ou l'en sort. Sa place dans la liste ne change pas."""
        with self._lock:
            if folder is not None and all(f["id"] != folder for f in self._folders):
                raise AppError(tr("Ce dossier n'existe plus"), 404)
            if all(item["id"] != key for item in self._items):
                raise AppError(tr("Ce favori n'existe plus"), 404)
            self._save([{**item, "folder": folder} if item["id"] == key else item for item in self._items])

    # ── Dossiers ────────────────────────────────────────────────────────────

    def folders(self) -> list[dict[str, Any]]:
        """Par ordre alphabétique, sans tenir compte des accents."""
        return sorted(self._folders, key=lambda folder: _plain(folder["name"]))

    def _free_name(self, name: str, but: str | None = None) -> str:
        name = " ".join(name.split())
        if not name:
            raise AppError(tr("Donne un nom à ce dossier"))
        if any(folder["name"].casefold() == name.casefold() for folder in self._folders if folder["id"] != but):
            raise AppError(tr("Tu as déjà un dossier « {1} »", name), 409)
        return name

    def add_folder(self, name: str) -> str:
        with self._lock:
            name = self._free_name(name)
            if len(self._folders) >= MAX_FOLDERS:
                raise AppError(tr("Tu as déjà {1} dossiers : supprimes-en avant d'en créer", MAX_FOLDERS), 409)
            key = secrets.token_hex(6)
            self._save_folders([*self._folders, {"id": key, "name": name}])
            return key

    def rename_folder(self, key: str, name: str) -> None:
        with self._lock:
            name = self._free_name(name, but=key)
            if all(folder["id"] != key for folder in self._folders):
                raise AppError(tr("Ce dossier n'existe plus"), 404)
            self._save_folders([{**folder, "name": name} if folder["id"] == key else folder for folder in self._folders])

    def remove_folder(self, key: str) -> None:
        """Ses favoris restent, non rangés."""
        with self._lock:
            self._save_folders([folder for folder in self._folders if folder["id"] != key])

    def picture(self, key: str) -> Path:
        path = self._picture(key)
        if not path.is_file():
            raise AppError(tr("Ce favori n'a pas d'image"), 404)
        return path


def _read(path: Path) -> list[dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except ValueError:
        # Illisible : mis de côté plutôt qu'écrasé au prochain ajout.
        path.replace(path.with_suffix(".abime"))
        return []


def _write(path: Path, content: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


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
        raise AppError(tr("Image du favori illisible")) from None
