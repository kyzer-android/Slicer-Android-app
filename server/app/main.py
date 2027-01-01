"""API HTTP utilisée par la page de test et, ensuite, par l'appli Android."""

from __future__ import annotations

import base64
import binascii
import hmac
import inspect
import json
import logging
import shutil
import time
from collections.abc import AsyncIterator, Callable, Generator
from contextlib import asynccontextmanager
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, Path as Segment, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Receive, Scope, Send

from .alerts import Alerts
from .camera import BOUNDARY, Camera
from . import conversion
from .config import Settings
from .errors import AppError
from .favourites import Favourites
from .plug import Plug
from .presets import MAX_PRESET_BYTES, PresetStore
from .printer import DIRECT_TRAY, MAX_FILES, Printer
from .push import Push
from .slicer import JobStore, weight
from .shapes import Shapes
from .slicings import Slicings
from .store import Store
from .timelapse import Timelapse
from .trays import Trays
from .words import LANGUAGE, say, spoken_by, tr

STATIC = Path(__file__).parent / "static"
ANDROID = Path(__file__).parent / "android"
Plate = Literal["textured", "smooth"]
Family = Literal["PLA", "PETG", "ABS", "TPU"]
Firmness = Literal["soft", "normal", "firm"]
# « makerworld-2593518 » : le site et le numéro du modèle. Sert aussi de nom de fichier.
FavouriteId = Annotated[str, Segment(pattern=r"^[a-z]{1,20}-[A-Za-z0-9]{1,40}$")]
FolderId = Annotated[str, Segment(pattern=r"^[0-9a-f]{12}$")]


class Overrides(BaseModel):
    infill: int | None = None
    walls: int | None = None
    supports: bool | None = None


class Conversion(BaseModel):
    material: Family
    firmness: Firmness = "normal"  # pour le TPU
    # Corrigés à la main ; sinon, les valeurs conseillées.
    infill: int | None = Field(None, ge=0, le=100)
    walls: int | None = Field(None, ge=1, le=20)


class JobRequest(BaseModel):
    model_id: str
    # L'appli envoie les bobines, une par couleur ; la page de test, des profils.
    trays: list[int | None] | None = Field(None, min_length=1, max_length=16)
    filaments: list[str] | None = Field(None, min_length=1, max_length=16)
    plate: Plate
    process: str | None = None
    plate_index: int = Field(1, ge=1, le=100)
    orient: bool = False
    overrides: Overrides | None = None
    conversion: Conversion | None = None
    # Trancher pour plus tard, sans bobine : avec la matière du modèle, ou `material` s'il ne la dit pas.
    save: bool = False
    material: str | None = Field(None, max_length=20)


NEW_PRINT = tr("une impression a été lancée")  # ce qui annule une extinction en attente
# Lu par les applis jusqu'à la 1.113, qui cochaient le nivellement complet sur conseil du serveur.
NO_FULL_LEVELING = {"checked": False, "reason": None, "since": None}


class StartRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    slot_map: dict[int, int] = {}
    plate: Plate
    timelapse: bool = False
    level: bool = False  # après un refus : niveler toute la face, puis imprimer
    allow_material_mismatch: bool = False
    confirm: Literal[True]


class Launch(BaseModel):
    timelapse: bool = False
    level: bool = False  # après un refus : niveler toute la face, puis imprimer
    confirm: Literal[True]


class SettingsUpdate(BaseModel):
    printer_host: str | None = Field(None, max_length=253)
    printer_serial: str | None = Field(None, max_length=64)
    printer_access_code: str | None = Field(None, max_length=64)
    nozzle: str | None = None
    plug_host: str | None = Field(None, max_length=260)
    plug_user: str | None = Field(None, max_length=128)
    plug_password: str | None = Field(None, max_length=256)
    plug_id: str | None = Field(None, max_length=200)


class Device(BaseModel):
    token: str = Field(min_length=20, max_length=4096, pattern=r"^\S+$")


