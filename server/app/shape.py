"""Place prise par les pièces d'un plateau, pour adapter les réglages à leur taille."""

from __future__ import annotations

import re
import struct
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple
from xml.etree import ElementTree

from . import bambu
from .thumbnail import IDENTITY, Matrix, _compose, _load_stl, _matrix

MODEL = "3D/3dmodel.model"
CONFIG = "Metadata/project_settings.config"
OBJECTS = "Metadata/model_settings.config"
CHUNK = 4 * 1024 * 1024
# Au-delà, la lecture en Python serait trop longue pour l'appli qui attend.
MAX_GEOMETRY = 400 * 1024**2

Part = tuple[str, str]  # fichier du 3MF, numéro d'objet

_STRUCTURE = re.compile(rb"<(?:object|component|item)\b[^>]*>")
_POINTS = re.compile(
    rb'<object\b[^>]*?\sid="(\d+)"|<vertex\s+x="([^"]+)"\s+y="([^"]+)"\s+z="([^"]+)"')


@dataclass(frozen=True)
class Shape:
    """Dimensions en millimètres. `boxes` : gauche, devant, droite, derrière, depuis le centre du plateau."""

    boxes: tuple[tuple[float, float, float, float], ...]

    @property
    def longest(self) -> float:
        """Le plus grand côté posé sur le plateau, toutes pièces confondues."""
        return max(max(right - left, back - front) for left, front, right, back in self.boxes)

    def room(self, bed: bambu.Bed) -> float:
        """Place libre entre les pièces et le bord du plateau."""
        return min(
            min(bed.width / 2 - max(abs(left), abs(right)), bed.depth / 2 - max(abs(front), abs(back)))
            for left, front, right, back in self.boxes)


