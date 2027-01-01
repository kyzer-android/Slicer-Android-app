"""Lecture et préparation des projets 3MF.

Un projet prévu pour la Carbon 2 garde tous ses réglages. Ceux des autres
imprimantes (ElegooSlicer, OrcaSlicer, Bambu Studio) sont convertis par bambu.py.

Pour changer un filament, on réécrit les réglages dans une copie du projet au
lieu d'utiliser l'option --load-filaments du slicer : mesuré sur la version
1.5.3.5, cette option supprime la tour de purge d'un projet multicolore dès que
les filaments portent le même nom, sans aucun avertissement.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from PIL import Image

from . import bambu, flush, shape
from .errors import AppError
from .presets import Preset, PresetStore
from .words import tr

SETTINGS = "Metadata/project_settings.config"
MODEL_SETTINGS = "Metadata/model_settings.config"
MODEL = "3D/3dmodel.model"
LAYER_GCODE = "Metadata/custom_gcode_per_layer.xml"
LAYER_RANGES = "Metadata/layer_config_ranges.xml"
MAX_ENTRIES = 2000
MAX_UNPACKED = 2 * 1024**3
MAX_SETTINGS = 10 * 1024**2
MAX_IMAGE = 20 * 1024**2

# Propres au projet : remplacer le profil ne doit pas changer la couleur.
KEEP_KEYS = {"filament_colour", "filament_multi_colour", "filament_colour_type"}
# Réglages que les profils Elegoo ne définissent pas : sans cela, la valeur de
# l'ancien filament resterait. Valeurs par défaut du slicer 1.5.3.5, relevées
# en comparant deux G-code.
DEFAULTS = {
    "filament_adhesiveness_category": ["0"],
    "filament_cooling_before_tower": ["10"],
    "retraction_distances_when_ec": ["10"],
    "supertack_plate_temp": ["35"],
    "supertack_plate_temp_initial_layer": ["35"],
}
# Réglages d'une pièce qui désignent une bobine.
OBJECT_FILAMENTS = {
    "extruder", "support_filament", "support_interface_filament", *bambu.FEATURE_FILAMENTS, *bambu.PART_FILAMENTS}
PLATES = {"textured": "Textured PEI Plate", "smooth": "High Temp Plate"}


def _open(path: Path) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise AppError(tr("Ce fichier 3MF est illisible ou abîmé")) from None
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNPACKED:
        archive.close()
        raise AppError(tr("Ce fichier 3MF est trop volumineux une fois décompressé"), 413)
    return archive


def _read(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with archive.open(name) as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise AppError(tr("{1} est anormalement gros dans ce 3MF", name), 413)
    return data


def _settings(archive: zipfile.ZipFile) -> dict[str, Any]:
    names = set(archive.namelist())
    if any(n.startswith("Metadata/Slic3r_PE") for n in names):
        raise AppError(
            tr("Ce 3MF vient de PrusaSlicer : ses réglages ne sont pas repris. Télécharge plutôt le STL du modèle."), 422)
    if SETTINGS not in names:
        raise AppError(
            tr("Ce 3MF ne contient pas de réglages ElegooSlicer. Utilise le STL, ou ouvre-le dans ElegooSlicer et enregistre-le comme projet."), 422)
    try:
        config = json.loads(_read(archive, SETTINGS, MAX_SETTINGS))
    except ValueError:
        raise AppError(tr("Les réglages de ce 3MF sont illisibles"), 422) from None
    if not isinstance(config, dict):
        raise AppError(tr("Les réglages de ce 3MF sont illisibles"), 422)
    return config


def _check_target(config: dict[str, Any], nozzle: str) -> None:
    if not config.get("printer_model"):
        raise AppError(tr("Ce projet ne dit pas pour quelle imprimante il est prévu. Utilise le STL."), 422)
    diameters = config.get("nozzle_diameter") or []
    if diameters and float(diameters[0]) != float(nozzle):
        raise NozzleMismatch(str(diameters[0]), nozzle)


class NozzleMismatch(AppError):
    """L'appli propose alors de changer la buse déclarée."""

    def __init__(self, wanted: str, mounted: str):
        super().__init__(
            tr("Ce projet est prévu pour une buse de {1} mm, la tienne est réglée sur {2} mm.", wanted, mounted), 422)
        self.extra = {"nozzle_wanted": wanted}


_PAINT = re.compile(rb'paint_color="([0-9A-Fa-f]+)"')


