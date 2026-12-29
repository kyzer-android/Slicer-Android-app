"""La forme d'une pièce, préparée pour être affichée en 3D par l'appli.

Le téléphone ne lit qu'un petit format : un en-tête JSON, les points sur 16 bits,
puis les triangles groupés par couleur. Le même sert à la pièce complète et à sa
version légère, où les points trop proches pour être vus sont fusionnés.
"""

from __future__ import annotations

import gzip
import json
import re
import struct
import zipfile
from array import array
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from . import shape
from .errors import AppError
from .thumbnail import Matrix
from .words import tr

MAGIC = b"P3D1"
LIGHT = 150_000  # triangles : environ 1 Mo une fois compressé
FULL = 1_500_000  # au-delà, un téléphone peine
GRIDS = (0.3, 0.5, 0.8, 1.2, 2.0, 3.0, 5.0)  # mm

_PIECES = re.compile(
    rb'<object\b[^>]*?\sid="(\d+)"'
    rb'|<vertex\s+x="([^"]+)"\s+y="([^"]+)"\s+z="([^"]+)"'
    rb'|<triangle\s+v1="(\d+)"\s+v2="(\d+)"\s+v3="(\d+)"([^>]*)>')
_PAINT = re.compile(rb'(?:paint_color|mmu_segmentation)="([0-9A-Fa-f]+)"')

Point = tuple[float, float, float]


class Mesh:
    """Des points (x, y, z à la suite) et, pour chaque couleur, des triangles."""

    def __init__(self) -> None:
        self.points = array("f")
        self.triangles: dict[int, array[int]] = defaultdict(lambda: array("I"))

    @property
    def count(self) -> int:
        return sum(len(t) for t in self.triangles.values()) // 3

    def corners(self) -> list[tuple[Point, Point, Point]]:
        """Les trois points de chaque triangle, toutes couleurs confondues."""
        p = self.points
        points = list(zip(p[0::3], p[1::3], p[2::3], strict=True))
        return [
            (points[a], points[b], points[c]) for t in self.triangles.values()
            for a, b, c in zip(t[0::3], t[1::3], t[2::3], strict=True)]


def from_stl(path: Path) -> Mesh:
    if path.stat().st_size > shape.MAX_GEOMETRY:
        raise AppError(tr("Pièce trop lourde pour être affichée en 3D"), 413)
    mesh, known = Mesh(), {}  # type: tuple[Mesh, dict[Point, int]]
    corners = mesh.triangles[0]
    for point in _stl_corners(path):
        # Un STL répète chaque point dans tous les triangles qui le touchent.
        index = known.setdefault(point, len(known))
        if index == len(mesh.points) // 3:
            mesh.points.extend(point)
        corners.append(index)
    return mesh


def _stl_corners(path: Path) -> Iterator[Point]:
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if 84 + 50 * count == len(data):
        for v in struct.iter_unpack("<12x9f2x", memoryview(data)[84:]):
            yield v[0:3]
            yield v[3:6]
            yield v[6:9]
    else:
        for match in re.finditer(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data):
            yield float(match[1]), float(match[2]), float(match[3])


def from_project(path: Path, plate: int) -> Mesh:
    """Les pièces de ce plateau, chacune dans sa couleur, zones peintes comprises."""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        settings = archive.read(shape.OBJECTS) if shape.OBJECTS in names else None
        config = json.loads(archive.read(shape.CONFIG)) if shape.CONFIG in names else {}
        placed = shape.placed(archive, config, settings, plate)
        if not placed:
            raise AppError(tr("Cette pièce ne peut pas être affichée en 3D"), 422)
        slots = _slots(settings)
        mesh = Mesh()
        for name in sorted({part[0] for part in placed}):
            for object_id, points, corners, paint in _objects(archive, name):
                for use in placed.get((name, object_id), []):
                    own = slots.get((use.item, object_id)) or slots.get((use.item, "")) or 1
                    _add(mesh, points, corners, paint, use.matrix, own - 1)
    return mesh


def _slots(settings: bytes | None) -> dict[tuple[str, str], int]:
    """La couleur de chaque objet (« » pour l'objet entier) et de ses parties. 0 : celle de l'objet."""
    found: dict[tuple[str, str], int] = {}
    if settings:
        for item in ElementTree.fromstring(settings).iter("object"):
            for part, owner in [("", item), *((p.get("id") or "", p) for p in item.iter("part"))]:
                value = next((m.get("value") for m in owner.findall("metadata") if m.get("key") == "extruder"), "")
                found[(item.get("id") or "", part)] = int(value) if (value or "").isdigit() else 0
    return found