def of_stl(path: Path, orient: bool) -> Shape | None:
    """Le slicer centre la pièce. S'il doit aussi l'orienter, on retient ses deux plus grands côtés."""
    if path.stat().st_size > MAX_GEOMETRY:
        return None
    with path.open("rb") as handle:
        head = handle.read(84)
        count = struct.unpack_from("<I", head, 80)[0] if len(head) == 84 else 0
        low, high = [float("inf")] * 3, [float("-inf")] * 3
        if 84 + 50 * count == path.stat().st_size:
            while chunk := handle.read(50 * 20_000):
                columns = list(zip(*struct.iter_unpack("<12x9f2x", chunk[:len(chunk) // 50 * 50]), strict=True))
                for axis in range(3):
                    low[axis] = min(low[axis], *(min(columns[axis + 3 * i]) for i in range(3)))
                    high[axis] = max(high[axis], *(max(columns[axis + 3 * i]) for i in range(3)))
        else:
            handle.seek(0)
            for triangle in _load_stl(handle.read()):
                for axis in range(3):
                    low[axis] = min(low[axis], *(point[axis] for point in triangle))
                    high[axis] = max(high[axis], *(point[axis] for point in triangle))
    sides = [b - a for a, b in zip(low, high, strict=True)]
    if not all(0 <= side < 10_000 for side in sides):
        return None
    width, depth = sorted(sides, reverse=True)[:2] if orient else sides[:2]
    return Shape(((-width / 2, -depth / 2, width / 2, depth / 2),))


class Use(NamedTuple):
    """Un maillage posé sur le plateau : dans quel objet, à quel rang, et où."""

    rank: int
    item: str
    matrix: Matrix


def placed(archive: zipfile.ZipFile, config: dict[str, Any], settings: bytes | None, plate: int) -> dict[Part, list[Use]]:
    """Les maillages de ce plateau, autour de son centre. Vide si le projet est trop lourd ou illisible."""
    models = [i for i in archive.infolist() if i.filename.endswith(".model")]
    if sum(i.file_size for i in models) > MAX_GEOMETRY or not any(i.filename == MODEL for i in models):
        return {}
    plates, helpers = _layout(settings)
    components, items = _structure(archive, [i.filename for i in models])
    bed = bambu.bed(config) if config.get("printable_area") else bambu.Bed(256, 256, (128, 128))
    x, y = bambu.origin(plate - 1, max(len(plates), 1), bed)
    here: Matrix = (*IDENTITY[:9], -x - bed.centre[0], -y - bed.centre[1], 0)

    where = {instance: index for index, content in enumerate(plates) for instance in content}
    seen: dict[str, int] = defaultdict(int)
    uses: dict[Part, list[Use]] = defaultdict(list)

    def place(part: Part, matrix: Matrix, rank: int, item: str, depth: int = 0) -> None:
        uses[part].append(Use(rank, item, matrix))
        for child, inner in components.get(part, []) if depth < 16 else []:
            if (part[1], child[1]) not in helpers:
                place(child, _compose(matrix, inner), rank, item, depth + 1)

    for index, (object_id, matrix, printable) in enumerate(items):
        instance = (object_id, str(seen[object_id]))
        seen[object_id] += 1
        if printable and where.get(instance, 0) == plate - 1:
            place((MODEL, object_id), _compose(here, matrix), index, object_id)
    return uses


def of_project(archive: zipfile.ZipFile, config: dict[str, Any], settings: bytes | None, plate: int) -> Shape | None:
    """Les pièces posées sur ce plateau, ou rien si elles ne peuvent pas être mesurées."""
    uses = placed(archive, config, settings, plate)
    boxes: dict[int, list[float]] = {}
    for name in {part[0] for part in uses}:
        for object_id, points in _vertices(archive, name):
            for item, _, matrix in uses.get((name, object_id), []):
                xs, ys = _spread(points, matrix, 0), _spread(points, matrix, 1)
                box = boxes.setdefault(item, [xs[0], ys[0], xs[1], ys[1]])
                box[:] = min(box[0], xs[0]), min(box[1], ys[0]), max(box[2], xs[1]), max(box[3], ys[1])
    return Shape(tuple((a, b, c, d) for a, b, c, d in boxes.values())) if boxes else None


def _layout(settings: bytes | None) -> tuple[list[list[tuple[str, str]]], set[tuple[str, str]]]:
    """Les pièces de chaque plateau, et les volumes qui ne s'impriment pas (modificateurs, bloqueurs)."""
    if not settings:
        return [], set()
    root = ElementTree.fromstring(settings)
    helpers = {
        (item.get("id") or "", part.get("id") or "") for item in root.iter("object") for part in item.iter("part")
        if part.get("subtype", "normal_part") != "normal_part"}
    plates = []
    for plate in root.iter("plate"):
        found = [{m.get("key"): m.get("value") or "" for m in i.findall("metadata")} for i in plate.iter("model_instance")]
        plates.append([(v.get("object_id") or "", v.get("instance_id") or "0") for v in found])
    return plates, helpers


def _structure(
    archive: zipfile.ZipFile, names: list[str],
) -> tuple[dict[Part, list[tuple[Part, Matrix]]], list[tuple[str, Matrix, bool]]]:
    components: dict[Part, list[tuple[Part, Matrix]]] = defaultdict(list)
    items = []
    for name in names:
        current = ""
        for tag in (m.group(0).decode("utf-8", "replace") for m in stream(archive, name, _STRUCTURE)):
            values = dict(re.findall(r'([\w:]+)="([^"]*)"', tag))
            matrix = _matrix(values.get("transform"))
            target = values.get("objectid", "")
            if tag.startswith("<object"):
                current = values.get("id", "")
            elif tag.startswith("<component"):
                path = next((v for k, v in values.items() if k.endswith(":path")), "").lstrip("/")
                components[(name, current)].append(((path or name, target), matrix))
            elif name == MODEL:
                items.append((target, matrix, values.get("printable") != "0"))
    return components, items


def stream(archive: zipfile.ZipFile, name: str, pattern: re.Pattern[bytes]) -> Iterator[re.Match[bytes]]:
    """Cherche dans un fichier sans le charger en entier. Une balise coupée est relue au morceau suivant."""
    with archive.open(name) as handle:
        tail = b""
        while chunk := handle.read(CHUNK):
            data = tail + chunk
            cut = data.rfind(b"<")
            tail = data[cut:] if cut >= 0 else b""
            yield from pattern.finditer(data, 0, max(cut, 0))
        yield from pattern.finditer(tail)


def _vertices(archive: zipfile.ZipFile, name: str) -> Iterator[tuple[str, tuple[list[float], list[float], list[float]]]]:
    """Les points de chaque objet, par paquets."""
    current, points = "", ([], [], [])  # type: tuple[str, Any]
    for match in stream(archive, name, _POINTS):
        if found := match.group(1):
            if points[0]:
                yield current, points
            current, points = found.decode(), ([], [], [])
        else:
            for axis in range(3):
                points[axis].append(float(match.group(axis + 2)))
            if len(points[0]) >= 200_000:
                yield current, points
                points = ([], [], [])
    if points[0]:
        yield current, points


def _spread(points: tuple[list[float], list[float], list[float]], m: Matrix, axis: int) -> tuple[float, float]:
    """Le minimum et le maximum sur un axe du plateau, une fois l'objet posé."""
    factors = (m[axis], m[3 + axis], m[6 + axis])
    used = [(values, factor) for values, factor in zip(points, factors, strict=True) if abs(factor) > 1e-9]
    if len(used) == 1:
        values, factor = used[0]
        ends = (min(values) * factor, max(values) * factor)
    else:
        a, b, c = factors
        moved = [x * a + y * b + z * c for x, y, z in zip(*points, strict=True)]
        ends = (min(moved), max(moved))
    return min(ends) + m[9 + axis], max(ends) + m[9 + axis]
