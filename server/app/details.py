"""Ce que le créateur a écrit dans son 3MF : titre, auteur, description, licence et photos."""

from __future__ import annotations

import html
import io
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from PIL import Image, ImageOps

from .errors import AppError
from .mesh import Mesh
from .shape import MODEL, OBJECTS, _layout
from .words import tr

HEAD = 1024 * 1024  # les informations sont au début du modèle
MAX_TEXT = 6000
MAX_PHOTOS = 12
MAX_PHOTO_BYTES = 25 * 1024**2
PHOTO_SIZE = 900  # pixels : assez pour un téléphone

_METADATA = re.compile(r'<metadata name="([^"]+)"(?:\s[^<>/]*)?>([^<]*)</metadata>')
_PHOTO = re.compile(r"Auxiliaries/(?:Model|Profile) Pictures/([^/]+\.(?:webp|jpe?g|png))", re.I)
_KEYS = {
    "title": ("Title",), "designer": ("Designer", "ProfileUserName"), "license": ("License", "LicenseTerms"),
    "profile": ("ProfileTitle",), "application": ("Application",), "date": ("CreationDate", "ModificationDate"),
    "description": ("Description",),
}


def plain(text: str) -> str:
    """Un texte lisible. Les sites y mettent du HTML, échappé une à trois fois."""
    for _ in range(3):
        text, before = html.unescape(text), text
        if text == before:
            break
    text = re.sub(r"<(?:br|/p|/li|/h\d|/div)\b[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<li\b[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^<>]*>", "", text).replace("\xa0", " ")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return "" if text == "[]" else text


def photos(archive: zipfile.ZipFile) -> list[str]:
    """Celles du modèle d'abord. La même est souvent aussi dans le profil."""
    found: dict[str, str] = {}
    for name in sorted(archive.namelist(), key=lambda n: "Profile Pictures" in n):
        if match := _PHOTO.fullmatch(name):
            found.setdefault(match.group(1), name)
    return list(found.values())[:MAX_PHOTOS]


def read(path: Path, plate: int) -> dict[str, Any]:
    """Une information absente est vide."""
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        head = b""
        if MODEL in names:
            with archive.open(MODEL) as handle:
                head = handle.read(HEAD)
        written = dict(_METADATA.findall(head.decode("utf-8", "replace")))
        found: dict[str, Any] = {
            key: next((text for k in keys if (text := plain(written.get(k, "")))), "")[:MAX_TEXT] for key, keys in _KEYS.items()}
        found["application"] = found["application"].replace("-", " ", 1)
        found["pictures"] = len(photos(archive))
        found["objects"] = _objects(archive.read(OBJECTS), plate) if OBJECTS in names else []
    return found


def _objects(settings: bytes, plate: int) -> list[str]:
    """Le nom des pièces de ce plateau, une fois par exemplaire."""
    try:
        plates, _ = _layout(settings)
        names = {
            item.get("id") or "": next((m.get("value") or "" for m in item.findall("metadata") if m.get("key") == "name"), "")
            for item in ElementTree.fromstring(settings).iter("object")}
    except ElementTree.ParseError:
        return []
    shown = [object_id for object_id, _ in plates[plate - 1]] if plate <= len(plates) and plates[plate - 1] else list(names)
    return [re.sub(r"\.(stl|step|stp|obj|3mf)$", "", names.get(object_id, ""), flags=re.I) for object_id in shown]


def extent(mesh: Mesh) -> list[float]:
    """La place prise par tout le plateau, en mm : largeur, profondeur, hauteur."""
    axes = [mesh.points[axis::3] for axis in range(3)]
    return [round(max(values) - min(values), 1) for values in axes] if axes[0] else []


def photo(path: Path, index: int) -> bytes:
    """Une photo du créateur, réduite, en JPEG."""
    missing = AppError(tr("Image introuvable"), 404)
    with zipfile.ZipFile(path) as archive:
        names = photos(archive)
        if not 0 <= index < len(names) or archive.getinfo(names[index]).file_size > MAX_PHOTO_BYTES:
            raise missing
        raw = archive.read(names[index])
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > 50_000_000:
                raise missing
            source.draft("RGB", (PHOTO_SIZE, PHOTO_SIZE))
            image = ImageOps.exif_transpose(source)
            image.thumbnail((PHOTO_SIZE, PHOTO_SIZE))
            image = image.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise missing from None
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    out = io.BytesIO()
    flat.save(out, "JPEG", quality=85)
    return out.getvalue()