def painted_filaments(code: str) -> set[int]:
    """Numéros de filament (à partir de 1) contenus dans un code de peinture.

    Le code décrit un triangle éventuellement redécoupé, un chiffre hexadécimal
    par morceau, lu de droite à gauche. 0 veut dire « non peint ».
    """
    found = set()
    digits = (int(c, 16) for c in reversed(code))
    for digit in digits:
        if digit & 3:
            continue  # triangle redécoupé : ses morceaux suivent
        state = digit >> 2
        if state == 3:
            state = 3 + next(digits, 0)
        if state:
            found.add(state)
    return found


def _used_filaments(archive: zipfile.ZipFile, config: dict[str, Any], count: int, plates: int) -> list[list[int]]:
    """Filaments réellement utilisés par plateau, à partir de 0.

    Un projet en déclare souvent plus : inutile de demander une bobine pour
    chacun. Au moindre doute, un filament est compté comme utilisé.
    """
    names = archive.namelist()
    codes: set[bytes] = set()
    for name in names:
        if name.endswith(".model"):
            with archive.open(name) as handle:
                tail = b""
                while chunk := handle.read(4 * 1024 * 1024):
                    codes.update(_PAINT.findall(tail + chunk))
                    # Un code coupé entre deux lectures est relu en entier.
                    cut = (tail + chunk).rfind(b"paint_color=")
                    tail = (tail + chunk)[cut:] if cut >= 0 else chunk[-12:]
                    if len(tail) > 1024 * 1024:
                        tail = b""
    everywhere: set[int] = set()
    for code in codes:
        everywhere |= painted_filaments(code.decode())
    for key in ("support_filament", "support_interface_filament"):
        value = config.get(key)
        if str(config.get("enable_support")) == "1" and str(value).isdigit():
            everywhere.add(int(value))
    # « 1 » y veut dire « la bobine de la pièce ».
    everywhere |= {int(f) for key in bambu.FEATURE_FILAMENTS if (f := bambu.feature_filament(config.get(key)))}
    everywhere |= {f for key in bambu.PART_FILAMENTS if (f := bambu.part_filament(config.get(key)))}
    if LAYER_GCODE in names:
        everywhere |= {int(v) for v in re.findall(rb'extruder="(\d+)"', _read(archive, LAYER_GCODE, MAX_SETTINGS))}

    per_object: dict[str, set[int]] = {}
    on_plate: list[set[str]] = []
    if MODEL_SETTINGS in names:
        try:
            root = ElementTree.fromstring(_read(archive, MODEL_SETTINGS, 50 * 1024**2))
        except ElementTree.ParseError:
            raise AppError(tr("Les réglages de ce 3MF sont illisibles"), 422) from None
        for item in root.iter("object"):
            values = [m.get("value") or "" for m in item.iter("metadata")
                      if m.get("key") in OBJECT_FILAMENTS]
            per_object[item.get("id") or ""] = {int(v) for v in values if v.isdigit()}
        on_plate = [
            {m.get("value") or "" for m in plate.iter("metadata") if m.get("key") == "object_id"}
            for plate in root.iter("plate")]
    out = []
    for index in range(plates):
        objects = on_plate[index] if index < len(on_plate) else set(per_object)
        used = set(everywhere)
        for object_id in objects:
            used |= per_object.get(object_id, {1})
        used = {n - 1 for n in used if 1 <= n <= count}
        out.append(sorted(used) or [0])
    return out


