"""Conversion d'un projet Bambu Studio pour la Carbon 2.

On ne corrige pas la configuration Bambu : on repart d'une configuration
Elegoo complète et on y reporte seulement les choix de l'auteur sur la pièce
(couches, parois, remplissage, supports, bordure...). La machine, son G-code,
les vitesses, les accélérations et les températures restent ceux d'Elegoo :
rien d'une Bambu ne peut donc partir vers l'imprimante.

Les différences entre les deux slicers viennent de la comparaison de leurs
PrintConfig.cpp (Bambu Studio 2.9 et ElegooSlicer 1.5.3.5).
"""

from __future__ import annotations

import math
import re
from typing import Any
from xml.etree import ElementTree

from .presets import Preset

# Ce que l'auteur a voulu pour sa pièce, repris tel quel s'il est compris.
INTENT = frozenset("""
layer_height initial_layer_print_height wall_loops top_shell_layers bottom_shell_layers
top_shell_thickness bottom_shell_thickness sparse_infill_density sparse_infill_pattern
top_surface_pattern bottom_surface_pattern internal_solid_infill_pattern infill_direction
infill_combination minimum_sparse_infill_area skeleton_infill_density skin_infill_density
enable_support support_type support_style support_threshold_angle support_on_build_plate_only
support_critical_regions_only support_remove_small_overhang support_top_z_distance
support_bottom_z_distance support_object_xy_distance support_object_first_layer_gap
support_interface_top_layers support_interface_bottom_layers support_interface_spacing
support_bottom_interface_spacing support_interface_pattern support_base_pattern
support_base_pattern_spacing support_expansion support_filament support_interface_filament
support_interface_not_for_body tree_support_branch_angle tree_support_branch_diameter
tree_support_branch_distance tree_support_wall_count tree_support_branch_diameter_angle
independent_support_layer_height raft_layers raft_contact_distance raft_first_layer_density
raft_first_layer_expansion raft_expansion brim_type brim_width brim_object_gap skirt_loops
skirt_height skirt_distance seam_position ironing_type ironing_pattern ironing_flow
ironing_spacing print_sequence spiral_mode spiral_mode_smooth enable_prime_tower
prime_tower_width flush_into_infill flush_into_objects flush_into_support
xy_hole_compensation xy_contour_compensation wall_generator wall_sequence
only_one_wall_first_layer detect_thin_wall detect_overhang_wall
detect_narrow_internal_solid_infill precise_outer_wall reduce_crossing_wall
bridge_no_support max_bridge_length thick_bridges fuzzy_skin fuzzy_skin_thickness
fuzzy_skin_point_distance interlocking_beam interlocking_beam_width interlocking_depth
interlocking_beam_layer_count interlocking_orientation slicing_mode
""".split())

# Même réglage, nom différent dans ElegooSlicer.
RENAMED = {
    ("sparse_infill_pattern", "zig-zag"): "rectilinear",
    ("sparse_infill_pattern", "2dlattice"): "lateral-lattice",
    ("top_surface_pattern", "zig-zag"): "rectilinear",
    ("top_surface_pattern", "globalmonotonicline"): "monotonicline",
    ("bottom_surface_pattern", "zig-zag"): "rectilinear",
    ("bottom_surface_pattern", "globalmonotonicline"): "monotonicline",
    ("internal_solid_infill_pattern", "zig-zag"): "rectilinear",
    ("internal_solid_infill_pattern", "globalmonotonicline"): "monotonicline",
    ("ironing_pattern", "zig-zag"): "rectilinear",
    ("ironing_pattern", "ironingarchimedeanspiral"): "concentric",
    ("support_style", "tree_organic"): "organic",
}

_SURFACES = frozenset((
    "monotonic monotonicline rectilinear alignedrectilinear concentric hilbertcurve "
    "archimedeanchords octagramspiral").split())