def _objects(archive: zipfile.ZipFile, name: str) -> Iterator[tuple[str, array[float], array[int], dict[int, str]]]:
    current, points, corners, paint = "", array("f"), array("I"), {}  # type: tuple[str, Any, Any, dict[int, str]]
    for match in shape.stream(archive, name, _PIECES):
        if match.lastindex == 4:
            points.extend((float(match[2]), float(match[3]), float(match[4])))
        elif match.lastindex == 8:
            if match[8] and (colour := _PAINT.search(match[8])):
                paint[len(corners) // 3] = colour[1].decode()
            corners.extend((int(match[5]), int(match[6]), int(match[7])))
        else:
            if corners:
                yield current, points, corners, paint
            current, points, corners, paint = match[1].decode(), array("f"), array("I"), {}
    if corners:
        yield current, points, corners, paint


def _add(mesh: Mesh, points: array[float], corners: array[int], paint: dict[int, str], m: Matrix, slot: int) -> None:
    first = len(mesh.points) // 3
    count = len(points) // 3
    if max(corners) >= count:
        raise AppError(tr("Cette pièce ne peut pas être affichée en 3D"), 422)
    xs, ys, zs = points[0::3], points[1::3], points[2::3]
    moved = array("f", bytes(len(points) * 4))
    for axis in range(3):
        a, b, c, d = m[axis], m[3 + axis], m[6 + axis], m[9 + axis]
        moved[axis::3] = array("f", [x * a + y * b + z * c + d for x, y, z in zip(xs, ys, zs, strict=True)])
    mesh.points.extend(moved)
    if not paint:
        mesh.triangles[slot].extend([first + i for i in corners])
        return
    for t in range(len(corners) // 3):
        triangle = [first + i for i in corners[3 * t:3 * t + 3]]
        if t in paint:
            _paint(mesh, triangle, paint[t], slot)
        else:
            mesh.triangles[slot].extend(triangle)


def _paint(mesh: Mesh, triangle: list[int], code: str, slot: int) -> None:
    """Découpe un triangle comme le pinceau du slicer (TriangleSelector de PrusaSlicer).

    Le code se lit à partir de la fin. Chaque chiffre dit si le triangle est coupé
    (et par où), ou sa couleur ; 0 garde celle de la pièce.
    """
    digits = iter(reversed([int(c, 16) for c in code]))

    def middle(a: int, b: int) -> int:
        p = mesh.points
        p.extend([(p[3 * a + i] + p[3 * b + i]) / 2 for i in range(3)])
        return len(p) // 3 - 1

    def read(corners: list[int], depth: int) -> None:
        digit = next(digits, 0)
        sides, side = digit & 3, digit >> 2
        if sides == 0 or depth > 12:
            colour = next(digits, 0) + 3 if side == 3 else side
            mesh.triangles[colour - 1 if colour else slot].extend(corners)
            return
        a, b, c = corners[side % 3:] + corners[:side % 3]
        if sides == 1:
            bc = middle(b, c)
            children = [[a, b, bc], [bc, c, a]]
        elif sides == 2:
            ab, ca = middle(a, b), middle(c, a)
            children = [[a, ab, ca], [ab, b, ca], [b, c, ca]]
        else:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            children = [[a, ab, ca], [ab, b, bc], [bc, c, ca], [ab, bc, ca]]
        for child in reversed(children):
            read(child, depth + 1)

    read(triangle, 0)


def lighter(mesh: Mesh, limit: int) -> Mesh:
    """Fusionne les points voisins, de plus en plus large, jusqu'à passer sous la limite."""
    result = mesh
    for grid in GRIDS:
        if result.count <= limit:
            break
        result = _merge(mesh, grid)
    return result


def _merge(mesh: Mesh, grid: float) -> Mesh:
    merged, cells, new = Mesh(), {}, array("I")  # type: tuple[Mesh, dict[Point, int], array[int]]
    p = mesh.points
    for x, y, z in zip(p[0::3], p[1::3], p[2::3], strict=True):
        cell = (round(x / grid), round(y / grid), round(z / grid))
        index = cells.setdefault(cell, len(cells))
        if index == len(merged.points) // 3:
            merged.points.extend((x, y, z))
        new.append(index)
    seen = set()
    for slot, corners in mesh.triangles.items():
        out = merged.triangles[slot]
        for i, j, k in zip(corners[0::3], corners[1::3], corners[2::3], strict=True):
            a, b, c = new[i], new[j], new[k]
            if a == b or b == c or a == c:
                continue  # triangle trop petit pour être vu
            key = tuple(sorted((a, b, c)))
            if key not in seen:
                seen.add(key)
                out.extend((a, b, c))
    return merged


def pack(mesh: Mesh, colours: list[str], limit: int) -> bytes:
    """Le fichier compressé que lit l'appli."""
    mesh = lighter(mesh, limit)
    if not mesh.count:
        raise AppError(tr("Cette pièce ne peut pas être affichée en 3D"), 422)
    p = mesh.points
    axes = [p[axis::3] for axis in range(3)]
    low = [min(axis) for axis in axes]
    size = [max(axis) - start for axis, start in zip(axes, low, strict=True)]
    step = max(max(size), 1e-6) / 65535
    points = array("H", bytes(2 * len(p)))
    for axis in range(3):
        points[axis::3] = array("H", [min(65535, round((v - low[axis]) / step)) for v in axes[axis]])
    corners, parts = array("I"), []
    for slot in sorted(mesh.triangles):
        if triangles := mesh.triangles[slot]:
            parts.append({"slot": slot, "start": len(corners), "count": len(triangles)})
            corners.extend(triangles)
    head = json.dumps({
        "points": len(p) // 3, "corners": len(corners), "step": step, "size": size, "parts": parts, "colours": colours}).encode()
    head += b" " * (-len(head) % 4)
    body = points.tobytes()
    body += bytes(-len(body) % 4)
    return gzip.compress(MAGIC + struct.pack("<I", len(head)) + head + body + corners.tobytes(), 6)