def inspect(path: Path, presets: PresetStore, model: str, nozzle: str) -> dict[str, Any]:
    """Ce que contient le projet, et le filament conseillé pour chaque couleur."""
    with _open(path) as archive:
        config = _settings(archive)
        _check_target(config, nozzle)
        head = b""
        if MODEL in archive.namelist():
            with archive.open(MODEL) as handle:
                head = handle.read(64 * 1024)
        title = re.search(rb'<metadata name="Title">([^<]{1,200})<', head)
        plates = 1
        if MODEL_SETTINGS in archive.namelist():
            raw = _read(archive, MODEL_SETTINGS, 50 * 1024**2)
            plates = max(1, len(re.findall(rb"<plate>", raw)))
        used = _used_filaments(archive, config, len(config.get("filament_colour") or []), plates)

    converted = bambu.needs_conversion(config, model)
    # Un projet converti repart des valeurs Elegoo pour tout ce qui n'est pas repris.
    process = presets.closest_process(str(config.get("layer_height") or "0.2")) if converted else {}
    if converted:
        bambu.bed(config)  # refusé dès maintenant s'il est illisible
    shown = {**process, **bambu.author_settings(config)} if converted else config
    compatible = {p["name"] for p in presets.compatible("filament")}
    colours = config.get("filament_colour") or []
    materials = config.get("filament_type") or []
    ids = config.get("filament_settings_id") or []
    slots = []
    for i, colour in enumerate(colours):
        material = (materials[i] if i < len(materials) else "") or ""  # vide : le projet ne le dit pas
        current = ids[i] if i < len(ids) else ""
        native = current in compatible
        slots.append({
            "slot": i,
            "colour": colour,
            "material": material,
            "name": _filament_name(current, material),
            "project_preset": current,
            "native": native,
            "suggested": current if native else presets.suggest_filament(material or "PLA"),
        })
    return {
        "kind": "3mf",
        "title": title.group(1).decode("utf-8", "replace") if title else "",
        "converted": converted,
        "creator": bambu.describe(config, process) if converted else None,
        "source_printer": config.get("printer_model"),
        "plates": plates,
        "used_filaments": used,
        "process": config.get("print_settings_id"),
        "layer_height": shown.get("layer_height"),
        "wall_loops": shown.get("wall_loops"),
        "infill": shown.get("sparse_infill_density"),
        "supports": str(shown.get("enable_support")) == "1",
        "prime_tower": str(shown.get("enable_prime_tower")) == "1",
        "plate": "textured" if config.get("curr_bed_type") == PLATES["textured"] else "smooth",
        "filaments": slots,
    }


def _filament_name(preset: str, material: str) -> str:
    """Le filament choisi par le créateur : « Bambu PLA Basic @BBL A1(piece.3mf) » devient « Bambu PLA Basic »."""
    name = re.sub(r"\([^()]*\.3mf\)\s*$", "", preset, flags=re.IGNORECASE).split("@")[0].strip()
    return "" if name.lower() == material.lower() else name


def effective(path: Path, presets: PresetStore, model: str, plate: int) -> tuple[dict[str, Any], shape.Shape | None]:
    """Les réglages qui seront tranchés sans rien changer, et la taille des pièces de ce plateau."""
    with _open(path) as archive:
        config = _settings(archive)
        settings = _read(archive, MODEL_SETTINGS, 50 * 1024**2) if MODEL_SETTINGS in archive.namelist() else None
        try:
            size = shape.of_project(archive, config, settings, plate)
        except (ValueError, ElementTree.ParseError):
            size = None  # géométrie inattendue : on conseille sans la taille
    if not bambu.needs_conversion(config, model):
        return config, size
    process = presets.closest_process(str(config.get("layer_height") or "0.2"))
    return {**process, **bambu.author_settings(config)}, size