CHOICES = {
    "sparse_infill_pattern": frozenset((
        "rectilinear alignedrectilinear zigzag crosszag lockedzag line grid triangles tri-hexagon cubic "
        "adaptivecubic quartercubic supportcubic lightning honeycomb 3dhoneycomb lateral-honeycomb "
        "lateral-lattice crosshatch tpmsd tpmsfk gyroid concentric hilbertcurve archimedeanchords "
        "octagramspiral").split()),
    "top_surface_pattern": _SURFACES,
    "bottom_surface_pattern": _SURFACES,
    "internal_solid_infill_pattern": _SURFACES,
    "support_type": frozenset(("normal(auto)", "tree(auto)", "normal(manual)", "tree(manual)")),
    "support_style": frozenset("default grid snug organic tree_slim tree_strong tree_hybrid".split()),
    "support_interface_pattern": frozenset("auto rectilinear concentric rectilinear_interlaced grid".split()),
    "support_base_pattern": frozenset(
        "default rectilinear rectilinear-grid honeycomb lightning hollow".split()),
    "brim_type": frozenset(
        "auto_brim brim_ears painted outer_only inner_only outer_and_inner no_brim".split()),
    "seam_position": frozenset("nearest aligned aligned_back back random".split()),
    "ironing_type": frozenset(("no ironing", "top", "topmost", "solid")),
    "ironing_pattern": frozenset(("rectilinear", "concentric")),
    "print_sequence": frozenset(("by layer", "by object")),
    "wall_generator": frozenset(("classic", "arachne")),
    "wall_sequence": frozenset((
        "inner wall/outer wall", "outer wall/inner wall", "inner-outer-inner wall")),
    "fuzzy_skin": frozenset("none external hole all allwalls disabled_fuzzy".split()),
    "slicing_mode": frozenset("regular even_odd close_holes".split()),
}
# Seuls réglages numériques qui acceptent une valeur négative chez Elegoo.
SIGNED = frozenset((
    "support_expansion", "xy_hole_compensation", "xy_contour_compensation", "support_interface_bottom_layers"))
NUMBER = re.compile(r"(-?\d+(?:\.\d+)?)%?")
TOWER_MARGIN = 5.0


def is_bambu(config: dict[str, Any]) -> bool:
    return str(config.get("printer_model") or "").startswith("Bambu")


def translate(key: str, value: Any) -> str | None:
    """La valeur comprise par ElegooSlicer, ou None pour garder celle d'Elegoo."""
    # Une H2C ou H2D donne une valeur par buse : la première est la buse normale.
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, str) or not value:
        return None
    value = RENAMED.get((key, value), value)
    if key in CHOICES:
        return value if value in CHOICES[key] else None
    match = NUMBER.fullmatch(value)
    if not match:
        return None
    # Bambu écrit -1 pour « automatique », qu'ElegooSlicer refuse.
    if float(match.group(1)) < 0 and key not in SIGNED:
        return None
    if key == "tree_support_wall_count" and float(match.group(1)) > 2:
        return "2"
    return value


def author_settings(config: dict[str, Any]) -> dict[str, str]:
    kept = {key: translate(key, config[key]) for key in INTENT if key in config}
    out = {key: value for key, value in kept.items() if value is not None}
    if one_wall := config.get("top_one_wall_type"):
        out["only_one_wall_top"] = "0" if one_wall == "not apply" else "1"
    return out


def convert_config(
    source: dict[str, Any], machine: Preset, process: Preset, filaments: list[Preset], colours: list[str],
    defaults: dict[str, list[str]],
) -> dict[str, Any]:
    """Une configuration de projet Elegoo complète, avec les choix de l'auteur."""
    config: dict[str, Any] = {**process, **machine}
    config.update(author_settings(source))
    count = len(filaments)
    for key in {k for preset in filaments for k, v in preset.items() if isinstance(v, list) and len(v) == 1}:
        fallback = defaults.get(key) or next(p[key] for p in filaments if isinstance(p.get(key), list))
        config[key] = [(p.get(key) or fallback)[0] for p in filaments]
    config.update(
        filament_settings_id=[p["name"] for p in filaments],
        filament_ids=[str(p.get("filament_id") or "") for p in filaments],
        filament_colour=colours,
        filament_multi_colour=list(colours),
        filament_colour_type=["1"] * count,
        filament_self_index=[str(i + 1) for i in range(count)],
        printer_settings_id=machine["name"],
        print_settings_id=process["name"],
        different_settings_to_system=[""] * (count + 2),
        inherits_group=[""] * (count + 2),
        name="project_settings",
        version="1.5.3.5",
    )
    config["from"] = "project"
    for key in ("type", "inherits", "instantiation", "setting_id", "filament_id", "compatible_printers",
                "compatible_printers_condition", "compatible_prints", "compatible_prints_condition"):
        config.pop(key, None)
    return config


# ── Plateau ─────────────────────────────────────────────────────────────────


def bed_size(config: dict[str, Any]) -> tuple[float, float]:
    points = [tuple(map(float, p.split("x"))) for p in config.get("printable_area") or ["0x0", "256x256"]]
    return max(p[0] for p in points), max(p[1] for p in points)


