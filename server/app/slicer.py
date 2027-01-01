"""Modèles reçus et travaux de tranchage.

Un seul tranchage à la fois (le slicer est gourmand), les autres attendent.
Chaque modèle et chaque travail a son dossier dans DATA_DIR et survit à un
redémarrage.

La construction de la commande est en partie adaptée de
nict41/nict41-s-HA-Apps (MIT, voir THIRD_PARTY_NOTICES.md).
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import shutil
import signal
import subprocess
import threading
import time
import unicodedata
import uuid
import zipfile
from pathlib import Path
from typing import Any, BinaryIO
from xml.etree import ElementTree

from . import bambu, conversion, details, flush, mesh, project3mf, shape, slicings, thumbnail
from .config import Settings
from .errors import AppError
from .originals import Originals
from .presets import PresetStore
from .printer import DIRECT_TRAY
from .store import Store
from .words import freeze, thaw, tr

LOG = logging.getLogger("slicer")

ID_RE = re.compile(r"[0-9a-f]{12}")
THUMBNAIL_SIZE = 144
PREVIEW_SIZE = 512  # l'image montrée par l'appli
DRAWN = 60_000  # triangles : au-delà, l'image demande plus de temps sans être plus nette

# Réglages modifiables pour un STL, avec leur format. Un 3MF garde les siens.
OVERRIDES = {
    "infill": ("sparse_infill_density", re.compile(r"(100|[1-9]?\d)"), "{}%"),
    "walls": ("wall_loops", re.compile(r"[1-9]|1\d|20"), "{}"),
}
# Comparés entre le projet et le G-code : ils ne doivent jamais bouger seuls.
VERIFIED = (
    "layer_height", "wall_loops", "sparse_infill_density", "sparse_infill_pattern",
    "enable_support", "enable_prime_tower", "print_sequence", "outer_wall_speed",
)


# Erreurs du slicer les plus probables, en clair.
REASONS = {
    "no object fully inside": tr("la pièce est trop grande ou mal placée pour le plateau de 256 × 256 mm"),
    "over the boundary": tr("la pièce dépasse du plateau de 256 × 256 mm"),
    "conflicts": tr("deux pièces, ou une pièce et la tour de purge, se touchent"),
    "temperature difference": tr("les températures de ces filaments sont trop différentes"),
    "compatible with the plate type": tr("ce filament ne va pas avec cette face du plateau"),
    "incorrect slicing parameters": tr("un réglage du projet est refusé par le slicer"),
    "Spiral Vase": tr("un réglage ne va pas avec le mode vase"),
    "Out of memory": tr("le modèle est trop détaillé pour la mémoire du serveur"),
    "Triangle count": tr("le modèle est trop détaillé"),
    "can not be parsed": tr("le fichier est illisible"),
}


# ElegooSlicer 1.5.3.5 compte parfois mal les filaments d'une pièce peinte
# (ModelVolume::get_extruders relit un cache jamais rempli). S'il croit n'en voir
# qu'un, il retire la tour de purge sans le dire. Le même fichier passe à l'essai
# suivant ; c'est aussi bien plus rare avec le journal complet (--debug 5).
TOWER_TRIES = 6


def lost_tower(expected: dict[str, Any], final: dict[str, str], tools: list[int]) -> bool:
    return (
        len(tools) > 1 and str(expected.get("enable_prime_tower")) == "1"
        and expected.get("print_sequence") != "by object" and str(expected.get("spiral_mode")) != "1"
        and final.get("enable_prime_tower") == "0")


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


NAME_LENGTH = 80


def gcode_name(name: str, title: str = "", materials: list[str] | None = None) -> str:
    """Un nom que l'imprimante accepte à coup sûr : ASCII, sans chemin.

    Un nom entièrement en chinois, par exemple, se replie sur le titre du projet.
    Les matières sont ajoutées à la fin : la même pièce en PLA et en TPU donne
    deux fichiers. Celles que le nom contient déjà ne sont pas répétées.
    """
    def finished(stem: str) -> str:
        missing = [m for m in dict.fromkeys(materials or []) if not re.search(rf"(?<![A-Za-z]){re.escape(m)}(?!-?[A-Za-z])", stem, re.I)]
        end = re.sub(r"[^A-Za-z0-9+-]+", "", "+".join(missing))
        end = f"_{end}" if end else ""
        return stem[:NAME_LENGTH - len(end)].strip(" ._-") + end + ".gcode"

    for candidate in (Path(name).stem, title):
        ascii_name = unicodedata.normalize("NFKD", candidate).encode("ascii", "ignore").decode()
        clean = re.sub(r"[^A-Za-z0-9 .()+-]+", "_", ascii_name).strip(" ._-")
        if clean:
            return finished(clean)
    return finished("piece")


class JobStore:
    def __init__(self, store: Store, presets: PresetStore):
        self.store = store
        self.presets = presets
        settings = store.current
        self.models = settings.data_dir / "models"
        self.jobs = settings.data_dir / "jobs"
        self.models.mkdir(parents=True, exist_ok=True)
        self.jobs.mkdir(parents=True, exist_ok=True)
        self.originals = Originals(settings.data_dir)
        self._queue: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        for job in self.list_jobs():
            if job["state"] in ("queued", "running"):
                self._update(job["id"], state="failed", error=tr("Serveur redémarré pendant le tranchage"))
        threading.Thread(target=self._work, name="slicer", daemon=True).start()

    @property
    def settings(self) -> Settings:
        return self.store.current

    # ── Modèles ─────────────────────────────────────────────────────────────

    def add_model(self, filename: str, stream: BinaryIO) -> dict[str, Any]:
        suffix = Path(filename).suffix.lower()
        if suffix not in (".stl", ".3mf"):
            raise AppError(tr("Seuls les fichiers STL et 3MF sont acceptés"), 415)
        model_id = _new_id()
        folder = self.models / model_id
        folder.mkdir()
        try:
            path = folder / f"model{suffix}"
            size, limit = 0, self.settings.max_upload_mb * 1024**2
            with path.open("wb") as out:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise AppError(tr("Fichier trop gros ({1} Mo maximum)", self.settings.max_upload_mb), 413)
                    out.write(chunk)
            if suffix == ".3mf":
                info = project3mf.inspect(
                    path, self.presets, self.settings.printer_model, self.settings.nozzle)
            else:
                info = self._inspect_stl(path, size)
            info.update(id=model_id, filename=Path(filename).name[:200], size=size, created=int(time.time()))
            self._write(folder / "info.json", info)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        self._prune(self.models)
        return info

    @staticmethod
    def _inspect_stl(path: Path, size: int) -> dict[str, Any]:
        with path.open("rb") as handle:
            head = handle.read(84)
        count = int.from_bytes(head[80:84], "little") if len(head) == 84 else 0
        binary = count > 0 and size >= 84 + 50 * count
        if not binary and not head.lstrip().startswith(b"solid"):
            raise AppError(tr("Ce fichier n'est pas un STL valide"), 422)
        return {"kind": "stl", "title": "", "plates": 1, "filaments": []}

    def model(self, model_id: str) -> tuple[dict[str, Any], Path]:
        info = self._load(self.models, model_id, tr("Modèle introuvable"), "info.json")
        return info, self.models / model_id / f"model.{info['kind']}"

    def model_preview(self, model_id: str, plate_index: int, colour: str = "") -> bytes:
        """L'image du modèle, dessinée dans cette couleur si le fichier n'en contient pas."""
        info, path = self.model(model_id)
        try:
            return self._picture(info, path, plate_index, colour, PREVIEW_SIZE)
        except (AppError, ValueError):
            raise AppError(tr("Pas d'aperçu pour ce modèle"), 404) from None

    def _picture(self, info: dict[str, Any], path: Path, plate_index: int, colour: str, size: int) -> bytes:
        """Celle du projet, faite par son créateur. Un STL n'en a jamais, un 3MF parfois pas."""
        if info["kind"] == "3mf" and (png := project3mf.preview(path, plate_index, size)) is not None:
            return png
        found = mesh.lighter(self._mesh(info, path, plate_index), DRAWN)
        return thumbnail.render(found.corners(), colour or next((f["colour"] for f in info["filaments"]), ""), size)

    def _mesh(self, info: dict[str, Any], path: Path, plate_index: int) -> mesh.Mesh:
        try:
            return mesh.from_project(path, plate_index) if info["kind"] == "3mf" else mesh.from_stl(path)
        except (ValueError, KeyError, zipfile.BadZipFile, ElementTree.ParseError):
            LOG.warning("forme illisible : %s", path, exc_info=True)
            raise AppError(tr("Cette pièce ne peut pas être affichée en 3D"), 422) from None

    def conversion(
        self, model_id: str, material: str, firmness: str = "normal", plate_index: int = 1, process: str | None = None,
        orient: bool = False, infill: int | None = None, walls: int | None = None,
    ) -> conversion.Plan:
        """Les réglages à changer pour imprimer ce plateau dans une autre matière."""
        info, path = self.model(model_id)
        if info["kind"] == "3mf":
            if not 1 <= plate_index <= info["plates"]:
                raise AppError(tr("Ce projet contient {1} plateau(x)", info["plates"]))
            before, size = project3mf.effective(path, self.presets, self.settings.printer_model, plate_index)
            used = info["used_filaments"][plate_index - 1]
            planned = {conversion.family(f["material"]) for f in info["filaments"] if f["slot"] in used}
            source = planned.pop() if len(planned) == 1 else ""  # matières mélangées : on n'efface rien
        else:
            if not process:
                raise AppError(tr("Choisis un profil d'impression pour ce STL"))
            before, size, source = self.presets.require("process", process), shape.of_stl(path, orient), ""
        bed = bambu.bed(self.presets.resolve("machine", self.settings.machine))
        standard = self.presets.closest_process(str(before.get("layer_height") or "0.2")) if source else None
        return conversion.plan(material, firmness, before, size, bed, infill, walls, source, standard)

    # ── Travaux ─────────────────────────────────────────────────────────────

    def create_job(self, request: dict[str, Any]) -> dict[str, Any]:
        info, _ = self.model(request["model_id"])
        filaments = request["filaments"]
        for name in filaments:
            self.presets.require("filament", name)
        if info["kind"] == "3mf":
            if len(filaments) != len(info["filaments"]):
                raise AppError(tr("Il faut choisir {1} filament(s), un par couleur", len(info["filaments"])))
            if request.get("process") or request.get("overrides"):
                raise AppError(tr("Un projet 3MF garde ses propres réglages d'impression"))
            if not 1 <= request["plate_index"] <= info["plates"]:
                raise AppError(tr("Ce projet contient {1} plateau(x)", info["plates"]))
        else:
            if len(filaments) != 1:
                raise AppError(tr("Un STL s'imprime avec un seul filament"))
            if not request.get("process"):
                raise AppError(tr("Choisis un profil d'impression pour ce STL"))
            self.presets.require("process", request["process"])
            self._overrides(request.get("overrides") or {})
        if wanted := request.get("conversion"):
            request["settings"] = self.conversion(
                request["model_id"], plate_index=request["plate_index"], process=request.get("process"),
                orient=bool(request.get("orient")), **wanted).settings
        used = info["used_filaments"][request["plate_index"] - 1] if info["kind"] == "3mf" else [0]
        materials = [m for slot, name in enumerate(filaments) if slot in used and (m := self._material(name))]
        job_id = _new_id()
        job = {
            "id": job_id, "state": "queued", "created": int(time.time()),
            "filename": info["filename"], "gcode_name": gcode_name(info["filename"], info["title"], materials),
            "request": request, "warnings": [], "nozzle": self.settings.nozzle,
        }
        (self.jobs / job_id).mkdir()
        self._write(self.jobs / job_id / "job.json", job)
        self._queue.put(job_id)
        self._prune(self.jobs)
        return job

    def _material(self, filament: str) -> str:
        found = self.presets.require("filament", filament).get("filament_type")
        return str((found[0] if found else "") if isinstance(found, list) else found or "").strip()

    @staticmethod
    def _overrides(values: dict[str, Any]) -> dict[str, str]:
        out = {}
        for key, value in values.items():
            if value is None:
                continue
            if key == "supports":
                out["enable_support"] = "1" if value else "0"
                continue
            if key not in OVERRIDES:
                raise AppError(tr("Réglage non modifiable : {1}", key))
            setting, pattern, template = OVERRIDES[key]
            if not pattern.fullmatch(str(value)):
                raise AppError(tr("Valeur refusée pour {1} : {2}", key, value))
            out[setting] = template.format(value)
        return out

    def job(self, job_id: str) -> dict[str, Any]:
        return self._load(self.jobs, job_id, tr("Tranchage introuvable"), "job.json")

    def list_jobs(self) -> list[dict[str, Any]]:
        found = []
        for path in self.jobs.glob("*/job.json"):
            try:
                found.append(thaw(json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                continue
        return sorted(found, key=lambda j: j["created"], reverse=True)

    def gcode(self, job_id: str) -> tuple[Path, dict[str, Any]]:
        job = self.job(job_id)
        path = self.jobs / job_id / "result.gcode"
        if job["state"] != "done" or not path.is_file():
            raise AppError(tr("Le G-code n'est pas prêt"), 409)
        return path, job

    def thumbnail(self, job_id: str) -> Path:
        self.job(job_id)
        path = self.jobs / job_id / "thumbnail.png"
        if not path.is_file():
            raise AppError(tr("Pas d'aperçu pour ce tranchage"), 404)
        return path

    def delete_job(self, job_id: str) -> None:
        if self.job(job_id)["state"] == "running":
            raise AppError(tr("Ce tranchage est en cours"), 409)
        shutil.rmtree(self.jobs / job_id, ignore_errors=True)

    # ── Vue 3D ──────────────────────────────────────────────────────────────

    def shape(self, model_id: str, plate_index: int, colours: list[str] | None = None, limit: int = mesh.FULL) -> bytes:
        """La pièce d'origine, pour la vue 3D de l'appli."""
        info, path = self.model(model_id)
        return mesh.pack(self._mesh(info, path, plate_index), colours or [f["colour"] for f in info["filaments"]], limit)

    def _keep_shape(self, folder: Path, info: dict[str, Any], model: Path, plate_index: int, request: dict[str, Any]) -> None:
        """La version légère, gardée quand le modèle est jeté."""
        try:
            (folder / "shape.gz").write_bytes(
                self.shape(info["id"], plate_index, request.get("colours"), mesh.LIGHT))
        except Exception as err:  # la vue 3D ne doit jamais faire échouer un tranchage
            LOG.warning("version légère de %s : %s", model, err)

    def light_shape(self, job_id: str) -> Path:
        return self.jobs / job_id / "shape.gz"

    def sent(self, job_id: str) -> None:
        """Ce tranchage est maintenant sur l'imprimante. Son modèle reste ici tant que le fichier y est."""
        self._update(job_id, sent=int(time.time()))
        job = self.job(job_id)
        before = self.originals.get(job["gcode_name"])
        self.originals.keep(job["gcode_name"], job["request"]["model_id"], job["request"].get("plate_index", 1))
        if before:
            self._drop_unused(before["model_id"])  # un fichier du même nom vient d'être remplacé

    def original(self, name: str) -> tuple[dict[str, Any], int]:
        """Le modèle d'un G-code de l'imprimante et son plateau, pour le retrancher."""
        found = self.originals.get(name)
        if found is None or not (self.models / found["model_id"]).is_dir():
            raise AppError(tr("Le modèle de cette pièce n'est plus sur le serveur. Ouvre de nouveau son 3MF ou son STL."), 404)
        return self.model(found["model_id"])[0], found["plate_index"]

    def details(self, name: str) -> dict[str, Any]:
        """Ce que le modèle d'un fichier dit de lui. Mesurer une grosse pièce est long : c'est fait une fois."""
        info, plate = self.original(name)
        model = self.model(info["id"])[1]
        kept = self.models / info["id"] / f"details-{plate}.json"
        try:
            found = json.loads(kept.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            try:
                found = details.read(model, plate) if info["kind"] == "3mf" else {"title": "", "objects": [], "pictures": 0}
            except (zipfile.BadZipFile, KeyError, OSError):
                raise AppError(tr("Ce fichier 3MF est illisible ou abîmé")) from None
            try:
                found["size"] = details.extent(self._mesh(info, model, plate))
            except AppError:
                found["size"] = []  # trop lourde, ou illisible
            self._write(kept, found)
        used = info["used_filaments"][plate - 1] if info["kind"] == "3mf" else []
        return {
            **found, "kind": info["kind"], "filename": info["filename"], "plate": plate, "plates": info["plates"],
            "printer": info.get("source_printer") or "", "filaments": [f for f in info["filaments"] if f["slot"] in used],
            "shared": sorted(n for n, m in self.originals.models_by_name().items() if m == info["id"] and n != name),
        }

    def photo(self, name: str, index: int) -> bytes:
        info, _ = self.original(name)
        if info["kind"] != "3mf":
            raise AppError(tr("Image introuvable"), 404)
        return details.photo(self.model(info["id"])[1], index)

    def spaces(self) -> dict[str, int]:
        """La place que prend ici chaque fichier de l'imprimante : son modèle et, avant la fin de l'impression, sa copie."""
        models: dict[str, int] = {}
        out: dict[str, int] = {}
        for name, model_id in self.originals.models_by_name().items():
            if model_id not in models:
                models[model_id] = weight(self.models / model_id)
            out[name] = models[model_id]
        for job in self.list_jobs():
            if job.get("sent"):
                out[job["gcode_name"]] = out.get(job["gcode_name"], 0) + weight(self.jobs / job["id"])
        return out

    def forget(self, name: str) -> None:
        """Ce fichier n'est plus sur l'imprimante : son modèle part avec lui, sauf s'il sert à un autre."""
        found = self.originals.get(name)
        self.originals.forget(name)
        for job in self.list_jobs():
            if job["gcode_name"] == name and job.get("sent"):
                shutil.rmtree(self.jobs / job["id"], ignore_errors=True)
        if found:
            self._drop_unused(found["model_id"])

    def _drop_unused(self, model_id: str) -> None:
        mine = [j for j in self.list_jobs() if j["request"]["model_id"] == model_id]
        if model_id in self.originals.models() or any(j["state"] in ("queued", "running") for j in mine):
            return
        shutil.rmtree(self.models / model_id, ignore_errors=True)
        for job in mine:
            shutil.rmtree(self.jobs / job["id"], ignore_errors=True)

    def _printed_as(self, name: str) -> dict[str, Any] | None:
        """Le dernier tranchage envoyé à l'imprimante sous ce nom."""
        sent = [j for j in self.list_jobs() if j["gcode_name"] == name and j.get("sent")]
        return max(sent, key=lambda j: j["sent"], default=None)

    def original_shape(self, name: str) -> bytes | None:
        """La pièce complète, tant que son modèle est encore là."""
        job = self._printed_as(name)
        if job is None or not (self.models / job["request"]["model_id"]).is_dir():
            return None
        try:
            return self.shape(job["request"]["model_id"], job["request"]["plate_index"], job["request"].get("colours"))
        except AppError:
            return None

    def finished(self, name: str) -> None:
        """La pièce est imprimée : la copie du G-code ne sert plus.

        Le modèle non plus, si aucun fichier de l'imprimante n'en vient. Un projet
        à plusieurs plateaux est gardé, pour imprimer les suivants. Un modèle
        tranché de nouveau depuis aussi.
        """
        job = self._printed_as(name)
        if job is None:
            return
        model_id = job["request"]["model_id"]
        others = [j for j in self.list_jobs() if j["request"]["model_id"] == model_id and j["id"] != job["id"]]
        shutil.rmtree(self.jobs / job["id"], ignore_errors=True)
        try:
            info, _ = self.model(model_id)
        except AppError:
            return
        if info["plates"] == 1 and all(j["created"] <= job["created"] for j in others):
            for old in others:
                shutil.rmtree(self.jobs / old["id"], ignore_errors=True)
            self._drop_unused(model_id)
        LOG.info("pièce imprimée : %s", name)

    # ── Exécution ───────────────────────────────────────────────────────────

    def _work(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                job = self.job(job_id)
            except AppError:
                continue  # supprimé pendant l'attente
            try:
                self._update(job_id, state="running", started=int(time.time()))
                result = self._slice(job)
                self._update(job_id, state="done", finished=int(time.time()), **result)
            except AppError as err:
                self._update(job_id, state="failed", error=err.message)
            except Exception:
                LOG.exception("tranchage %s", job_id)
                self._update(job_id, state="failed", error=tr("Erreur interne, voir le journal du serveur"))

    def _slice(self, job: dict[str, Any]) -> dict[str, Any]:
        request = job["request"]
        info, model = self.model(request["model_id"])
        folder = self.jobs / job["id"]
        work = folder / "work"
        out = work / "out"
        out.mkdir(parents=True)
        (work / "datadir").mkdir()
        plate_index = request["plate_index"]
        direct = any(tray["tray_id"] == DIRECT_TRAY for tray in request.get("trays") or [])
        filaments = [self.presets.require("filament", name) for name in request["filaments"]]
        base = [
            "--debug", "5", "--datadir", str(work / "datadir"),
            "--slice", str(plate_index), "--outputdir", str(out), "--export-3mf", "result.3mf",
        ]
        if info["kind"] == "3mf":
            project = work / "project.3mf"
            expected, notes = project3mf.prepare(
                model, project, self.presets, self.settings.printer_model, filaments, request["plate"],
                request.get("colours"),
                flush.load_rules(self.settings.system_profiles, self.settings.machine),
                request.get("settings"), direct)
            args = [*base, str(project)]
        else:
            notes = []
            args, expected = self._stl_arguments(base, work, model, request, filaments[0])

        result = folder / "result.gcode"
        for _ in range(TOWER_TRIES):
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            self._run(args, work)
            produced = sorted(out.glob("*.gcode"))
            if not produced:
                raise AppError(tr("Le slicer n'a produit aucun G-code : {1}", self._reason(out)))
            shutil.move(produced[0], result)
            final = read_config(result)
            tools = read_tools(result)
            if not lost_tower(expected, final, tools):
                break
            LOG.warning("tour de purge oubliée par le slicer, on recommence")
        else:
            raise AppError(tr("Le slicer oublie la tour de purge de cette pièce multicolore. Réessaie."))
        if direct:
            if tools != [0]:
                raise AppError(tr("Le slicer a gardé plusieurs couleurs dans cette pièce : elle ne peut pas s'imprimer en TPU."))
            if not forget_canvas(result):
                raise AppError(tr("Départ du G-code inattendu : la bobine directe n'a pas pu être préparée"))
        warnings = notes + self._verify(expected, final, len(tools))
        warnings += self._embed_preview(folder, result, info, model, plate_index, filaments[0], request)
        if not level_part_every_time(result):
            warnings.append(tr("La zone de la pièce ne sera pas nivelée : lignes de nivellement introuvables dans le G-code"))
        self._keep_shape(folder, info, model, plate_index, request)
        stats = read_stats(result, len(filaments))
        shutil.rmtree(work, ignore_errors=True)
        area = read_leveling_area(result)
        details = slicings.describe(final, tools, request["plate"])
        if wanted := request.get("conversion"):
            details["conversion"] = conversion.LABELS[wanted["material"]]
        return {"stats": stats, "warnings": warnings, "area": area, "tools": tools, "details": details}

    def _stl_arguments(
        self, base: list[str], work: Path, model: Path, request: dict[str, Any], filament: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        machine = self.presets.resolve("machine", self.settings.machine)
        process = self.presets.require("process", request["process"])
        process.update(self._overrides(request.get("overrides") or {}))
        process.update(request.get("settings") or {})
        for preset in (process, filament):
            preset["compatible_printers"] = [self.settings.machine]
            preset["compatible_printers_condition"] = ""
        if colours := request.get("colours"):
            filament["filament_colour"] = filament["filament_multi_colour"] = colours[:1]
            filament["filament_colour_type"] = ["1"]
        paths = {}
        for kind, preset in (("machine", machine), ("process", process), ("filament", filament)):
            paths[kind] = work / f"{kind}.json"
            self._write(paths[kind], preset)
        args = [
            *base,
            "--load-settings", f"{paths['machine']};{paths['process']}",
            "--load-filaments", str(paths["filament"]),
            "--curr-bed-type", project3mf.PLATES[request["plate"]],
            # Centre la pièce sur le plateau sans la faire pivoter.
            "--arrange", "1", "--allow-rotations=0",
        ]
        if request.get("orient"):
            args += ["--orient", "1"]
        return [*args, str(model)], process

    def _run(self, args: list[str], work: Path) -> None:
        # Le slicer a besoin d'un écran, même en ligne de commande.
        cmd = ["xvfb-run", "-a", str(self.settings.slicer_bin), *args]
        with (work / "slicer.log").open("wb") as log:
            proc = subprocess.Popen(
                cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "HOME": str(work)}, start_new_session=True,
            )
            try:
                code = proc.wait(timeout=self.settings.slice_timeout_s)
            except subprocess.TimeoutExpired:
                raise AppError(tr("Tranchage trop long, abandonné")) from None
            finally:
                # xvfb-run et le slicer partagent le groupe : rien ne reste derrière.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
        if code != 0:
            raise AppError(tr("Le slicer a échoué : {1}", self._reason(work / "out", code)))

    @staticmethod
    def _reason(out: Path, code: int | None = None) -> str:
        try:
            text = json.loads((out / "result.json").read_text(encoding="utf-8")).get("error_string")
        except (OSError, ValueError):
            text = None
        for told, meaning in REASONS.items():
            if text and told in text:
                return meaning
        return text or (tr("code {1}", code) if code is not None else tr("raison inconnue"))

    def _verify(self, expected: dict[str, Any], final: dict[str, str], slots: int) -> list[str]:
        """Compare le G-code à ce qui a été demandé.

        Une mauvaise machine bloque : ce G-code pourrait abîmer l'imprimante.
        """
        if final.get("printer_model") != self.settings.printer_model:
            raise AppError(tr("G-code produit pour {1}, refusé", final.get("printer_model")))
        # Avec un seul filament, le slicer retire la tour de purge : c'est normal.
        checked = VERIFIED if slots > 1 else [k for k in VERIFIED if k != "enable_prime_tower"]
        return [
            tr("{1} : {2} demandé, {3} dans le G-code", key, expected[key], final[key])
            for key in checked
            if isinstance(expected.get(key), str) and key in final and final[key] != expected[key]
        ]

    def _embed_preview(
        self, folder: Path, gcode: Path, info: dict[str, Any], model: Path, plate_index: int,
        filament: dict[str, Any], request: dict[str, Any],
    ) -> list[str]:
        """Le slicer n'écrit pas d'aperçu en ligne de commande, l'écran en attend un."""
        try:
            colour = request.get("colours") or filament.get("default_filament_colour") or []
            png = self._picture(info, model, plate_index, str(colour[0]) if colour and colour[0] else "", THUMBNAIL_SIZE)
            (folder / "thumbnail.png").write_bytes(png)
            thumbnail.embed(gcode, png)
        except Exception:  # un aperçu ne doit jamais faire échouer un tranchage
            LOG.exception("aperçu de %s", model)
            return [tr("Pas d'aperçu dans le G-code")]
        return []

    # ── Fichiers ────────────────────────────────────────────────────────────

    @staticmethod
    def _write(path: Path, data: dict[str, Any]) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def _load(root: Path, item_id: str, missing: str, name: str) -> dict[str, Any]:
        if ID_RE.fullmatch(item_id):
            try:
                return thaw(json.loads((root / item_id / name).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        raise AppError(missing, 404)

    def _update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            path = self.jobs / job_id / "job.json"
            if path.is_file():
                self._write(path, {**json.loads(path.read_text(encoding="utf-8")), **freeze(changes)})

    def _prune(self, root: Path) -> None:
        """Garde les plus récents, sans toucher à ce qui sert encore."""
        jobs = self.list_jobs()
        active = [j for j in jobs if j["state"] in ("queued", "running")]
        busy = {j["id"] for j in active} | {j["request"]["model_id"] for j in active} | self.originals.models()
        folders = sorted((p for p in root.iterdir() if p.is_dir() and p.name not in busy), key=lambda p: p.stat().st_mtime, reverse=True)
        for folder in folders[self.settings.keep_jobs:]:
            shutil.rmtree(folder, ignore_errors=True)


def weight(folder: Path) -> int:
    total = 0
    for path in folder.rglob("*"):
        try:
            total += path.stat().st_size if path.is_file() else 0
        except OSError:
            pass  # effacé entre-temps
    return total


# ── Lecture du G-code ───────────────────────────────────────────────────────

_CONFIG_LINE = re.compile(r"^; ([a-z0-9_]+) = (.*)$", re.M)


def _ends(path: Path) -> str:
    """Début et fin du fichier : le slicer y écrit tout ce qu'on cherche."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        head = handle.read(256 * 1024)
        handle.seek(max(len(head), size - 512 * 1024))
        return (head + b"\n" + handle.read()).decode("utf-8", "replace")


def read_config(path: Path) -> dict[str, str]:
    return {key: value.strip() for key, value in _CONFIG_LINE.findall(_ends(path))}


def _seconds(text: str) -> int:
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * units[u] for n, u in re.findall(r"(\d+)\s*([dhms])", text))


def read_stats(path: Path, slots: int) -> dict[str, Any]:
    text = _ends(path)

    def find(pattern: str) -> str | None:
        match = re.search(pattern, text, re.M)
        return match.group(1).strip() if match else None

    grams = [float(v) for v in (find(r"^; filament used \[g\] = (.+)$") or "").split(",") if v.strip()]
    return {
        "bytes": path.stat().st_size,
        "print_time_s": _seconds(find(r"^; estimated printing time \(normal mode\) = (.+)$") or ""),
        "filament_g": round(float(find(r"^; total filament used \[g\] = ([\d.]+)") or sum(grams)), 2),
        "filament_g_by_slot": (grams + [0.0] * slots)[:slots],
        "layers": int(find(r"^; total layer number: (\d+)") or 0),
        "filament_changes": int(find(r"^; total filament change = (\d+)") or 0),
    }


def read_leveling_area(path: Path) -> list[float] | None:
    """Zone que le G-code demande de mesurer : x min, y min, x max, y max."""
    match = re.search(
        r"^BED_MESH_CALIBRATE mesh_min=([\d.]+),([\d.]+) mesh_max=([\d.]+),([\d.]+)", _ends(path), re.M)
    return [float(v) for v in match.groups()] if match else None


def level_part_every_time(path: Path) -> bool:
    """Fait mesurer la zone de la pièce à chaque impression, sans le nivellement complet.

    Lu dans le code du firmware publié par Elegoo : avec FROM_SLICER=1, la mesure
    de la pièce et le rechargement de sa carte (G180 S8, après la ligne de purge)
    sont ignorés quand la case du nivellement complet est décochée. Sans cette
    mention, ils sont toujours exécutés.
    """
    measured = loaded = False
    lines = []
    with path.open("rb") as src:
        for line in src:
            if line.startswith(b"BED_MESH_CALIBRATE ") and b" FROM_SLICER=1" in line:
                line = line.replace(b" FROM_SLICER=1", b"")
                measured = True
            lines.append(line)
            if measured and line.split(b";")[0].split() == [b"G180", b"S8"]:
                lines.append(b"BED_MESH_PROFILE LOAD=ADAPTIVE\nM400\n")
                loaded = True
                break
            if line.startswith((b";LAYER_CHANGE", b";LAYER:0")):
                break
        # Une carte mesurée mais pas rechargée ne servirait à rien : on ne change alors rien.
        if not loaded:
            return False
        tmp = path.with_suffix(".tmp")
        with tmp.open("wb") as dst:
            dst.writelines(lines)
            shutil.copyfileobj(src, dst, 1024 * 1024)
    tmp.replace(path)
    return True


def forget_canvas(path: Path) -> bool:
    """Fait oublier à l'imprimante les bobines de la dernière impression.

    Elle garde leur table en mémoire. Au premier appel de filament (M6211), elle
    chercherait donc à reprendre une bobine du CANVAS débranché et s'arrêterait
    en erreur 1210. Son écran envoie la même commande avant une impression
    lancée sans le CANVAS.
    """
    tmp = path.with_suffix(".tmp")
    done = False
    with path.open("rb") as src, tmp.open("wb") as dst:
        for line in src:
            if line.startswith(b"M6211 "):
                dst.write(b"CANVAS_SET_COLOR_TABLE T= CHANNEL=\n" + line)
                done = True
                break
            dst.write(line)
        shutil.copyfileobj(src, dst, 1024 * 1024)
    if done:
        tmp.replace(path)
    else:
        tmp.unlink()
    return done


def read_tools(path: Path) -> list[int]:
    """Les filaments réellement utilisés, d'après les changements d'outil."""
    tools: set[int] = set()
    with path.open("rb") as handle:
        for line in handle:
            if line.startswith(b"T") and line[1:].strip().isdigit():
                tools.add(int(line[1:]))
    return sorted(tools) or [0]
