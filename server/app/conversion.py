"""Adapte les réglages d'une pièce à une autre matière.

Les températures, vitesses et ventilateurs viennent du profil Elegoo de la
bobine. Ici ne sont changés que les réglages de la pièce : parois, remplissage,
bordure et supports, selon la matière et la taille de ce qui est posé. Ce que
le créateur avait réglé pour l'ancienne matière est d'abord oublié.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .bambu import FLOW_DEFAULT, FLOWS, SPEED_DEFAULTS, SPEEDS, Bed
from .errors import AppError
from .shape import Shape
from .words import decimal, tr

# Les matières d'imprimante que recouvre chaque choix de l'appli.
FAMILIES = {"PLA": ("PLA",), "PETG": ("PETG",), "ABS": ("ABS", "ASA"), "TPU": ("TPU",)}
LABELS = {"PLA": "PLA", "PETG": "PETG", "ABS": "ABS/ASA", "TPU": "TPU"}
FIRMNESS = {"soft": (2, 10), "normal": (3, 20), "firm": (4, 30)}  # parois, remplissage

LARGE = 100  # mm : au-delà, l'ABS et l'ASA se décollent facilement
BRIM = 8
MIN_BRIM = 3
DRAWN = ("outer_only", "outer_and_inner")
SUPPORT_GAP = 1.5
LEAST_WALLS, LEAST_INFILL = 2, 15  # d'une pièce rigide qui était prévue en TPU
PATTERNS = {
    "gyroid": tr("gyroïde"), "grid": tr("grille"), "rectilinear": tr("rectiligne"), "zig-zag": tr("zigzag"), "line": tr("lignes"),
    "cubic": tr("cubique"), "adaptivecubic": tr("cubique adaptatif"), "triangles": tr("triangles"), "tri-hexagon": tr("trihexagonal"),
    "honeycomb": tr("nid d'abeille"), "3dhoneycomb": tr("nid d'abeille 3D"), "lightning": tr("éclair"), "concentric": tr("concentrique"),
    "crosshatch": tr("hachures croisées"), "alignedrectilinear": tr("rectiligne aligné"),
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
    speeds_reset: bool = False  # les vitesses du créateur ne sont plus suivies

    def change(self, label: str, before: str, after: str) -> None:
        if before != after:
            self.changes.append({"label": label, "before": before, "after": after})


def family(material: str) -> str:
    """Le choix de l'appli qui couvre cette matière, ou rien."""
    return next((name for name, covered in FAMILIES.items() if material.upper() in covered), "")


def compatible(material: str) -> tuple[str, ...]:
    """Les matières de bobine qui conviennent à une pièce prévue pour celle-ci. Vide : on ne sait pas, donc toutes."""
    return FAMILIES.get(family(material)) or ((material.upper(),) if material else ())


def _number(value: Any, default: float) -> float:
    found = re.match(r"\s*(\d+(?:\.\d+)?)", str(value[0] if isinstance(value, list) and value else value))
    return float(found.group(1)) if found else default


def plan(
    material: str, firmness: str, before: dict[str, Any], shape: Shape | None, bed: Bed,
    infill: int | None = None, walls: int | None = None, source: str = "", standard: dict[str, Any] | None = None,
) -> Plan:
    """Les réglages conseillés. `infill` et `walls`, choisis à la main, passent avant le conseil.

    `source` : la matière prévue par le créateur, si elle est connue. `standard` :
    le profil Elegoo où reprendre ce qui avait été réglé pour elle.
    """
    if material not in FAMILIES or firmness not in FIRMNESS:
        raise AppError(tr("Matière inconnue"))
    infill_before = round(_number(before.get("sparse_infill_density"), 15))
    walls_before = round(_number(before.get("wall_loops"), 2))
    vase = str(before.get("spiral_mode")) == "1"
    large = shape is not None and shape.longest > LARGE

    old = family(source)
    if old == material:
        old = ""
    new_infill, new_walls = infill_before, walls_before
    if old == "TPU":  # peu de matière, pour que la pièce reste souple
        new_walls = max(new_walls, LEAST_WALLS)
        new_infill = max(new_infill, LEAST_INFILL) if new_infill else 0
    if material == "PETG":
        new_walls = max(new_walls, 3)
    elif material == "ABS":
        new_infill = min(new_infill, 25 if large else 50)
        new_walls = min(new_walls, 6)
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
    if old:
        _forget(out, old, before, standard or {})
        before = {**before, **out.settings}
    if vase:
        out.notes.append(tr("Mode vase : les parois et le remplissage ne changent pas."))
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
            out.changes.append({"label": tr("Fils entre les parties"), "before": "", "after": tr("déplacements dans la pièce")})
        _support_gap(out, before)
    elif material == "ABS":
        if large:
            _brim(out, before, shape, bed)
        elif shape is None:
            out.notes.append(tr("Taille de la pièce non lue : si elle dépasse 10 cm, elle risque de se décoller."))
        out.notes.append(tr("Garde le capot et la porte fermés, et aère la pièce : l'ABS et l'ASA dégagent des vapeurs."))
    elif material == "TPU":
        out.notes.append(tr("Une seule couleur, sans le CANVAS : l'appli t'indiquera les branchements au moment d'imprimer."))
    return out