def prepare(
    source: Path, target: Path, presets: PresetStore, model: str, filaments: list[Preset], plate: str,
    colours: list[str] | None, rules: flush.Rules, changes: dict[str, str] | None = None, single: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Copie le projet avec les filaments et le plateau choisis.

    `colours` donne les couleurs des vraies bobines ; sans elles, celles du
    projet sont gardées. `changes` remplace des réglages du projet, `single`
    l'imprime d'une seule couleur, sans changer de filament. Renvoie les réglages écrits, pour contrôler ensuite le
    G-code produit, et les avertissements à montrer.
    """
    with _open(source) as archive:
        config = _settings(archive)
        original = config.get("filament_colour") or []
        count = len(original)
        if len(filaments) != count:
            raise AppError(tr("Il faut choisir {1} filament(s), un par couleur du projet", count))
        if bambu.needs_conversion(config, model):
            result = _convert(
                archive, target, config, presets, filaments, plate, colours or original, rules, changes or {}, single)
            if single:
                _merge_colours(target)
            return result
        for slot, preset in enumerate(filaments):
            _apply_filament(config, slot, count, preset)
        if colours:
            _apply_colours(config, colours, rules)
        config["curr_bed_type"] = PLATES[plate]
        _adapt(config, changes or {}, single)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr(SETTINGS, _dump(config))
            for info in archive.infolist():
                if not info.is_dir() and info.filename != SETTINGS:
                    _copy(archive, out, info)
    if single:
        _merge_colours(target)
    return config, []


def _adapt(config: dict[str, Any], changes: dict[str, str], single: bool) -> None:
    config.update(changes)
    if single:
        config["enable_prime_tower"] = "0"
        # 0 : la bobine de la pièce.
        config.update({key: "0" for key in OBJECT_FILAMENTS & set(config)})


_PAINTED = re.compile(rb'\s(?:paint_color|slic3rpe:mmu_segmentation)="[^"]*"')


def _merge_colours(path: Path) -> None:
    """Retire du projet tout ce qui fait changer de filament : peinture, pièces, couches."""
    merged = path.with_suffix(".une-couleur")
    with zipfile.ZipFile(path) as archive, zipfile.ZipFile(merged, "w", zipfile.ZIP_DEFLATED) as out:
        for info in archive.infolist():
            if info.filename.endswith(".model"):
                with archive.open(info) as src, out.open(info.filename, "w", force_zip64=True) as dst:
                    tail = b""
                    while chunk := src.read(1024 * 1024):
                        data = tail + chunk
                        # On ne traite que des balises entières.
                        cut = data.rfind(b"<") if b"<" in data else 0
                        dst.write(_PAINTED.sub(b"", data[:cut]))
                        tail = data[cut:]
                    dst.write(_PAINTED.sub(b"", tail))
            elif info.filename in (MODEL_SETTINGS, LAYER_RANGES, LAYER_GCODE):
                out.writestr(info.filename, _one_filament(_read(archive, info.filename, 50 * 1024**2)))
            else:
                _copy(archive, out, info)
    merged.replace(path)


def _one_filament(raw: bytes) -> bytes:
    root = ElementTree.fromstring(raw)
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "metadata" and child.get("key") == "extruder":
                child.set("value", "1")
            elif (child.get("key") or child.get("opt_key")) in OBJECT_FILAMENTS:
                parent.remove(child)
            elif child.tag == "layer" and child.get("type") == "2":
                parent.remove(child)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _dump(config: dict[str, Any]) -> str:
    return json.dumps(config, ensure_ascii=False, indent=1)


def _copy(archive: zipfile.ZipFile, out: zipfile.ZipFile, info: zipfile.ZipInfo) -> None:
    with archive.open(info) as src, out.open(info.filename, "w", force_zip64=True) as dst:
        while chunk := src.read(1024 * 1024):
            dst.write(chunk)


def _apply_colours(config: dict[str, Any], colours: list[str], rules: flush.Rules) -> None:
    colours = [flush.normalise(c) for c in colours]
    config["filament_colour"] = colours
    config["filament_multi_colour"] = list(colours)
    config["filament_colour_type"] = ["1"] * len(colours)
    config["flush_volumes_matrix"] = flush.matrix(colours, rules)


# Seules ces données d'un projet converti sont copiées telles quelles. Le reste
# (G-code déjà tranché, profils embarqués, photos) est laissé de côté.
_KEPT = re.compile(
    r"3D/(?!3dmodel\.model$).+|_rels/\.rels|\[Content_Types\]\.xml|"
    r"Metadata/(?:plate_(?:no_light_)?\d+(?:_small)?\.png|top_\d+\.png|pick_\d+\.png|"
    r"cut_information\.xml|layer_heights_profile\.txt|brim_ear_points\.txt)")
_APPLICATION = re.compile(rb'(<metadata name="Application">)[^<]*(<)')


def _convert(
    archive: zipfile.ZipFile, target: Path, source: dict[str, Any], presets: PresetStore,
    filaments: list[Preset], plate: str, colours: list[str], rules: flush.Rules, changes: dict[str, str], single: bool,
) -> tuple[dict[str, Any], list[str]]:
    machine = presets.resolve("machine", presets.machine)
    process = presets.closest_process(str(source.get("layer_height") or "0.2"))
    config = bambu.convert_config(source, machine, process, filaments, colours, DEFAULTS)
    _apply_colours(config, colours, rules)
    config["curr_bed_type"] = PLATES[plate]

    names = set(archive.namelist())
    known = (set(source) | set(process) | bambu.intent(source) | bambu.SPEEDS | bambu.FLOWS | bambu.OTHER_FLOWS
             | set(bambu.FEATURE_FILAMENTS) | bambu.PART_FILAMENTS) \
        - {"extruder", "name"}
    plates: list[list[tuple[str, str]]] = [[]]
    settings = None
    if MODEL_SETTINGS in names:
        settings, plates = bambu.clean_model_settings(
            _read(archive, MODEL_SETTINGS, 50 * 1024**2), known, source, process)
    old, new = bambu.bed(source), bambu.bed(machine)
    offsets = bambu.shifts(max(len(plates), 1), old, new)
    bambu.place_towers(source, config, old, new, len(plates))
    _adapt(config, changes, single)
    warnings = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr(SETTINGS, _dump(config))
        if settings:
            out.writestr(MODEL_SETTINGS, settings)
        if LAYER_RANGES in names:
            out.writestr(LAYER_RANGES, _clean_ranges(
                _read(archive, LAYER_RANGES, MAX_SETTINGS), known, source, process))
        if LAYER_GCODE in names:
            data, removed = _clean_layer_gcode(
                _read(archive, LAYER_GCODE, MAX_SETTINGS), str(machine.get("machine_pause_gcode") or "M600"))
            out.writestr(LAYER_GCODE, data)
            if removed:
                warnings.append(tr("Le G-code personnalisé ajouté par l'auteur à certaines couches a été retiré"))
        for info in archive.infolist():
            if info.is_dir():
                continue
            if info.filename == MODEL:
                _rewrite_model(archive, out, plates, offsets)
            elif _KEPT.fullmatch(info.filename):
                _copy(archive, out, info)
    return config, warnings


def _rewrite_model(
    archive: zipfile.ZipFile, out: zipfile.ZipFile, plates: list[list[tuple[str, str]]],
    offsets: list[tuple[float, float]],
) -> None:
    """Recopie la géométrie en flux, et ne modifie que l'en-tête et <build>."""
    marker = b"<build"
    with archive.open(MODEL) as src, out.open(MODEL, "w", force_zip64=True) as dst:
        buffer = src.read(1024 * 1024)
        # Un fichier signé Bambu Studio serait lu avec les règles de Bambu.
        buffer = _APPLICATION.sub(rb"\1ElegooSlicer-1.5.3.5\2", buffer, count=1)
        while (at := buffer.find(marker)) < 0:
            chunk = src.read(1024 * 1024)
            if not chunk:
                raise AppError(tr("Ce 3MF ne contient aucune pièce à imprimer"), 422)
            dst.write(buffer[:-len(marker)])
            buffer = buffer[-len(marker):] + chunk
        dst.write(buffer[:at])
        rest = buffer[at:] + src.read(MAX_SETTINGS)
        dst.write(bambu.move_items(rest.decode("utf-8"), plates, offsets).encode("utf-8"))


def _clean_ranges(raw: bytes, known: set[str], source: dict[str, Any], process: dict[str, Any]) -> bytes:
    root = ElementTree.fromstring(raw)
    for area in root.iter("range"):
        options = {option.get("opt_key") or "": option for option in area.findall("option")}
        scope = {**source, **{key: option.text for key, option in options.items() if key in known}}
        for key, option in options.items():
            if key not in known:
                continue
            area.remove(option)
            for name, value in bambu.clean_option(key, scope, process).items():
                ElementTree.SubElement(area, "option", {"opt_key": name}).text = value
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _clean_layer_gcode(raw: bytes, pause: str) -> tuple[bytes, bool]:
    """Garde les pauses et changements de filament, retire tout autre G-code."""
    root = ElementTree.fromstring(raw)
    removed = False
    for parent in root.iter():
        for layer in list(parent.findall("layer")):
            if layer.get("type") == "1":
                layer.set("gcode", pause)
            elif layer.get("type") == "2":
                layer.set("gcode", "tool_change")
            else:
                parent.remove(layer)
                removed = True
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True), removed