def _origin(index: int, count: int, bed: tuple[float, float]) -> tuple[float, float]:
    """Coin du plateau n° index dans le projet : les plateaux y sont côte à côte."""
    columns = math.ceil(math.sqrt(count))
    if count and round(math.sqrt(count)) >= math.sqrt(count):
        columns = round(math.sqrt(count))
    row, column = divmod(index, columns)
    return column * bed[0] * 1.2, -row * bed[1] * 1.2


def shifts(count: int, old: tuple[float, float], new: tuple[float, float]) -> list[tuple[float, float]]:
    """Déplacement à appliquer par plateau pour garder les pièces centrées."""
    out = []
    for index in range(count):
        (ox, oy), (nx, ny) = _origin(index, count, old), _origin(index, count, new)
        out.append((nx - ox + (new[0] - old[0]) / 2, ny - oy + (new[1] - old[1]) / 2))
    return out


def place_towers(
    source: dict[str, Any], config: dict[str, Any], old: tuple[float, float], new: tuple[float, float], plates: int,
) -> None:
    """Garde la tour de purge à la même place par rapport au centre, dans le plateau."""
    width = float(config.get("prime_tower_width") or 35)
    if old == new:
        config.update({k: source[k] for k in ("wipe_tower_x", "wipe_tower_y") if source.get(k)})
        return
    for axis, key in enumerate(("wipe_tower_x", "wipe_tower_y")):
        values = source.get(key)
        values = values if isinstance(values, list) else [values] if values else []
        moved = []
        for value in values:
            position = float(value) + (new[axis] - old[axis]) / 2
            limit = new[axis] - width - TOWER_MARGIN * 2
            moved.append(f"{min(max(position, TOWER_MARGIN), limit):g}")
        if moved:
            config[key] = (moved + [moved[-1]] * plates)[:max(plates, len(moved))]


# ── Pièces ──────────────────────────────────────────────────────────────────


def clean_model_settings(raw: bytes, known: set[str]) -> tuple[bytes, list[list[tuple[str, str]]]]:
    """Filtre les réglages propres à chaque pièce, comme ceux du projet.

    Renvoie aussi, pour chaque plateau, les pièces (objet, instance) posées dessus.
    """
    root = ElementTree.fromstring(raw)
    for element in (*root.iter("object"), *root.iter("part")):
        for item in list(element.findall("metadata")):
            key = item.get("key") or ""
            if key not in known:
                continue  # nom, matrice, filament... : ce n'est pas un réglage
            value = translate(key, item.get("value")) if key in INTENT else None
            if value is None:
                element.remove(item)
            else:
                item.set("value", value)
    plates = []
    for plate in root.iter("plate"):
        for item in list(plate.findall("metadata")):
            key = item.get("key") or ""
            # L'association aux buses d'une H2C n'a pas de sens ici.
            if key.startswith("filament_") or key in ("gcode_file", "limit_filament_maps"):
                plate.remove(item)
        instances = []
        for instance in plate.iter("model_instance"):
            values = {m.get("key"): m.get("value") or "" for m in instance.findall("metadata")}
            instances.append((values.get("object_id") or "", values.get("instance_id") or "0"))
        plates.append(instances)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True), plates


def move_items(build: str, plates: list[list[tuple[str, str]]], offsets: list[tuple[float, float]]) -> str:
    """Déplace les pièces de la section <build> avec leur plateau."""
    where = {instance: index for index, plate in enumerate(plates) for instance in plate}
    seen: dict[str, int] = {}

    def move(match: re.Match[str]) -> str:
        tag = match.group(0)
        found = re.search(r'\bobjectid="(\d+)"', tag)
        if not found:
            return tag
        object_id = found.group(1)
        instance = seen.get(object_id, 0)
        seen[object_id] = instance + 1
        dx, dy = offsets[where.get((object_id, str(instance)), 0)]
        transform = re.search(r'\btransform="([^"]*)"', tag)
        if not transform:
            return re.sub(r"\s*/?>$", f' transform="1 0 0 0 1 0 0 0 1 {dx:g} {dy:g} 0"/>', tag)
        values = transform.group(1).split()
        values[9] = f"{float(values[9]) + dx:.6f}"
        values[10] = f"{float(values[10]) + dy:.6f}"
        return tag.replace(transform.group(0), f'transform="{" ".join(values)}"')

    return re.sub(r"<item\b[^>]*>", move, build)
