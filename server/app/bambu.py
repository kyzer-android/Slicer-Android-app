"""Conversion pour la Carbon 2 d'un projet prévu pour une autre imprimante.

Sont repris les projets Bambu Studio, et ceux d'ElegooSlicer ou d'OrcaSlicer faits
pour une autre machine. On ne corrige pas leur configuration : on repart d'une configuration
Elegoo complète et on y reporte tous les choix de l'auteur sur la pièce :
couches, parois, remplissage, supports, coutures, largeurs de ligne...
- Vitesses, accélérations et débits : ceux de l'auteur, sans jamais dépasser le profil
  Elegoo de l'imprimante. Rien n'est donc jamais augmenté.
- Ventilation : celle de l'auteur, si la bobine est de la même matière.
- Machine, G-code, températures, débit du filament et rétraction : toujours ceux d'Elegoo.
  Les à-coups (jerk) aussi : son profil les laisse gérer par l'imprimante.

Les différences entre Bambu Studio et ElegooSlicer viennent de la comparaison de leurs
PrintConfig.cpp (Bambu Studio 2.9 et ElegooSlicer 1.5.3.5).
"""

from __future__ import annotations

import math
import re
from typing import Any, NamedTuple
from xml.etree import ElementTree

from .errors import AppError
from .presets import Preset
from .words import tr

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
line_width initial_layer_line_width outer_wall_line_width inner_wall_line_width
top_surface_line_width sparse_infill_line_width internal_solid_infill_line_width
support_line_width skin_infill_line_width skeleton_infill_line_width
ensure_vertical_shell_thickness top_surface_density bottom_surface_density bridge_angle
infill_wall_overlap reduce_infill_retraction infill_lock_depth infill_shift_step skin_infill_depth
fill_multiline symmetric_infill_y_axis is_infill_first filter_out_gap_fill interface_shells
seam_gap seam_slope_type seam_slope_conditional seam_slope_entire_loop seam_slope_inner_walls
seam_slope_min_length seam_slope_start_height seam_slope_steps scarf_angle_threshold
small_perimeter_threshold max_travel_detour_distance min_bead_width min_feature_size
wall_distribution_count wall_transition_angle wall_transition_filter_deviation
wall_transition_length slice_closing_radius precise_z_height elefant_foot_compensation
enforce_support_layers support_angle support_interface_loop_pattern support_ironing_flow
support_ironing_pattern support_ironing_spacing ironing_inset draft_shield prime_tower_brim_width
fuzzy_skin_mode fuzzy_skin_noise_type fuzzy_skin_first_layer fuzzy_skin_octaves
fuzzy_skin_persistence fuzzy_skin_scale mmu_segmented_region_max_width
mmu_segmented_region_interlocking_depth interlocking_boundary_avoidance
""".split())

# En plus, pour un projet ElegooSlicer ou OrcaSlicer : réglages de la pièce que Bambu
# Studio n'a pas, ou nomme autrement. Tous sont connus d'ElegooSlicer 1.5.3.5.
FAMILY_INTENT = frozenset("""
only_one_wall_top alternate_extra_wall extra_perimeters_on_overhangs staggered_inner_seams
gap_fill_target infill_anchor infill_anchor_max infill_combination_max_layer_height
infill_overhang_angle solid_infill_direction lateral_lattice_angle_1 lateral_lattice_angle_2
top_bottom_infill_wall_overlap min_width_top_surface min_length_factor initial_layer_min_bead_width
bridge_density thick_internal_bridges dont_filter_internal_bridges internal_bridge_support_thickness
enable_extra_bridge_layer counterbore_hole_bridging make_overhang_printable
make_overhang_printable_angle make_overhang_printable_hole_size hole_to_polyhole
hole_to_polyhole_threshold hole_to_polyhole_twisted overhang_reverse overhang_reverse_internal_only
overhang_reverse_threshold elefant_foot_compensation_layers support_threshold_overlap support_ironing
tree_support_angle_slow tree_support_branch_angle_organic tree_support_branch_diameter_organic
tree_support_branch_distance_organic tree_support_tip_diameter tree_support_top_rate
tree_support_auto_brim tree_support_brim_width brim_ears_max_angle brim_ears_detection_length
skirt_type skirt_start_angle single_loop_draft_shield
""".split())

# Repris de l'auteur, plafonnés par le profil Elegoo.
SPEEDS = frozenset("""
outer_wall_speed inner_wall_speed sparse_infill_speed internal_solid_infill_speed top_surface_speed
gap_infill_speed bridge_speed small_perimeter_speed initial_layer_speed initial_layer_infill_speed
support_speed support_interface_speed ironing_speed wipe_speed
overhang_1_4_speed overhang_2_4_speed overhang_3_4_speed overhang_4_4_speed
internal_bridge_speed skirt_speed scarf_joint_speed wipe_tower_max_purge_speed
travel_speed initial_layer_travel_speed
default_acceleration outer_wall_acceleration inner_wall_acceleration top_surface_acceleration
initial_layer_acceleration sparse_infill_acceleration internal_solid_infill_acceleration
bridge_acceleration travel_acceleration initial_layer_travel_acceleration
""".split())
# Valeur du slicer quand le profil Elegoo ne dit rien.
SPEED_DEFAULTS = {
    "small_perimeter_speed": "50%", "internal_bridge_speed": "150%", "skirt_speed": "50", "scarf_joint_speed": "100%",
    "wipe_tower_max_purge_speed": "90", "initial_layer_travel_speed": "100%", "sparse_infill_acceleration": "100%",
    "internal_solid_infill_acceleration": "100%", "bridge_acceleration": "50%", "initial_layer_travel_acceleration": "100%",
}
# Ce que désigne un %. Sans précision : la paroi extérieure, ou l'accélération générale.
SPEED_BASES = {
    "internal_bridge_speed": "bridge_speed", "initial_layer_travel_speed": "travel_speed",
    "bridge_acceleration": "outer_wall_acceleration", "initial_layer_travel_acceleration": "travel_acceleration",
}
# Une pièce ne peut pas avoir les siennes : le slicer ne les lit que pour tout le plateau.
WHOLE_PLATE = frozenset("""
travel_speed initial_layer_travel_speed travel_acceleration initial_layer_travel_acceleration skirt_speed
wipe_tower_max_purge_speed
""".split())

# Débits, avec la même règle : le profil Elegoo en met par exemple 9 % de plus sur le dessus.
FLOWS = frozenset("""
print_flow_ratio top_solid_infill_flow_ratio bottom_solid_infill_flow_ratio bridge_flow internal_bridge_flow
""".split())
# Ceux-là ne comptent que si l'auteur a activé « set_other_flow_ratios ».
OTHER_FLOWS = frozenset("""
first_layer_flow_ratio outer_wall_flow_ratio inner_wall_flow_ratio overhang_flow_ratio sparse_infill_flow_ratio
internal_solid_infill_flow_ratio gap_fill_flow_ratio support_flow_ratio support_interface_flow_ratio
""".split())
FLOW_DEFAULT = "1"  # celui du slicer

# Repris de l'auteur, bobine par bobine. La valeur est celle du slicer par défaut.
COOLING = {
    "fan_min_speed": "50", "fan_max_speed": "100", "fan_cooling_layer_time": "80",
    "overhang_fan_speed": "100", "overhang_fan_threshold": "50%", "enable_overhang_bridge_fan": "1",
    "full_fan_speed_layer": "0", "close_fan_the_first_x_layers": "1", "first_x_layer_fan_speed": "0",
    "additional_cooling_fan_speed": "0", "additional_fan_full_speed_layer": "0",
    "close_additional_fan_first_x_layers": "1", "reduce_fan_stop_start_freq": "1",
    "slow_down_for_layer_cooling": "1", "slow_down_layer_time": "4", "slow_down_min_speed": "20",
}
# Pour refroidir une petite couche : le réglage le plus prudent des deux.
CAREFUL = {"slow_down_for_layer_cooling": max, "slow_down_layer_time": max, "slow_down_min_speed": min}

# Bobine réservée à une partie de la pièce. Chez Bambu « 1 » et « 0 » veulent
# dire « celle de la pièce » ; chez Elegoo c'est « 0 ».
FEATURE_FILAMENTS = {
    "wall_filament": ("outer_wall_filament_id", "inner_wall_filament_id"),
    "sparse_infill_filament": ("sparse_infill_filament_id",),
    "solid_infill_filament": (
        "internal_solid_filament_id", "top_surface_filament_id", "bottom_surface_filament_id"),
}

# Les mêmes, sous leur nom ElegooSlicer : un projet Elegoo les contient déjà.
PART_FILAMENTS = frozenset(name for names in FEATURE_FILAMENTS.values() for name in names)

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
    ("support_ironing_pattern", "zig-zag"): "rectilinear",
    ("ensure_vertical_shell_thickness", "enabled"): "ensure_all",
    ("ensure_vertical_shell_thickness", "partial"): "ensure_moderate",
    ("ensure_vertical_shell_thickness", "disabled"): "none",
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
    "ensure_vertical_shell_thickness": frozenset("none ensure_critical_only ensure_moderate ensure_all".split()),
    "seam_slope_type": frozenset("none external all".split()),
    "support_ironing_pattern": frozenset(("rectilinear", "concentric")),
    "draft_shield": frozenset(("disabled", "enabled")),
    "fuzzy_skin_mode": frozenset("displacement extrusion combined".split()),
    "fuzzy_skin_noise_type": frozenset("classic perlin billow ridgedmulti voronoi".split()),
    "slicing_mode": frozenset("regular even_odd close_holes".split()),
    "gap_fill_target": frozenset("everywhere topbottom nowhere".split()),
    "counterbore_hole_bridging": frozenset("none partiallybridge sacrificiallayer".split()),
    "skirt_type": frozenset(("combined", "perobject")),
    "dont_filter_internal_bridges": frozenset("disabled limited nofilter".split()),
    "enable_extra_bridge_layer": frozenset(
        "disabled external_bridge_only internal_bridge_only apply_to_all".split()),
}
# Seuls réglages numériques qui acceptent une valeur négative chez Elegoo.
SIGNED = frozenset((
    "support_expansion", "xy_hole_compensation", "xy_contour_compensation", "support_interface_bottom_layers",
    "lateral_lattice_angle_1", "lateral_lattice_angle_2", "skirt_start_angle"))
NUMBER = re.compile(r"(-?\d+(?:\.\d+)?)%?")
TOWER_MARGIN = 5.0


def is_bambu(config: dict[str, Any]) -> bool:
    return str(config.get("printer_model") or "").startswith("Bambu")


def needs_conversion(config: dict[str, Any], model: str) -> bool:
    """Vrai si le projet n'a pas été préparé pour cette imprimante."""
    return is_bambu(config) or config.get("printer_model") != model