class Favourite(BaseModel):
    url: str = Field(max_length=1000, pattern=r"^https://\S+$")
    title: str = Field(min_length=1, max_length=300)
    image: str | None = Field(None, max_length=11_500_000)  # en base64, soit 8 Mo


class FolderName(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class FolderChoice(BaseModel):
    folder: str | None  # null : sorti de son dossier


class PresetChoice(BaseModel):
    preset: str | None = None


class Confirm(BaseModel):
    confirm: Literal[True]


class Switch(BaseModel):
    on: bool


class Power(BaseModel):
    on: bool
    force: bool = False  # imprimante muette : couper sans connaître la température


class Temperature(BaseModel):
    target: Literal["nozzle", "bed"]
    value: int


class Fan(BaseModel):
    fan: Literal["piece", "auxiliaire", "caisson"]
    percent: int = Field(ge=0, le=100)


class Speed(BaseModel):
    mode: Literal["silencieux", "normal", "sport", "extreme"]


class Home(BaseModel):
    axes: Literal["x", "y", "z", "xyz"] = "xyz"


class Filament(BaseModel):
    brand: Literal["ELEGOO", "Generic"]
    name: str = Field(min_length=1, max_length=40)
    colour: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class Move(BaseModel):
    axis: Literal["x", "y", "z"]
    distance: float = Field(ge=-50, le=50)


class FileNames(BaseModel):
    filenames: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(min_length=1, max_length=500)


class Url(BaseModel):
    url: str = Field(min_length=1, max_length=300)


class RelayResponse(StreamingResponse):
    """Referme sa source dès que le client part.

    Sans cela, le flux de la caméra resterait ouvert côté imprimante.
    """

    def __init__(self, source: Generator[bytes], media_type: str):
        super().__init__(source, media_type=media_type)
        self.source = source

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.source.close()


class UploadGuard:
    """Refuse un envoi sans jeton ou trop gros avant de l'écrire sur le disque.

    Écrit en ASGI brut : un middleware « http » de Starlette masquerait au flux
    de la caméra le départ du client.
    """

    def __init__(self, app: ASGIApp, authorise: Callable[[Request], None], limit_mb: int):
        self.app, self.authorise, self.limit_mb = app, authorise, limit_mb

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in ("POST", "PUT") and scope["path"].startswith("/api/"):
            try:
                self._check(Request(scope))
            except AppError as err:
                await JSONResponse({"error": say(err.message)}, err.status)(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def _check(self, request: Request) -> None:
        self.authorise(request)
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit():
            raise AppError(tr("Taille de l'envoi absente"), 411)
        if int(length) > (self.limit_mb + 1) * 1024**2:
            raise AppError(tr("Fichier trop gros ({1} Mo maximum)", self.limit_mb), 413)


class Listener:
    """Note la langue de l'appli qui fait la demande."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            LANGUAGE.set(spoken_by(Request(scope).headers.get("accept-language", "")))
        await self.app(scope, receive, send)


class SpokenRoute(APIRoute):
    """Traduit la réponse juste avant que FastAPI l'écrive.

    Reste dans ce fichier : FastAPI cherche les types des paramètres là où est
    définie la fonction qu'on lui donne.
    """

    def __init__(self, path: str, endpoint: Callable[..., Any], **options: Any):
        if inspect.iscoroutinefunction(endpoint):
            @wraps(endpoint)
            async def spoken(*args: Any, **kwargs: Any) -> Any:
                return say(await endpoint(*args, **kwargs))
        else:
            @wraps(endpoint)
            def spoken(*args: Any, **kwargs: Any) -> Any:
                return say(endpoint(*args, **kwargs))
        super().__init__(path, spoken, **options)


def packed(shape: bytes) -> Response:
    return Response(shape, media_type="application/octet-stream", headers={"Content-Encoding": "gzip"})


def create_app(settings: Settings) -> FastAPI:
    store = Store(settings)
    presets = PresetStore(settings.system_profiles, settings.data_dir / "profiles", store.current.machine)
    if not presets.compatible("process"):
        raise SystemExit(f"Aucun profil trouvé pour {store.current.machine} dans {settings.system_profiles}")
    jobs = JobStore(store, presets)
    shapes = Shapes(settings.data_dir)
    slicings = Slicings(settings.data_dir)
    printer = Printer(store)
    plug = Plug(store, printer)
    push = Push(store, settings.firebase_credentials)
    alerts = Alerts(printer, push.send)
    timelapse_maker = Timelapse(printer)

    def print_completed(filename: str) -> None:
        timelapse_maker.finished(filename)
        jobs.finished(filename)

    alerts.on_complete = print_completed
    plug.hold = lambda: timelapse_maker.pending
    camera = Camera(printer)
    trays = Trays(store, presets, printer)
    favourites = Favourites(settings.data_dir / "favourites")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        printer.start()
        plug.start()
        timelapse_maker.start()
        alerts.start()
        yield
        alerts.stop()
        timelapse_maker.stop()
        plug.stop()
        printer.stop()

    def authorise(request: Request) -> None:
        # Une balise <img> ne peut pas envoyer d'en-tête : le jeton passe alors
        # dans l'adresse, en lecture seulement.
        header = request.headers.get("authorization", "")
        given = header[7:] if header.lower().startswith("bearer ") else ""
        if not given and request.method == "GET":
            given = request.query_params.get("token", "")
        if not hmac.compare_digest(given.encode(), settings.api_token.encode()):
            raise AppError(tr("Jeton absent ou incorrect"), 401)

    app = FastAPI(title="Mon Elegoo", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    api = APIRouter(prefix="/api", dependencies=[Depends(authorise)], route_class=SpokenRoute)

    @app.exception_handler(AppError)
    async def on_error(_request: Request, err: AppError) -> JSONResponse:
        return JSONResponse({"error": say(err.message), **err.extra}, err.status)

    app.add_middleware(UploadGuard, authorise=authorise, limit_mb=settings.max_upload_mb)
    app.add_middleware(Listener)  # ajouté en dernier, donc le premier à voir la demande

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    # L'APK et son numéro de version sont mis dans l'image par GitHub Actions.
    # Sans jeton : l'appli doit pouvoir se mettre à jour, et la page l'installer.
    @app.get("/api/app/version")
    def app_version() -> dict[str, Any]:
        try:
            return {"available": True, **json.loads((ANDROID / "version.json").read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            return {"available": False}

    @app.get("/api/app/apk")
    def app_apk() -> FileResponse:
        path = ANDROID / "slicer.apk"
        if not path.is_file():
            raise AppError(tr("Cette version du serveur ne contient pas l'appli"), 404)
        return FileResponse(path, media_type="application/vnd.android.package-archive", filename="mon-elegoo.apk")

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    # ── Réglages ────────────────────────────────────────────────────────────

    @api.get("/settings")
    def get_settings() -> dict[str, Any]:
        return store.public()

    @api.put("/settings")
    def put_settings(body: SettingsUpdate) -> dict[str, Any]:
        store.update({k: v if k == "plug_password" else v.strip() for k, v in body.model_dump(exclude_none=True).items()})
        presets.machine = store.current.machine
        return store.public()

    @api.post("/settings/test")
    def test_settings() -> dict[str, Any]:
        """Attend le résultat de la connexion à l'imprimante."""
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            status = printer.status()
            if status["online"] or status["error"] != tr("Connexion en cours"):
                break
            time.sleep(0.3)
        return {k: status.get(k) for k in ("online", "error", "name", "serial", "firmware")}

    @api.post("/devices")
    def register_device(body: Device) -> dict[str, bool]:
        """Un téléphone à prévenir. Dit aussi si le serveur sait envoyer des notifications."""
        store.remember_device(body.token, LANGUAGE.get())
        return {"enabled": push.enabled}

    @api.get("/plugs")
    def plugs() -> dict[str, Any]:
        """Les prises vues par Zigbee2MQTT, pour choisir celle de l'imprimante."""
        return plug.choices()

    # ── Favoris ─────────────────────────────────────────────────────────────

    @api.get("/favourites")
    def list_favourites() -> list[dict[str, Any]]:
        return favourites.all()

    @api.put("/favourites/{key}")
    def add_favourite(key: FavouriteId, body: Favourite) -> list[dict[str, Any]]:
        try:
            picture = base64.b64decode(body.image, validate=True) if body.image else None
        except binascii.Error:
            raise AppError(tr("Image du favori illisible")) from None
        favourites.add(key, body.url, body.title, picture)
        return favourites.all()

    @api.delete("/favourites/{key}")
    def remove_favourite(key: FavouriteId) -> list[dict[str, Any]]:
        favourites.remove(key)
        return favourites.all()

    @api.get("/favourites/{key}/image")
    def favourite_picture(key: FavouriteId) -> FileResponse:
        return FileResponse(favourites.picture(key), media_type="image/jpeg")

    @api.put("/favourites/{key}/folder")
    def move_favourite(key: FavouriteId, body: FolderChoice) -> list[dict[str, Any]]:
        favourites.move(key, body.folder)
        return favourites.all()

    @api.get("/folders")
    def list_folders() -> list[dict[str, Any]]:
        return favourites.folders()

    @api.post("/folders")
    def add_folder(body: FolderName) -> dict[str, Any]:
        return {"id": favourites.add_folder(body.name), "folders": favourites.folders()}

    @api.put("/folders/{key}")
    def rename_folder(key: FolderId, body: FolderName) -> list[dict[str, Any]]:
        favourites.rename_folder(key, body.name)
        return favourites.folders()

    @api.delete("/folders/{key}")
    def remove_folder(key: FolderId) -> list[dict[str, Any]]:
        favourites.remove_folder(key)
        return favourites.folders()

    # ── Bobines ─────────────────────────────────────────────────────────────

    @api.get("/trays")
    def get_trays(follow: bool = False) -> dict[str, Any]:
        if follow:
            printer.follow_trays()
        live, found = trays.current()
        return {"live": live, "trays": found}

    @api.get("/filaments")
    def get_filaments() -> dict[str, Any]:
        return trays.catalogue()

    @api.put("/trays/{tray_id}/filament")
    def set_filament(tray_id: int, body: Filament) -> dict[str, Any]:
        return trays.set_filament(tray_id, body.brand, body.name, body.colour)

    @api.put("/trays/{tray_id}/preset")
    def choose_tray_preset(tray_id: int, body: PresetChoice) -> dict[str, Any]:
        return trays.choose_preset(tray_id, body.preset)

    @api.get("/models/{model_id}/trays")
    def model_trays(model_id: str) -> dict[str, Any]:
        live, found = trays.current()
        return {"live": live, "trays": found, "suggested": trays.suggest(jobs.model(model_id)[0]["filaments"])}

    @api.get("/models/{model_id}/conversion")
    def convert(
        model_id: str, material: Family, firmness: Firmness = "normal", plate: int = 1, process: str | None = None,
        orient: bool = False,
    ) -> dict[str, Any]:
        """Ce qui changera pour imprimer ce modèle dans cette matière, et les bobines qui conviennent."""
        plan = jobs.conversion(model_id, material, firmness, plate, process, orient)
        materials = conversion.FAMILIES[material]
        return {
            "material": material, "label": conversion.LABELS[material], "firmness": firmness, "materials": materials,
            "infill": plan.infill, "infill_before": plan.infill_before, "walls": plan.walls, "walls_before": plan.walls_before,
            "changes": plan.changes, "notes": plan.notes, "speeds_reset": plan.speeds_reset,
            "suggested": trays.suggest(jobs.model(model_id)[0]["filaments"], materials),
        }

    @api.get("/models/{model_id}/shape")
    def model_shape(model_id: str, plate: int = 1) -> Response:
        """La pièce en 3D, telle que l'appli sait la dessiner."""
        return packed(jobs.shape(model_id, plate))

    # ── Tranchage ───────────────────────────────────────────────────────────

    @api.get("/presets")
    def list_presets() -> dict[str, Any]:
        return {
            "machine": store.current.machine,
            "process": presets.compatible("process"),
            "filament": presets.compatible("filament"),
        }

    @api.post("/presets")
    def add_preset(kind: Annotated[str, Form()], file: Annotated[UploadFile, File()]) -> dict[str, str]:
        return {"name": presets.add_user(file.file.read(MAX_PRESET_BYTES + 1), kind)}

    @api.post("/models")
    def add_model(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        return jobs.add_model(file.filename or "", file.file)

    @api.get("/models/{model_id}/preview")
    def model_preview(model_id: str, plate: int = 1, colour: str = "") -> Response:
        return Response(jobs.model_preview(model_id, plate, colour), media_type="image/png")

    @api.get("/jobs")
    def list_jobs() -> list[dict[str, Any]]:
        return jobs.list_jobs()

    @api.post("/jobs", status_code=202)
    def create_job(body: JobRequest) -> dict[str, Any]:
        request = body.model_dump()
        request["overrides"] = body.overrides.model_dump(exclude_none=True) if body.overrides else None
        wanted = conversion.FAMILIES[body.conversion.material] if body.conversion else ()
        if body.save:
            info, _ = jobs.model(body.model_id)
            if info["kind"] == "3mf" and body.plate_index > info["plates"]:
                raise AppError(tr("Ce projet contient {1} plateau(x)", info["plates"]))
            used = info["used_filaments"][body.plate_index - 1] if info["kind"] == "3mf" else [0]
            planned = trays.planned(info["filaments"], used or [0], wanted, body.material or "")
            request["filaments"] = [t["preset"] for t in planned]
            request["colours"] = [t["colour"] for t in planned] if all(t["colour"] for t in planned) else None
            # Le TPU ne passe pas par le CANVAS : le slicer doit le savoir.
            request["trays"] = planned if planned[0]["tray_id"] == DIRECT_TRAY else None
        elif body.trays is not None:
            request["trays"] = trays.select(body.trays, wanted)
            request["filaments"] = [t["preset"] for t in request["trays"]]
            request["colours"] = [t["colour"] for t in request["trays"]]
        elif not body.filaments:
            raise AppError(tr("Choisis une bobine"))
        return jobs.create_job(request)

    @api.get("/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        return jobs.job(job_id)

    @api.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str) -> None:
        jobs.delete_job(job_id)

    @api.get("/jobs/{job_id}/thumbnail")
    def job_thumbnail(job_id: str) -> FileResponse:
        return FileResponse(jobs.thumbnail(job_id), media_type="image/png")

    @api.get("/jobs/{job_id}/gcode")
    def job_gcode(job_id: str) -> FileResponse:
        path, job = jobs.gcode(job_id)
        return FileResponse(path, media_type="text/x-gcode", filename=job["gcode_name"])

    def send(path: Path, job: dict[str, Any]) -> dict[str, Any]:
        """Envoie le G-code, et garde de quoi revoir la pièce et ses réglages sous ce nom."""
        reply = printer.upload(path, job["gcode_name"], job["stats"]["print_time_s"])
        shapes.keep(job["gcode_name"], jobs.light_shape(job["id"]))
        slicings.keep(job["gcode_name"], job.get("details"), job.get("finished") or job["created"])
        jobs.sent(job["id"])
        return reply

    @api.post("/jobs/{job_id}/upload")
    def upload_job(job_id: str) -> dict[str, Any]:
        """Range la pièce sur l'imprimante, sans la lancer."""
        return send(*jobs.gcode(job_id))

    @api.get("/jobs/{job_id}/launch")
    def prepare_launch(job_id: str) -> dict[str, Any]:
        """Ce que l'appli montre avant de lancer."""
        _, job = jobs.gcode(job_id)
        if not job["request"].get("trays"):
            raise AppError(tr("Ce tranchage vient de la page de test"), 409)
        return {"leveling": NO_FULL_LEVELING, "warnings": trays.check(job)}

    @api.post("/jobs/{job_id}/launch")
    def launch(job_id: str, body: Launch) -> dict[str, Any]:
        path, job = jobs.gcode(job_id)
        if not job["request"].get("trays"):
            raise AppError(tr("Ce tranchage vient de la page de test"), 409)
        trays.check(job)
        if any(tray["tray_id"] == DIRECT_TRAY for tray in job["request"]["trays"]):
            printer.check_direct()  # avant d'envoyer le fichier
        plug.cancel(NEW_PRINT)
        send(path, job)
        return printer.start_print(
            job["gcode_name"], {tool: job["request"]["trays"][tool]["tray_id"] for tool in job["tools"]},
            plate=job["request"]["plate"], timelapse=body.timelapse, level=body.level)

    # ── Imprimante ──────────────────────────────────────────────────────────

    @api.get("/printer/status")
    def printer_status() -> dict[str, Any]:
        return {**printer.status(), "plug": plug.status(), "last_plate": store.plate}

    @api.post("/printer/power", status_code=204)
    def power(body: Power) -> None:
        if body.on:
            plug.turn_on()
        else:
            plug.turn_off(body.force)

    @api.post("/printer/power/cancel", status_code=204)
    def cancel_power() -> None:
        plug.cancel()

    @api.post("/printer/print")
    def start(body: StartRequest) -> dict[str, Any]:
        plug.cancel(NEW_PRINT)
        return printer.start_print(
            body.filename, body.slot_map, plate=body.plate, timelapse=body.timelapse, level=body.level,
            allow_material_mismatch=body.allow_material_mismatch)

    @api.get("/printer/leveling")
    def leveling() -> dict[str, Any]:
        return NO_FULL_LEVELING

    @api.post("/printer/pause", status_code=204)
    def pause() -> None:
        printer.pause()

    @api.post("/printer/resume", status_code=204)
    def resume() -> None:
        printer.resume()

    @api.post("/printer/stop", status_code=204)
    def stop(_body: Confirm) -> None:
        printer.stop_print()

    @api.post("/printer/temperature", status_code=204)
    def temperature(body: Temperature) -> None:
        printer.set_temperature(body.target, body.value)

    @api.post("/printer/fan", status_code=204)
    def fan(body: Fan) -> None:
        printer.set_fan(body.fan, body.percent)

    @api.post("/printer/light", status_code=204)
    def light(body: Switch) -> None:
        printer.set_light(body.on)

    @api.post("/printer/speed", status_code=204)
    def speed(body: Speed) -> None:
        printer.set_speed(body.mode)

    @api.post("/printer/auto-refill", status_code=204)
    def auto_refill(body: Switch) -> None:
        printer.set_auto_refill(body.on)

    @api.post("/printer/home", status_code=204)
    def home(body: Home | None = None) -> None:
        printer.home(body.axes if body else "xyz")

    @api.post("/printer/unload", status_code=204)
    def unload() -> None:
        printer.unload()

    @api.post("/printer/move", status_code=204)
    def move(body: Move) -> None:
        printer.move(body.axis, body.distance)

    def forget(name: str) -> None:
        """Ce fichier n'est plus sur l'imprimante : rien n'en reste ici."""
        shapes.forget(name)
        slicings.forget(name)
        jobs.forget(name)

    @api.get("/printer/files")
    def files() -> list[dict[str, Any]]:
        # Relevés avant la liste : un fichier envoyé entre-temps n'est pas un fichier disparu.
        known, working = jobs.originals.older(60), printer.working
        found = printer.files()
        there = {f["filename"] for f in found}
        # Une liste vide peut venir d'une imprimante qui démarre à peine : on n'en conclut rien.
        if there and len(found) < MAX_FILES and not working and not printer.working:
            for name in known - there:  # supprimé depuis l'écran de l'imprimante
                forget(name)
        models, spaces = jobs.originals.models_by_name(), jobs.spaces()
        return [{
            **f, "slicing": slicings.get(f["filename"] or ""), "original": f["filename"] in models,
            "server_size": spaces.get(f["filename"], 0) + shapes.weight(f["filename"] or ""),
        } for f in found]

    @api.get("/printer/files/{name}/details")
    def file_details(name: str) -> dict[str, Any]:
        """Ce que le modèle d'origine dit de la pièce."""
        return jobs.details(name)

    @api.get("/printer/files/{name}/photos/{index}")
    def file_photo(name: str, index: int) -> Response:
        """Une photo mise par le créateur dans son 3MF."""
        return Response(jobs.photo(name, index), media_type="image/jpeg")

    @api.get("/printer/files/{name}/model")
    def file_model(name: str) -> dict[str, Any]:
        """Le modèle d'origine, pour retrancher la pièce."""
        info, plate_index = jobs.original(name)
        return {"model": info, "plate_index": plate_index}

    @api.post("/printer/files/delete")
    def delete_files(body: FileNames) -> dict[str, Any]:
        names = list(dict.fromkeys(body.filenames))
        kept = printer.delete_files(names)
        for name in names:
            if name not in kept:
                forget(name)
        return {"kept": kept}

    @api.get("/storage")
    def storage() -> dict[str, Any]:
        """La place prise sur l'imprimante et sur le serveur, en octets."""
        on_printer = None
        try:
            on_printer = printer.disk() or {"used": sum(f["size"] or 0 for f in printer.files()), "total": None}
        except AppError:
            pass  # éteinte
        return {"printer": on_printer, "server": {"used": weight(settings.data_dir), "free": shutil.disk_usage(settings.data_dir).free}}

    @api.get("/printer/files/{name}/thumbnail")
    def file_thumbnail(name: str) -> Response:
        try:
            data = base64.b64decode(printer.file_thumbnail(name))
        except binascii.Error:
            raise AppError(tr("Aperçu illisible"), 502) from None
        return Response(data, media_type="image/png")

    @api.get("/printer/files/{name}/gcode")
    def file_gcode(name: str) -> RelayResponse:
        return RelayResponse(printer.gcode(name), media_type="text/x-gcode")

    @api.get("/printer/files/{name}/shape")
    def file_shape(name: str) -> Response:
        """La pièce complète tant que son modèle est là, sinon sa version légère."""
        found = jobs.original_shape(name) or shapes.get(name)
        if found is None:
            raise AppError(tr("Pas de vue 3D pour cette pièce : elle a été tranchée avant cette version, ou ailleurs que dans l'appli."), 404)
        return packed(found)

    @api.delete("/printer/files/{name}", status_code=204)
    def delete_file(name: str) -> None:
        printer.delete_file(name)
        forget(name)

    @api.get("/printer/history")
    def history() -> list[dict[str, Any]]:
        return printer.history()

    @api.post("/printer/timelapse/render", status_code=204)
    def render_timelapse(body: Url) -> None:
        printer.render_timelapse(body.url)

    @api.get("/printer/timelapse")
    def timelapse(url: str) -> RelayResponse:
        return RelayResponse(printer.timelapse(url), media_type="video/mp4")

    # ── Caméra ──────────────────────────────────────────────────────────────

    @api.get("/camera/stream")
    def camera_stream() -> RelayResponse:
        return RelayResponse(camera.stream(), media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}")

    @api.get("/camera/snapshot")
    def camera_snapshot() -> Response:
        return Response(camera.snapshot(), media_type="image/jpeg")

    app.include_router(api)
    app.state.printer = printer
    app.state.plug = plug
    app.state.push = push
    app.state.alerts = alerts
    app.state.store = store
    app.state.jobs = jobs
    app.state.trays = trays
    app.state.shapes = shapes
    app.state.slicings = slicings
    return app


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Le journal d'accès contiendrait le jeton des adresses d'images.
    uvicorn.run(create_app(Settings.from_env()), host="0.0.0.0", port=8000, access_log=False)


if __name__ == "__main__":
    main()
