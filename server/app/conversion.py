"""Adapte les réglages d'une pièce à une autre matière.

Les températures, vitesses et ventilateurs viennent du profil Elegoo de la
bobine. Ici ne sont changés que les réglages de la pièce : parois, remplissage,
bordure et supports, selon la matière et la taille de ce qui est posé.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .bambu import Bed
from .errors import AppError
from .shape import Shape

# Les matières d'imprimante que recouvre chaque choix de l'appli.
FAMILIES = {"PLA": ("PLA",), "PETG": ("PETG",), "ABS": ("ABS", "ASA"), "TPU": ("TPU",)}
LABELS = {"PLA": "PLA", "PETG": "PETG", "ABS": "ABS/ASA", "TPU": "TPU"}
FIRMNESS = {"soft": (2, 10), "normal": (3, 20), "firm": (4, 30)}  # parois, remplissage

LARGE = 100  # mm : au-delà, l'ABS et l'ASA se décollent facilement
BRIM = 8
MIN_BRIM = 3
SUPPORT_GAP = 1.5
PATTERNS = {
    "gyroid": "gyroïde", "grid": "grille", "rectilinear": "rectiligne", "zig-zag": "zigzag", "line": "lignes",
    "cubic": "cubique", "adaptivecubic": "cubique adaptatif", "triangles": "triangles", "tri-hexagon": "trihexagonal",
    "honeycomb": "nid d'abeille", "3dhoneycomb": "nid d'abeille 3D", "lightning": "éclair", "concentric": "concentrique",
    "crosshatch": "hachures croisées", "alignedrectilinear": "rectiligne aligné",
}
# Seuls motifs que le slicer accepte pour une pièce pleine.
SOLID = {"rectilinear", "zig-zag", "concentric", "alignedrectilinear", "monotonic", "monotonicline"}


@dataclass
class Plan:
    infill: int
    walls: int
    infill_before: int
    walls_before: int
    settings: dict[str, str] = field(default_factory=dict)
    changes: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def change(self, label: str, before: str, after: str) -> None:
        if before != after:
            self.changes.append({"label": label, "before": before, "after": after})


def _number(value: Any, default: float) -> float:
    found = re.match(r"\s*(\d+(?:\.\d+)?)", str(value[0] if isinstance(value, list) and value else value))
    return float(found.group(1)) if found else default


def plan(
    material: str, firmness: str, before: dict[str, Any], shape: Shape | None, bed: Bed,
    infill: int | None = None, walls: int | None = None,
) -> Plan:
    """Les réglages conseillés. `infill` et `walls`, choisis à la main, passent avant le conseil."""
    if material not in FAMILIES or firmness not in FIRMNESS:
        raise AppError("Matière inconnue")
    infill_before = round(_number(before.get("sparse_infill_density"), 15))
    walls_before = round(_number(before.get("wall_loops"), 2))
    vase = str(before.get("spiral_mode")) == "1"
    large = shape is not None and shape.longest > LARGE

    new_infill, new_walls = infill_before, walls_before
    if material == "PETG":
        new_walls = max(walls_before, 3)
    elif material == "ABS":
        new_infill = min(infill_before, 25 if large else 50)
        new_walls = min(walls_before, 6)
    elif material == "TPU":
        new_walls, new_infill = FIRMNESS[firmness]
        if infill_before == 0:
            new_infill = 0  # pièce creuse voulue par le créateur
    if vase:
        new_infill, new_walls = infill_before, walls_before  # une seule paroi, sinon ce n'est plus un vase
    else:
        new_infill = new_infill if infill is None else infill
        new_walls = new_walls if walls is None else walls
    out = Plan(new_infill, new_walls, infill_before, walls_before)
    if vase:
        out.notes.append("Mode vase : les parois et le remplissage ne changent pas.")
    else:
        # Un réglage inchangé garde l'écriture exacte du projet.
        if new_walls != walls_before:
            out.settings["wall_loops"] = str(new_walls)
        if new_infill != infill_before:
            out.settings["sparse_infill_density"] = f"{new_infill}%"
        _pattern(out, material, before)

    if material == "PETG":
        if str(before.get("reduce_crossing_wall")) != "1":
            out.settings["reduce_crossing_wall"] = "1"
            out.changes.append({"label": "Fils entre les parties", "before": "", "after": "déplacements dans la pièce"})
        _support_gap(out, before)
    elif material == "ABS":
        if large:
            _brim(out, before, shape, bed)
        elif shape is None:
            out.notes.append("Taille de la pièce non lue : si elle dépasse 10 cm, elle risque de se décoller.")
        out.notes.append("Garde le capot et la porte fermés, et aère la pièce : l'ABS et l'ASA dégagent des vapeurs.")
    elif material == "TPU":
        out.notes.append("Une seule couleur, sans le CANVAS : l'appli t'indiquera les branchements au moment d'imprimer.")
    return out


def _pattern(out: Plan, material: str, before: dict[str, Any]) -> None:
    current = str(before.get("sparse_infill_pattern") or "")
    wanted = current
    if out.infill >= 100:
        wanted = current if current in SOLID else "rectilinear"
    elif material != "PLA" and out.infill > 0:
        wanted = "gyroid"
    if wanted != current:
        out.settings["sparse_infill_pattern"] = wanted
        out.change("Motif de remplissage", PATTERNS.get(current, current), PATTERNS.get(wanted, wanted))


def _support_gap(out: Plan, before: dict[str, Any]) -> None:
    """Le PETG colle à ses supports : un peu plus de vide permet de les retirer."""
    gaps = {key: _number(before.get(key), 0) for key in ("support_top_z_distance", "support_bottom_z_distance")}
    for key, gap in gaps.items():
        if gap > 0:  # à zéro, le créateur a prévu une matière de support qui se détache
            out.settings[key] = f"{gap * SUPPORT_GAP:g}"
    top = gaps["support_top_z_distance"]
    if top > 0 and str(before.get("enable_support")) == "1":
        out.change("Écart des supports", _mm(top), _mm(top * SUPPORT_GAP))


def _brim(out: Plan, before: dict[str, Any], shape: Shape, bed: Bed) -> None:
    kind, width = str(before.get("brim_type") or "auto_brim"), _number(before.get("brim_width"), 0)
    drawn = kind in ("outer_only", "outer_and_inner")
    if drawn and width >= BRIM:
        return
    possible = min(BRIM, int(shape.room(bed) - 1))
    if possible < MIN_BRIM or (drawn and possible <= width):
        out.notes.append("La pièce occupe presque tout le plateau : pas de place pour une bordure, elle risque de se décoller.")
        return
    out.settings.update(brim_type=kind if drawn else "outer_only", brim_width=str(possible))
    now = _mm(width) if drawn else {"auto_brim": "automatique", "no_brim": "aucune"}.get(kind, "partielle")
    out.change("Bordure anti-décollement", now, _mm(possible))


def _mm(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " mm"