def intent(config: dict[str, Any]) -> frozenset[str]:
    return INTENT if is_bambu(config) else INTENT | FAMILY_INTENT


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
    kept = {key: translate(key, config[key]) for key in intent(config) if key in config}
    out = {key: value for key, value in kept.items() if value is not None}
    if one_wall := config.get("top_one_wall_type"):
        out["only_one_wall_top"] = "0" if one_wall == "not apply" else "1"
    for key, targets in FEATURE_FILAMENTS.items():
        if (filament := feature_filament(config.get(key))):
            out.update(dict.fromkeys(targets, filament))
    if not is_bambu(config):
        out.update({key: str(config[key]) for key in PART_FILAMENTS if part_filament(config.get(key))})
    return out


def feature_filament(value: Any) -> str | None:
    return str(int(value)) if str(value or "").isdigit() and int(value) > 1 else None


def part_filament(value: Any) -> int:
    """Sous le nom d'ElegooSlicer, 0 veut dire « la bobine de la pièce » et 1 la première bobine."""
    return int(value) if str(value or "").isdigit() else 0


# ── Vitesses et ventilation ─────────────────────────────────────────────────


def _raw(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if isinstance(value, list):
        value = value[0] if value else ""
    # Dans les réglages d'une pièce, les valeurs par buse sont séparées par des virgules.
    return str(value if value is not None else SPEED_DEFAULTS.get(key, "")).split(",")[0].strip()


def speed(config: dict[str, Any], key: str) -> float | None:
    """La vitesse réelle, en mm/s ou mm/s², une fois résolus les % et les 0."""
    match = NUMBER.fullmatch(_raw(config, key))
    if not match or float(match.group(1)) < 0:
        return None
    number, percent = float(match.group(1)), match.group(0).endswith("%")
    if key == "wipe_speed":
        return number if percent else None
    base = SPEED_BASES.get(key) or ("default_acceleration" if key.endswith("_acceleration") else "outer_wall_speed")
    if number == 0:
        # 0 : pas de valeur propre. Ailleurs, il coupe la fonction ou la rend automatique.
        inherits = key.startswith("overhang_") or key.endswith("_wall_acceleration") or key == "travel_acceleration"
        return speed(config, base) if inherits else None
    if percent:
        reference = speed(config, base) if key != base else None
        return reference * number / 100 if reference else None
    return number


def capped_speed(key: str, source: dict[str, Any], process: dict[str, Any]) -> str | None:
    """La vitesse de l'auteur si elle est plus lente que celle d'Elegoo, sinon celle d'Elegoo."""
    author, standard = speed(source, key), speed(process, key)
    if standard is None or author is None:
        return None
    if author >= standard:
        return _raw(process, key)
    return f"{author:g}%" if key == "wipe_speed" else f"{author:g}"


def author_speeds(source: dict[str, Any], process: dict[str, Any]) -> dict[str, str]:
    values = {key: capped_speed(key, source, process) for key in SPEEDS if key in source}
    return {key: value for key, value in values.items() if value is not None}


def capped_flow(key: str, source: dict[str, Any], process: dict[str, Any]) -> str | None:
    """Le débit de l'auteur s'il est plus bas que celui d'Elegoo, sinon celui d'Elegoo."""
    if key in OTHER_FLOWS and _raw(source, "set_other_flow_ratios") != "1":
        return None
    author = NUMBER.fullmatch(_raw(source, key))
    if not author or float(author.group(1)) <= 0:
        return None
    standard = str(process.get(key) or FLOW_DEFAULT)
    return author.group(1) if float(author.group(1)) < float(standard) else standard


def author_flows(source: dict[str, Any], process: dict[str, Any]) -> dict[str, str]:
    values = {key: capped_flow(key, source, process) for key in FLOWS | OTHER_FLOWS if key in source}
    out = {key: value for key, value in values.items() if value is not None}
    if _raw(source, "set_other_flow_ratios") == "1":
        out["set_other_flow_ratios"] = "1"
    return out


def _filament_value(source: dict[str, Any], key: str, slot: int) -> str | None:
    """Une H2C donne deux valeurs par filament pour certains réglages, une pour d'autres."""
    values = source.get(key)
    if not isinstance(values, list):
        return None
    count = len(source.get("filament_colour") or [])
    owners = source.get("filament_self_index") or []
    if len(values) != count and len(values) == len(owners) and str(slot + 1) in owners:
        slot = owners.index(str(slot + 1))
    value = values[slot] if slot < len(values) else None
    match = NUMBER.fullmatch(value) if isinstance(value, str) else None
    return value if match and float(match.group(1)) >= 0 else None


def same_material(source: dict[str, Any], slot: int, preset: Preset) -> bool:
    materials = source.get("filament_type") or []
    chosen = preset.get("filament_type")
    chosen = chosen[0] if isinstance(chosen, list) and chosen else chosen
    return slot < len(materials) and bool(chosen) and materials[slot].upper() == str(chosen).upper()


def author_cooling(source: dict[str, Any], config: dict[str, Any], filaments: list[Preset]) -> None:
    """La ventilation de l'auteur, pour les bobines de la même matière que les siennes."""
    count = len(filaments)
    for key, default in COOLING.items():
        current = config.get(key)
        values = list(current) if isinstance(current, list) and len(current) == count else [default] * count
        for slot, preset in enumerate(filaments):
            value = _filament_value(source, key, slot)
            if value is not None and same_material(source, slot, preset):
                values[slot] = CAREFUL[key](value, values[slot], key=float) if key in CAREFUL else value
        config[key] = values


def describe(source: dict[str, Any], process: dict[str, Any]) -> dict[str, Any]:
    """Ce que l'appli montre avant de trancher."""
    shown = (
        (tr("Paroi extérieure"), "outer_wall_speed", "mm/s"), (tr("Paroi intérieure"), "inner_wall_speed", "mm/s"),
        (tr("Remplissage"), "sparse_infill_speed", "mm/s"), (tr("Surface du dessus"), "top_surface_speed", "mm/s"),
        (tr("Première couche"), "initial_layer_speed", "mm/s"), (tr("Accélération"), "default_acceleration", "mm/s²"),
        (tr("Déplacements à vide"), "travel_speed", "mm/s"),
    )
    speeds = []
    for label, key, unit in shown:
        author, standard = speed(source, key), speed(process, key)
        if author is not None and standard is not None:
            speeds.append({"label": label, "unit": unit, "used": min(author, standard),
                           "author": author, "standard": standard})
    if "top_solid_infill_flow_ratio" in process and (used := capped_flow("top_solid_infill_flow_ratio", source, process)):
        author, standard = (100 * float(_raw(c, "top_solid_infill_flow_ratio")) for c in (source, process))
        speeds.append({"label": tr("Débit du dessus"), "unit": "%", "used": 100 * float(used),
                       "author": author, "standard": standard})
    cooling = []
    for slot in range(len(source.get("filament_colour") or [])):
        values = {name: _filament_value(source, key, slot) for name, key in (
            ("min", "fan_min_speed"), ("max", "fan_max_speed"), ("auxiliary", "additional_cooling_fan_speed"), ("nozzle", "nozzle_temperature"))}
        cooling.append({"slot": slot, **{k: float(v) if v else None for k, v in values.items()}})
    return {"speeds": speeds, "cooling": cooling}


def convert_config(
    source: dict[str, Any], machine: Preset, process: Preset, filaments: list[Preset], colours: list[str],
    defaults: dict[str, list[str]],
) -> dict[str, Any]:
    """Une configuration de projet Elegoo complète, avec les choix de l'auteur."""
    config: dict[str, Any] = {**process, **machine}
    config.update(author_settings(source))
    config.update(author_speeds(source, process))
    config.update(author_flows(source, process))
    count = len(filaments)
    for key in {k for preset in filaments for k, v in preset.items() if isinstance(v, list) and len(v) == 1}:
        fallback = defaults.get(key) or next(p[key] for p in filaments if isinstance(p.get(key), list))
        config[key] = [(p.get(key) or fallback)[0] for p in filaments]
    author_cooling(source, config, filaments)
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


class Bed(NamedTuple):
    width: float
    depth: float
    # Le zéro d'une imprimante delta est au milieu du plateau, pas dans un coin.
    centre: tuple[float, float]


def bed(config: dict[str, Any]) -> Bed:
    area = config.get("printable_area") or ["0x0", "256x256"]
    corners = area.split(",") if isinstance(area, str) else area
    try:
        xs, ys = zip(*(map(float, corner.split("x")) for corner in corners), strict=True)
    except ValueError:
        raise AppError(tr("Le plateau de ce projet est illisible"), 422) from None
    left, right, front, back = min(xs), max(xs), min(ys), max(ys)
    return Bed(right - left, back - front, ((left + right) / 2, (front + back) / 2))


def origin(index: int, count: int, area: Bed) -> tuple[float, float]:
    """Coin du plateau n° index dans le projet : les plateaux y sont côte à côte."""
    columns = math.ceil(math.sqrt(count))
    if count and round(math.sqrt(count)) >= math.sqrt(count):
        columns = round(math.sqrt(count))
    row, column = divmod(index, columns)
    return column * area.width * 1.2, -row * area.depth * 1.2


def shifts(count: int, old: Bed, new: Bed) -> list[tuple[float, float]]:
    """Déplacement à appliquer par plateau pour garder les pièces centrées."""
    out = []
    for index in range(count):
        (ox, oy), (nx, ny) = origin(index, count, old), origin(index, count, new)
        out.append((nx - ox + new.centre[0] - old.centre[0], ny - oy + new.centre[1] - old.centre[1]))
    return out


def place_towers(
    source: dict[str, Any], config: dict[str, Any], old: Bed, new: Bed, plates: int,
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
            position = float(value) + new.centre[axis] - old.centre[axis]
            limit = new[axis] - width - TOWER_MARGIN * 2
            moved.append(f"{min(max(position, TOWER_MARGIN), limit):g}")
        if moved:
            config[key] = (moved + [moved[-1]] * plates)[:max(plates, len(moved))]


# ── Pièces ──────────────────────────────────────────────────────────────────


def clean_option(key: str, scope: dict[str, Any], process: dict[str, Any]) -> dict[str, str]:
    """Un réglage propre à une pièce ou à une hauteur, traduit. Vide s'il ne se reprend pas."""
    if key in FEATURE_FILAMENTS:
        filament = feature_filament(scope.get(key))
        return dict.fromkeys(FEATURE_FILAMENTS[key], filament) if filament else {}
    if key in PART_FILAMENTS:
        return {} if is_bambu(scope) else {key: str(part_filament(scope.get(key)))}
    if key in WHOLE_PLATE:
        return {}
    value = None
    if key in SPEEDS:
        value = capped_speed(key, scope, process)
    elif key in FLOWS | OTHER_FLOWS:
        value = capped_flow(key, scope, process)
    elif key in intent(scope):
        value = translate(key, scope.get(key))
    return {} if value is None else {key: value}


def clean_model_settings(
    raw: bytes, known: set[str], source: dict[str, Any], process: dict[str, Any],
) -> tuple[bytes, list[list[tuple[str, str]]]]:
    """Traduit les réglages propres à chaque pièce, comme ceux du projet.

    Renvoie aussi, pour chaque plateau, les pièces (objet, instance) posées dessus.
    """
    root = ElementTree.fromstring(raw)

    def clean(element: ElementTree.Element, inherited: dict[str, Any]) -> dict[str, Any]:
        items = {item.get("key") or "": item for item in element.findall("metadata")}
        scope = {**inherited, **{key: item.get("value") for key, item in items.items() if key in known}}
        for key, item in items.items():
            if key not in known:
                continue  # nom, matrice, filament... : ce n'est pas un réglage
            element.remove(item)
            for name, value in clean_option(key, scope, process).items():
                element.insert(0, ElementTree.Element("metadata", {"key": name, "value": value}))
        return scope

    for element in root.iter("object"):
        scope = clean(element, source)
        for part in element.iter("part"):
            clean(part, scope)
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