def _forget(out: Plan, old: str, before: dict[str, Any], standard: dict[str, Any]) -> None:
    """Rend aux valeurs Elegoo ce qui n'avait de sens que pour l'ancienne matière."""
    if old == "ABS":
        if _brim_kind(before) != "auto_brim":
            out.settings["brim_type"] = "auto_brim"  # le slicer en met une si la forme le demande
            out.change(tr("Bordure anti-décollement"), _brim_text(before), tr("automatique"))
        if str(before.get("draft_shield") or "disabled") != "disabled":
            out.settings["draft_shield"] = "disabled"
            out.change(tr("Paroi de protection"), tr("oui"), tr("non"))
    elif old == "PETG":
        for key in ("support_top_z_distance", "support_bottom_z_distance"):
            gap, usual = _number(before.get(key), 0), _number(standard.get(key), 0)
            if gap > 0 and usual > 0 and gap != usual:
                out.settings[key] = f"{usual:g}"
                if key == "support_top_z_distance" and str(before.get("enable_support")) == "1":
                    out.change(tr("Écart des supports"), _mm(gap), _mm(usual))
        if str(before.get("reduce_crossing_wall")) == "1":
            out.settings["reduce_crossing_wall"] = "0"
            out.change(tr("Déplacements de la buse"), tr("dans la pièce"), tr("directs"))
    elif old == "TPU":
        usual = {key: standard.get(key) or SPEED_DEFAULTS.get(key) for key in SPEEDS}
        usual |= {key: standard.get(key) or FLOW_DEFAULT for key in FLOWS}
        usual["set_other_flow_ratios"] = "0"
        out.settings.update({key: str(value) for key, value in usual.items() if value is not None})
        out.speeds_reset = True
        out.change(tr("Vitesses"), tr("celles du TPU"), tr("profil Elegoo"))


def _pattern(out: Plan, material: str, before: dict[str, Any]) -> None:
    current = str(before.get("sparse_infill_pattern") or "")
    wanted = current
    if out.infill >= 100:
        wanted = current if current in SOLID else "rectilinear"
    elif material != "PLA" and out.infill > 0:
        wanted = "gyroid"
    if wanted != current:
        out.settings["sparse_infill_pattern"] = wanted
        out.change(tr("Motif de remplissage"), PATTERNS.get(current, current), PATTERNS.get(wanted, wanted))


def _support_gap(out: Plan, before: dict[str, Any]) -> None:
    """Le PETG colle à ses supports : un peu plus de vide permet de les retirer."""
    gaps = {key: _number(before.get(key), 0) for key in ("support_top_z_distance", "support_bottom_z_distance")}
    for key, gap in gaps.items():
        if gap > 0:  # à zéro, le créateur a prévu une matière de support qui se détache
            out.settings[key] = f"{gap * SUPPORT_GAP:g}"
    top = gaps["support_top_z_distance"]
    if top > 0 and str(before.get("enable_support")) == "1":
        out.change(tr("Écart des supports"), _mm(top), _mm(top * SUPPORT_GAP))


def _brim(out: Plan, before: dict[str, Any], shape: Shape, bed: Bed) -> None:
    kind, width = _brim_kind(before), _number(before.get("brim_width"), 0)
    drawn = kind in DRAWN
    if drawn and width >= BRIM:
        return
    possible = min(BRIM, int(shape.room(bed) - 1))
    if possible < MIN_BRIM or (drawn and possible <= width):
        out.notes.append(tr("La pièce occupe presque tout le plateau : pas de place pour une bordure, elle risque de se décoller."))
        return
    out.settings.update(brim_type=kind if drawn else "outer_only", brim_width=str(possible))
    out.change(tr("Bordure anti-décollement"), _brim_text(before), _mm(possible))


def _brim_kind(before: dict[str, Any]) -> str:
    return str(before.get("brim_type") or "auto_brim")


def _brim_text(before: dict[str, Any]) -> str:
    kind = _brim_kind(before)
    if kind in DRAWN:
        return _mm(_number(before.get("brim_width"), 0))
    return {"auto_brim": tr("automatique"), "no_brim": tr("aucune")}.get(kind, tr("partielle"))


def _mm(value: float) -> str:
    return decimal(f"{value:.2f}".rstrip("0").rstrip(".") + " mm")
