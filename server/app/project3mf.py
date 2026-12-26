"""Lecture et préparation des projets 3MF.

Seuls les projets ElegooSlicer prévus pour la Carbon 2 sont acceptés en V1.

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

from PIL import Image

from .errors import AppError
from .presets import Preset, PresetStore

SETTINGS = "Metadata/project_settings.config"
MODEL_SETTINGS = "Metadata/model_settings.config"
MODEL = "3D/3dmodel.model"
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
PLATES = {"textured": "Textured PEI Plate", "smooth": "High Temp Plate"}


def _open(path: Path) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise AppError("Ce fichier 3MF est illisible ou abîmé") from None
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNPACKED:
        archive.close()
        raise AppError("Ce fichier 3MF est trop volumineux une fois décompressé", 413)
    return archive


def _read(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with archive.open(name) as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise AppError(f"{name} est anormalement gros dans ce 3MF", 413)
    return data


def _settings(archive: zipfile.ZipFile) -> dict[str, Any]:
    names = set(archive.namelist())
    if any(n.startswith("Metadata/Slic3r_PE") for n in names):
        raise AppError(
            "Ce 3MF vient de PrusaSlicer : ses réglages ne sont pas repris en V1. "
            "Télécharge plutôt le STL du modèle.", 422)
    if SETTINGS not in names:
        raise AppError(
            "Ce 3MF ne contient pas de réglages ElegooSlicer. Utilise le STL, ou ouvre-le "
            "dans ElegooSlicer et enregistre-le comme projet.", 422)
    try:
        config = json.loads(_read(archive, SETTINGS, MAX_SETTINGS))
    except ValueError:
        raise AppError("Les réglages de ce 3MF sont illisibles", 422) from None
    if not isinstance(config, dict):
        raise AppError("Les réglages de ce 3MF sont illisibles", 422)
    return config


def _check_target(config: dict[str, Any], model: str, nozzle: str) -> None:
    target = str(config.get("printer_model") or "imprimante inconnue")
    if target != model:
        if target.startswith("Bambu"):
            raise AppError(
                f"Ce projet est prévu pour une {target} : les 3MF Bambu ne sont pas pris en "
                "charge en V1. Utilise le STL du modèle.", 422)
        raise AppError(f"Ce projet est prévu pour : {target}. Il faut un projet {model}.", 422)
    diameters = config.get("nozzle_diameter") or []
    if diameters and str(diameters[0]) != nozzle:
        raise AppError(
            f"Ce projet est prévu pour une buse de {diameters[0]} mm, "
            f"la tienne est configurée en {nozzle} mm.", 422)


def inspect(path: Path, presets: PresetStore, model: str, nozzle: str) -> dict[str, Any]:
    """Ce que contient le projet, et le filament conseillé pour chaque couleur."""
    with _open(path) as archive:
        config = _settings(archive)
        _check_target(config, model, nozzle)
        head = b""
        if MODEL in archive.namelist():
            with archive.open(MODEL) as handle:
                head = handle.read(64 * 1024)
        title = re.search(rb'<metadata name="Title">([^<]{1,200})<', head)
        plates = 1
        if MODEL_SETTINGS in archive.namelist():
            raw = _read(archive, MODEL_SETTINGS, 50 * 1024**2)
            plates = max(1, len(re.findall(rb"<plate>", raw)))

    compatible = {p["name"] for p in presets.compatible("filament")}
    colours = config.get("filament_colour") or []
    materials = config.get("filament_type") or []
    ids = config.get("filament_settings_id") or []
    slots = []
    for i, colour in enumerate(colours):
        material = materials[i] if i < len(materials) else "PLA"
        current = ids[i] if i < len(ids) else ""
        native = current in compatible
        slots.append({
            "slot": i,
            "colour": colour,
            "material": material,
            "project_preset": current,
            "native": native,
            "suggested": current if native else presets.suggest_filament(material),
        })
    return {
        "kind": "3mf",
        "title": title.group(1).decode("utf-8", "replace") if title else "",
        "plates": plates,
        "process": config.get("print_settings_id"),
        "layer_height": config.get("layer_height"),
        "wall_loops": config.get("wall_loops"),
        "infill": config.get("sparse_infill_density"),
        "supports": str(config.get("enable_support")) == "1",
        "prime_tower": str(config.get("enable_prime_tower")) == "1",
        "plate": "textured" if config.get("curr_bed_type") == PLATES["textured"] else "smooth",
        "filaments": slots,
    }


def prepare(source: Path, target: Path, filaments: list[Preset], plate: str) -> dict[str, Any]:
    """Copie le projet avec les filaments et le plateau choisis.

    Renvoie les réglages écrits, pour contrôler ensuite le G-code produit.
    """
    with _open(source) as archive:
        config = _settings(archive)
        count = len(config.get("filament_colour") or [])
        if len(filaments) != count:
            raise AppError(f"Il faut choisir {count} filament(s), un par couleur du projet")
        for slot, preset in enumerate(filaments):
            _apply_filament(config, slot, count, preset)
        config["curr_bed_type"] = PLATES[plate]
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if info.filename == SETTINGS:
                    out.writestr(SETTINGS, json.dumps(config, ensure_ascii=False, indent=1))
                    continue
                with archive.open(info) as src, out.open(info.filename, "w", force_zip64=True) as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
    return config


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