def _apply_filament(config: dict[str, Any], slot: int, count: int, preset: Preset) -> None:
    values = {**DEFAULTS, **preset}
    if isinstance(preset.get("filament_id"), str):
        values["filament_ids"] = [preset["filament_id"]]
    for key, value in values.items():
        current = config.get(key)
        if (
            key not in KEEP_KEYS
            and isinstance(value, list) and len(value) == 1
            and isinstance(current, list) and len(current) == count
        ):
            current[slot] = value[0]
    ids = config.get("filament_settings_id")
    if isinstance(ids, list) and len(ids) == count:
        ids[slot] = preset["name"]
    # Listes indexées [impression, filament 1..n, machine] : le filament choisi
    # n'a plus de différence avec son profil d'origine.
    differences = config.get("different_settings_to_system")
    if isinstance(differences, list) and len(differences) > slot + 1:
        differences[slot + 1] = ""


def preview(path: Path, plate_index: int, size: int) -> bytes | None:
    """L'aperçu enregistré dans le projet, réduit, en PNG."""
    with _open(path) as archive:
        name = f"Metadata/plate_{plate_index}.png"
        if name not in archive.namelist():
            return None
        raw = _read(archive, name, MAX_IMAGE)
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 4096 * 4096:
                return None
            small = image.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    out = io.BytesIO()
    small.save(out, "PNG")
    return out.getvalue()
