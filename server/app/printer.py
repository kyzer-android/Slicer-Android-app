"""Connexion permanente à la Centauri Carbon 2.

- MQTT (port 1883) : l'imprimante héberge le broker. Un client s'enregistre,
  envoie {"id", "method", "params"} et reçoit la réponse portant le même id.
  Elle pousse aussi des états partiels (6000), à fusionner avec le dernier
  état complet (1002).
- HTTP (port 80) : dépôt du G-code et récupération des timelapses.

L'imprimante n'accepte qu'environ quatre clients MQTT : le serveur garde une
seule connexion, partagée par tous les téléphones.

Protocole établi d'après danielcherubini/elegoo-homeassistant et
nict41/nict41-s-HA-Apps (MIT, voir THIRD_PARTY_NOTICES.md).
"""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import random
import re
import socket
import threading
import time
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import paho.mqtt.client as mqtt

from .config import Settings
from . import codes
from .errors import AppError
from .filaments import Material
from .store import Store
from .words import joined, lowered, said, tr

LOG = logging.getLogger("printer")

ATTRIBUTES, STATUS = 1001, 1002
START, PAUSE, STOP, RESUME = 1020, 1021, 1022, 1023
HOME, MOVE, TEMPERATURE, LIGHT, FAN, SPEED = 1026, 1027, 1028, 1029, 1030, 1031
HISTORY, VIDEO = 1036, 1042
FILES, FILE_THUMBNAIL, FILE_DETAIL, FILE_DELETE, DISK = 1044, 1045, 1046, 1047, 1048
MAX_FILES = 200  # lus en une fois
UNLOAD, SET_FILAMENT = 2002, 2003
AUTO_REFILL, CANVAS = 2004, 2005
RENDER_TIMELAPSE = 1051
EVENT_STATUS = 6000

IDLE, PRINTING, RENDERING = 1, 2, 12
STATES = {
    0: tr("Initialisation"), 1: tr("Prête"), 2: tr("Impression"), 3: tr("Chargement du filament"),
    4: tr("Déchargement du filament"), 5: tr("Nivellement"), 6: tr("Calibration des températures"),
    7: tr("Calibration des vibrations"), 8: tr("Autotest"), 9: tr("Mise à jour"), 10: tr("Retour à l'origine"),
    11: tr("Réception d'un fichier"), 12: tr("Création du timelapse"), 13: tr("Chargement du filament"),
    14: tr("Arrêt d'urgence"), 15: tr("Reprise après coupure"),
}
STEPS = {
    1045: tr("Chauffe de la buse"), 1096: tr("Chauffe de la buse"), 1405: tr("Chauffe du plateau"),
    1150: tr("Chargement du filament"), 1151: tr("Chauffe de la buse"), 1152: tr("Vérification du filament"),
    1153: tr("Coupe du filament"), 1154: tr("Retrait du filament"), 1155: tr("Arrivée du nouveau filament"),
    1156: tr("Purge"), 1157: tr("Filament chargé"), 1158: tr("Échec du chargement du filament"),
    1160: tr("Déchargement du filament"), 1161: tr("Chauffe de la buse"), 1162: tr("Vérification du filament"),
    1163: tr("Coupe du filament"), 1164: tr("Retrait du filament"), 1165: tr("Filament déchargé"),
    1166: tr("Échec du déchargement"), 1906: tr("Chauffe du plateau"), 2075: tr("Impression"), 2077: tr("Terminée"), 2401: tr("Reprise"),
    2402: tr("Reprise"), 2501: tr("Mise en pause"), 2502: tr("En pause"), 2505: tr("En pause : bobine vide"),
    2503: tr("Arrêt en cours"), 2504: tr("Arrêtée"), 2801: tr("Retour à l'origine"),
    2802: tr("Retour à l'origine"), 2901: tr("Nivellement"), 2902: tr("Nivellement"),
}
PAUSED_STEPS = (2502, 2505)
STOPPING_STEPS = (2503, 2504)
LEVELING, LEVELING_STEPS = 5, (2901, 2902)
# Pendant une impression, ces étapes du CANVAS sont celles d'un changement de couleur.
CHANGE_STEPS = {*range(1150, 1158), *range(1160, 1166)}
# Images prises mais vidéo pas encore créée, vidéo prête, création échouée.
TIMELAPSE_STATES = {0: "none", 1: "to_render", 2: "ready", 3: "failed"}
SPEED_MODES = {"silencieux": 0, "normal": 1, "sport": 2, "extreme": 3}
FANS = {"piece": "fan", "auxiliaire": "aux_fan", "caisson": "box_fan"}
TEMPERATURE_LIMITS = {"nozzle": ("extruder", 320), "bed": ("heater_bed", 110)}
LAYOUTS = {"textured": "A", "smooth": "B"}
DIRECT_TRAY = 99  # la bobine qui alimente la tête sans passer par le CANVAS
LOADED = (1, 2)  # 1 : filament présent, 2 : bobine active

CHUNK = 1024 * 1024
REPLY_TIMEOUT = 10
REFUSAL_TIMEOUT = 3
FOLLOW_PAUSE = 1
JOURNAL_TIME = 15
JOURNAL_LINE = 1500
# Mesures qui changent sans arrêt : sans intérêt dans le journal.
NOISE = ("extruder", "heater_bed", "ztemperature_sensor", "chamber", "fans", "gcode_move", "gcode_move_inf", "toolhead", "tool_head")
HEARTBEAT = 10
FULL_REFRESH = 300
CANVAS_REFRESH = 30
MAX_GAPS = 5
DISCOVERY_PORT = 52700
VIDEO_RELEASE_TRIES = 5


def _merge(base: dict[str, Any], update: dict[str, Any]) -> None:
    for key, value in update.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value


def _step(state: Any, step: Any, layer: Any) -> str:
    """L'étape en cours. Avant la première couche, le filament est chargé, pas encore changé."""
    text = STEPS.get(step, "")
    if state == PRINTING and layer and step in CHANGE_STEPS:
        return tr("Changement de couleur : {1}", lowered(text))
    return text


class Printer:
    def __init__(self, store: Store):
        self.store = store
        store.on_printer_change = self.reconnect
        self.stop_asked = False  # depuis la dernière impression commencée
        self._stop_waiting = False  # demandé, mais la machine finit d'abord ce qu'elle fait
        self.on_status: Callable[[], None] = lambda: None  # après chaque nouvelle de l'imprimante
        self.serial = ""
        self.error = tr("Connexion en cours")
        self._status: dict[str, Any] = {}
        self._attributes: dict[str, Any] = {}
        self._canvas: dict[str, Any] = {}
        # Connus par fichier : l'imprimante ne les redonne pas dans son état.
        self._layers: dict[str, int] = {}
        self._estimates: dict[str, int] = {}
        self._lock = threading.RLock()
        self._pending: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._next_id = 0
        self._last_event: int | None = None
        self._gaps = 0
        self._canvas_read = 0.0
        self._retry_max = 60
        self._journal_until = 0.0
        self._journal_step: tuple[Any, Any] = (None, None)
        self._refresh = threading.Event()
        self._client: mqtt.Client | None = None
        self._client_id = ""
        self._registered = threading.Event()
        self._registration_error = ""
        self._lost = threading.Event()
        self._stop = threading.Event()
        self._wake = threading.Event()
        # Un seul envoi ou lancement à la fois, quel que soit le téléphone.
        self._operation = threading.Lock()
        self._disk_noted = False
        self._thread: threading.Thread | None = None

    # ── Connexion ───────────────────────────────────────────────────────────

    @property
    def settings(self) -> Settings:
        return self.store.current

    @property
    def host(self) -> str:
        return self.settings.printer_host

    @property
    def online(self) -> bool:
        return self._registered.is_set() and not self._lost.is_set()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="printer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.reconnect()
        if self._thread:
            self._thread.join(timeout=10)

    def reconnect(self) -> None:
        """Repart de zéro, par exemple après un changement d'adresse."""
        self.error = tr("Connexion en cours")
        self._wake.set()
        self._lost.set()
        self._refresh.set()

    def expect(self, on: bool) -> None:
        """La prise vient de changer. Pendant un démarrage, on réessaie souvent au lieu d'espacer."""
        self._retry_max = 10 if on else 60
        if on != self.online:
            self.reconnect()

    def _run(self) -> None:
        delay = 5
        while not self._stop.is_set():
            self._wake.clear()
            if not self.host:
                self.error = tr("L'adresse de l'imprimante n'est pas réglée")
                self._wake.wait()
                continue
            try:
                self._session()
            except (AppError, OSError, ValueError) as err:
                if self._wake.is_set():
                    delay = 0  # réglages modifiés : on repart tout de suite
                elif not self.error:  # la connexion avait abouti : on repart vite
                    delay = 5
                if delay:
                    self.error = said(err)
                    LOG.warning("imprimante : %s", err)
            finally:
                self._close()
            self._wake.wait(delay)
            delay = min(max(delay, 5) * 2, self._retry_max) if delay else 5

    def _session(self) -> None:
        """Une connexion, de l'enregistrement jusqu'à sa perte."""
        self.serial = self.settings.printer_serial or self._discover_serial()
        self._client_id = f"1_PC_{random.randint(1000, 9999)}"
        self._registered.clear()
        self._lost.clear()
        if self._wake.is_set():
            raise AppError(tr("Réglages modifiés"), 503)
        self._registration_error = ""
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=self._client_id,
            protocol=mqtt.MQTTv311, reconnect_on_failure=False,
        )
        client.username_pw_set("elegoo", self.settings.printer_access_code)
        client.on_connect = self._on_connect
        client.on_disconnect = lambda *_: self._lost.set()
        client.on_message = self._on_message
        client.on_subscribe = self._on_subscribe
        self._client = client
        try:
            client.connect(self.host, self.settings.mqtt_port, keepalive=60)
        except OSError as err:
            raise AppError(tr("Imprimante injoignable ({1}) : {2}", self.host, err), 504) from None
        client.loop_start()
        deadline = time.monotonic() + REPLY_TIMEOUT
        while not self._registered.wait(0.1):
            if self._registration_error or self._lost.is_set():
                raise AppError(self._registration_error or tr("Connexion refusée par l'imprimante"), 502)
            if time.monotonic() > deadline:
                raise AppError(tr("L'imprimante ne répond pas (mode « LAN Only » activé ?)"), 504)
        self._attributes = self.request(ATTRIBUTES)
        self._full_refresh()
        self.error = ""
        LOG.info("imprimante connectée")
        self._keep_alive()
        if not self._stop.is_set():
            raise AppError(tr("Connexion à l'imprimante perdue"), 504)

    def _keep_alive(self) -> None:
        now = time.monotonic()
        next_ping, next_full, next_canvas = now, now + FULL_REFRESH, now + CANVAS_REFRESH
        while not self._lost.is_set():
            now = time.monotonic()
            if now >= next_ping:
                self._publish("api_request", {"type": "PING"})
                next_ping = now + HEARTBEAT
            if self._refresh.is_set() or now >= next_full:
                self._refresh.clear()
                self._full_refresh()
                next_full = now + FULL_REFRESH
                next_canvas = now + CANVAS_REFRESH
            elif now >= next_canvas:
                self._read_canvas()
                next_canvas = now + CANVAS_REFRESH
            self._refresh.wait(1)

    def _full_refresh(self) -> None:
        status = self.request(STATUS)
        canvas = self.request(CANVAS, check=False).get("canvas_info") or {}
        with self._lock:
            self._status = status
            self._canvas = canvas
            self._gaps = 0
            self._note_step()
        self.store.remember_trays(_trays(canvas))
        self.on_status()
        # Impression lancée ailleurs, ou serveur redémarré entre-temps.
        filename = (status.get("print_status") or {}).get("filename")
        if filename and filename not in self._estimates:
            try:
                self._detail(filename)
            except AppError:
                pass  # un détail d'affichage ne doit pas couper la connexion
            self._estimates.setdefault(filename, 0)

    def _close(self) -> None:
        client, self._client = self._client, None
        self._registered.clear()
        if client:
            client.disconnect()  # libère une des quatre places de l'imprimante
            client.loop_stop()
        with self._lock:
            pending, self._pending = self._pending, {}
        for event, _ in pending.values():
            event.set()

    def _discover_serial(self) -> str:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(3)
            for _ in range(2):
                sock.sendto(b'{"id": 0, "method": 7000}', (self.host, DISCOVERY_PORT))
                try:
                    reply = json.loads(sock.recv(65536))
                    serial = str(reply["result"]["sn"])
                except (TimeoutError, ValueError, KeyError, TypeError):
                    continue
                if re.fullmatch(r"[A-Za-z0-9_-]{4,64}", serial):
                    return serial
        raise AppError(tr("Imprimante introuvable à cette adresse. Vérifie l'IP, ou saisis son numéro de série."), 504)

    # ── MQTT ────────────────────────────────────────────────────────────────

    def _on_connect(self, client: mqtt.Client, _data: Any, _flags: Any, reason: Any, _props: Any) -> None:
        if reason.is_failure:
            self._registration_error = tr("Connexion refusée par l'imprimante, vérifie le code d'accès ({1})", reason)
            return
        base = f"elegoo/{self.serial}"
        client.subscribe([
            (f"{base}/{self._client_id}_req/register_response", 0),
            (f"{base}/{self._client_id}/api_response", 0),
            (f"{base}/api_status", 0),
        ])

    def _on_subscribe(self, client: mqtt.Client, *_: Any) -> None:
        client.publish(f"elegoo/{self.serial}/api_register", json.dumps(
            {"client_id": self._client_id, "request_id": f"{self._client_id}_req"}))

    def _on_message(self, _client: mqtt.Client, _data: Any, message: mqtt.MQTTMessage) -> None:
        try:
            payload = json.loads(message.payload)
        except ValueError:
            return
        if not isinstance(payload, dict):
            return
        if message.topic.endswith("/register_response"):
            error = str(payload.get("error", ""))
            if error in ("ok", "already registered"):
                self._registered.set()
            elif "too many" in error:
                self._registration_error = (
                    tr("Trop d'applications sont connectées à l'imprimante. Ferme-en une et patiente une minute."))
            else:
                self._registration_error = tr("Enregistrement refusé par l'imprimante : {1}", error)
        elif payload.get("method") == EVENT_STATUS:
            self._on_status(payload)
        else:
            with self._lock:
                waiting = self._pending.pop(payload.get("id"), None)  # type: ignore[arg-type]
            if waiting:
                waiting[1].update(payload)
                waiting[0].set()
            else:
                self._note("message inconnu", {k: payload.get(k) for k in ("id", "method", "params", "result")})

    def _on_status(self, payload: dict[str, Any]) -> None:
        update = payload.get("result")
        if not isinstance(update, dict):
            return
        if told := {k: v for k, v in update.items() if k not in NOISE}:
            self._note("état", told)
        with self._lock:
            _merge(self._status, update)
            self._note_step()
            event = payload.get("id")
            if isinstance(event, int):
                if self._last_event is not None and event != self._last_event + 1:
                    self._gaps += 1
                self._last_event = event
            if self._gaps >= MAX_GAPS:
                self._gaps = 0
                self._refresh.set()
        self.on_status()

    def _publish(self, topic: str, payload: dict[str, Any]) -> None:
        client = self._client
        if client is None:
            raise AppError(self.error or tr("Imprimante hors ligne"), 503)
        client.publish(f"elegoo/{self.serial}/{self._client_id}/{topic}", json.dumps(payload))

    def request(
        self, method: int, params: dict[str, Any] | None = None, *, wait: bool = True, check: bool = True,
        slow: bool = False,
    ) -> dict[str, Any]:
        """Envoie une commande et renvoie son résultat.

        Une commande lente ne répond qu'une fois finie, parfois après plusieurs
        minutes, mais un refus arrive tout de suite : sans réponse, elle a démarré.
        """
        if not self.online:
            raise AppError(self.error or tr("Imprimante hors ligne"), 503)
        event, reply = threading.Event(), {}
        with self._lock:
            self._next_id += 1
            rid = self._next_id
            if wait:
                self._pending[rid] = (event, reply)
        try:
            self._publish("api_request", {"id": rid, "method": method, "params": params or {}})
            if not wait:
                return {}
            if not event.wait(REFUSAL_TIMEOUT if slow else REPLY_TIMEOUT):
                if slow:
                    return {}
                raise AppError(tr("L'imprimante n'a pas répondu"), 504)
        finally:
            with self._lock:
                self._pending.pop(rid, None)
        if not reply:
            raise AppError(tr("Connexion à l'imprimante perdue"), 504)
        result = reply.get("result")
        result = result if isinstance(result, dict) else {}
        code = result.get("error_code", 0)
        if check and code:
            raise codes.Refused(code)
        return result

    # ── État ────────────────────────────────────────────────────────────────

    def status(self) -> dict[str, Any]:
        """L'état affiché par l'appli. Ne contacte pas l'imprimante."""
        if not self.online or not self._status:
            return {"online": False, "error": self.error}
        with self._lock:
            raw = json.loads(json.dumps(self._status))
            canvas = json.loads(json.dumps(self._canvas))
        machine = raw.get("machine_status") or {}
        job = raw.get("print_status") or {}
        move = raw.get("gcode_move_inf") or raw.get("gcode_move") or {}
        head = raw.get("toolhead") or raw.get("tool_head") or {}
        chamber = raw.get("ztemperature_sensor") or raw.get("chamber") or {}
        fans = raw.get("fans") or {}
        code, step = machine.get("status"), machine.get("sub_status")
        filename = job.get("filename") or ""
        stopping = ""
        if self._stop_waiting and code not in (IDLE, RENDERING):
            stopping = (
                tr("L'imprimante s'arrêtera à la fin du nivellement.") if code == LEVELING or step in LEVELING_STEPS
                else tr("L'imprimante s'arrêtera après l'étape en cours."))
        return {
            "online": True,
            "serial": self.serial,
            "name": self._attributes.get("hostname") or self._attributes.get("machine_model"),
            "firmware": (self._attributes.get("software_version") or {}).get("ota_version"),
            "state": STATES.get(code, tr("État inconnu ({1})", code)),
            "step": tr("Arrêt demandé") if stopping else _step(code, step, job.get("current_layer")),
            "stopping": stopping,
            "step_code": step,
            "idle": code == IDLE,
            "printing": code == PRINTING,
            "rendering": code == RENDERING,
            "paused": code == PRINTING and step in PAUSED_STEPS,
            "faults": codes.faults(machine.get("exception_status")),
            "job": {
                "filename": filename,
                "progress": job.get("progress", machine.get("progress")),
                "layer": job.get("current_layer"),
                "layers": job.get("total_layer") or self._layers.get(filename),
                "elapsed_s": job.get("print_duration"),
                "remaining_s": self._remaining(job, machine),
            } if filename else None,
            "nozzle": _heater(raw.get("extruder")),
            "filament": _detected(raw.get("extruder")),
            "bed": _heater(raw.get("heater_bed")),
            "chamber": chamber.get("temperature"),
            "fans": {name: _percent((fans.get(key) or {}).get("speed")) for name, key in FANS.items()},
            "light": bool((raw.get("led") or {}).get("status")),
            "speed_mode": next((n for n, m in SPEED_MODES.items() if m == move.get("speed_mode")), None),
            "position": {axis: move.get(axis) for axis in "xyz"},
            "homed": head.get("homed_axes", ""),
            "auto_refill": bool(canvas.get("auto_refill")),
            "trays": _trays(canvas),
            "canvas": _connected(canvas),
        }

    def _remaining(self, job: dict[str, Any], machine: dict[str, Any]) -> int | None:
        """Temps restant.

        L'imprimante annonce 0 tant qu'elle chauffe : on donne alors la durée
        prévue par le slicer, ou rien si elle est inconnue.
        """
        remaining = job.get("remaining_time_sec")
        started = job.get("progress", machine.get("progress")) or job.get("current_layer")
        if remaining or started:
            return remaining
        return self._estimates.get(job.get("filename") or "") or None

    def fresh(self) -> dict[str, Any]:
        """État relu sur l'imprimante, avant une action qui compte."""
        self._full_refresh()
        return self.status()

    def _require_idle(self) -> dict[str, Any]:
        status = self.fresh()
        if not status.get("idle"):
            raise AppError(tr("L'imprimante n'est pas prête : {1}", status.get("step") or status.get("state")), 409)
        return status

    # ── Impression ──────────────────────────────────────────────────────────

    def upload(self, path: Path, name: str, duration_s: int = 0) -> dict[str, Any]:
        """Dépose un G-code, en une seule connexion HTTP.

        L'imprimante refuse une nouvelle connexion par morceau, et réessayer un
        morceau abîme le fichier : au moindre refus on abandonne.
        """
        with self.exclusive():
            self._require_idle()
            total = path.stat().st_size
            digest = hashlib.md5(usedforsecurity=False)
            with path.open("rb") as handle:
                while chunk := handle.read(CHUNK):
                    digest.update(chunk)
            conn = http.client.HTTPConnection(self.host, self.settings.http_port, timeout=30)
            try:
                with path.open("rb") as handle:
                    start = 0
                    while chunk := handle.read(CHUNK):
                        self._send_chunk(conn, chunk, start, total, name, digest.hexdigest())
                        start += len(chunk)
            finally:
                conn.close()
            self._estimates[name] = duration_s
            detail = self._detail(name)
            if detail.get("size") not in (None, total):
                raise AppError(tr("L'imprimante n'a pas reçu le fichier en entier"), 502)
            return {"filename": name, "bytes": total}

    def _send_chunk(
        self, conn: http.client.HTTPConnection, chunk: bytes, start: int, total: int, name: str, md5: str,
    ) -> None:
        try:
            conn.request("PUT", "/upload", body=chunk, headers={
                "Content-Type": "application/octet-stream",
                "Content-Range": f"bytes {start}-{start + len(chunk) - 1}/{total}",
                "X-File-Name": name,
                "X-File-MD5": md5,
                "X-Token": self.settings.printer_access_code,
                "Accept": "application/json",
                "Connection": "keep-alive",
            })
            response = conn.getresponse()
            body = response.read()
        except (OSError, http.client.HTTPException) as err:
            raise AppError(tr("Envoi interrompu : {1}", err), 504) from None
        try:
            code = json.loads(body).get("error_code", 0) if body.strip().startswith(b"{") else 0
        except ValueError:
            code = 0
        if response.status != 200 or code:
            raise codes.Refused(code) if code else AppError(tr("Envoi refusé par l'imprimante (HTTP {1})", response.status), 502)

    def _detail(self, name: str) -> dict[str, Any]:
        try:
            detail = self.request(FILE_DETAIL, {"storage_media": "local", "filename": name})
        except AppError as err:
            if err.status == 502:
                raise AppError(tr("Fichier absent de l'imprimante : {1}", name), 404) from None
            raise
        layers = detail.get("TotalLayers") or detail.get("layer") or detail.get("total_layer")
        if isinstance(layers, int):
            self._layers[name] = layers
        duration = detail.get("print_time")
        if isinstance(duration, (int, float)) and duration > 0:
            self._estimates[name] = int(duration)
        return detail

    def start_print(
        self, name: str, slot_map: dict[int, int], *, plate: str, timelapse: bool, level: bool = False,
        allow_material_mismatch: bool = False,
    ) -> dict[str, Any]:
        """Lance un fichier déjà présent, après avoir vérifié qu'il peut l'être.

        L'imprimante accepte sans broncher une association incomplète et
        imprime alors avec la première bobine : tout est donc contrôlé ici.

        `level` fait d'abord niveler toute la face posée. L'imprimante l'exige une
        fois par face : sans carte enregistrée, elle refuse de démarrer.
        """
        with self.exclusive():
            status = self._require_idle()
            detail = self._detail(name)
            tools = {int(c.get("t", 0)): str(c.get("name") or "") for c in detail.get("color_map") or []}
            tools = tools or {0: ""}
            trays = {t["tray_id"]: t for t in status["trays"]}
            direct = DIRECT_TRAY in slot_map.values()
            if direct or any(material.upper().startswith("TPU") for material in tools.values()):
                self._check_direct(status, tools)
            if not trays and len(tools) > 1:
                raise AppError(tr("Ce fichier a plusieurs couleurs, mais aucune bobine n'est détectée"), 409)
            if trays:
                self._check_trays(tools, slot_map, trays, allow_material_mismatch)
            config: dict[str, Any] = {
                "slot_map": [
                    {"t": tool, "canvas_id": trays[slot_map[tool]]["canvas_id"], "tray_id": slot_map[tool]}
                    for tool in sorted(tools)
                ] if trays else [],
                "print_layout": LAYOUTS[plate],
                # Toujours envoyés : l'imprimante garde sinon la dernière valeur reçue.
                # Le nivellement de tout le plateau : le G-code mesure déjà la zone de la pièce.
                "printer_check": False,
                "bedlevel_force": level,
                "delay_video": timelapse,
            }
            self._stop_waiting = False
            try:
                self.request(START, {"storage_media": "local", "filename": name, "config": config})
            except codes.Refused as err:
                raise codes.LevelingNeeded(plate) if err.code == codes.NO_BED_MESH else err from None
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                time.sleep(1)
                if not self.fresh().get("idle"):
                    self.store.remember_plate(plate)
                    return {"started": True, "filename": name}
            found = self.status().get("faults") or []
            if any(fault["code"] == codes.NO_BED_MESH for fault in found):
                raise codes.LevelingNeeded(plate)
            reason = joined([tr("{1} (code {2})", f["message"], f["code"]) for f in found]) if found else tr("Vérifie son écran.")
            raise AppError(tr("Commande acceptée, mais l'imprimante n'a pas démarré. {1}", reason), 504)

    def check_direct(self) -> None:
        """Refuse d'envoyer une pièce en TPU tant que l'imprimante voit le CANVAS."""
        with self.exclusive():
            self._check_direct(self._require_idle(), {0: "TPU"})

    @staticmethod
    def _check_direct(status: dict[str, Any], tools: dict[int, str]) -> None:
        """Le TPU ne passe pas par le CANVAS.

        Relié, celui-ci serait appelé au départ : l'imprimante couperait le TPU
        pour charger une autre bobine.
        """
        if status["canvas"]:
            raise AppError(
                tr("Le CANVAS est encore branché. Éteins l'imprimante, débranche son câble, puis rallume-la."), 409)
        if status["filament"] is False:
            raise AppError(tr("Aucun filament dans la tête. Charge le TPU depuis l'écran de l'imprimante."), 409)
        if len(tools) > 1:
            raise AppError(tr("Ce fichier a plusieurs couleurs : sans le CANVAS, il ne peut pas s'imprimer."), 409)

    @staticmethod
    def _check_trays(
        tools: dict[int, str], slot_map: dict[int, int], trays: dict[int, dict[str, Any]], allow_mismatch: bool,
    ) -> None:
        for tool, material in sorted(tools.items()):
            if tool not in slot_map:
                raise AppError(tr("Aucune bobine choisie pour la couleur {1}", tool + 1))
            tray = trays.get(slot_map[tool])
            if tray is None:
                raise AppError(tr("La bobine {1} n'existe pas", slot_map[tool] + 1))
            if not tray["loaded"]:
                raise AppError(tr("L'emplacement {1} est vide", tray["label"]), 409)
            if material and tray["material"] and material.upper() != tray["material"].upper() and not allow_mismatch:
                raise AppError(
                    tr("La couleur {1} est tranchée pour du {2}, mais {3} contient du {4}", tool + 1, material, tray["label"], tray["material"]), 409)

    def exclusive(self) -> _Exclusive:
        return _Exclusive(self._operation)

    def pause(self) -> None:
        status = self.fresh()
        if not status.get("printing") or status.get("paused"):
            raise AppError(tr("Aucune impression à mettre en pause"), 409)
        self.request(PAUSE)

    def resume(self) -> None:
        if not self.fresh().get("paused"):
            raise AppError(tr("Aucune impression en pause"), 409)
        # La réponse n'arrive qu'une fois l'impression repartie (environ 2 min).
        self.request(RESUME, wait=False)

    def stop_print(self) -> None:
        """Demande l'arrêt.

        Envoyé sans contrôle préalable : il doit passer au plus vite. La machine
        coupe la chauffe, mais ne s'arrête et ne répond qu'une fois finie la
        commande en cours, comme un nivellement (gcode.cpp, run_script).
        """
        self.stop_asked = self._stop_waiting = True
        try:
            self.request(STOP, slow=True)
        except AppError:
            self._stop_waiting = False
            raise

    # ── Réglages ────────────────────────────────────────────────────────────

    def set_temperature(self, target: str, value: int) -> None:
        key, limit = TEMPERATURE_LIMITS[target]
        if not 0 <= value <= limit:
            raise AppError(tr("Température entre 0 et {1} °C", limit))
        self.request(TEMPERATURE, {key: value})

    def set_fan(self, fan: str, percent: int) -> None:
        self.request(FAN, {FANS[fan]: round(percent * 255 / 100)})

    def set_light(self, on: bool) -> None:
        # Selon le firmware, c'est l'une ou l'autre clé qui est lue.
        self.request(LIGHT, {"power": int(on), "brightness": 255 if on else 0})

    def set_speed(self, mode: str) -> None:
        self.request(SPEED, {"mode": SPEED_MODES[mode]})

    def set_auto_refill(self, on: bool) -> None:
        self.request(AUTO_REFILL, {"auto_refill": on})
        self._refresh.set()

    def unload(self) -> None:
        """Sort le filament de la buse. Sans effet s'il n'y en a pas."""
        with self.exclusive():
            tray = next((t for t in self._require_idle()["trays"] if t["active"]), None)
            if tray:
                self.request(UNLOAD, {"canvas_id": tray["canvas_id"], "tray_id": tray["tray_id"]}, slow=True)

    def set_filament(self, tray_id: int, brand: str, material: Material, colour: str) -> dict[str, Any]:
        """Décrit une bobine à l'imprimante, comme son propre écran. Renvoie ce qu'elle en a retenu."""
        with self.exclusive():
            if all(t["tray_id"] != tray_id for t in self._require_idle()["trays"]):
                raise AppError(tr("La bobine {1} n'existe pas", tray_id + 1), 404)
            self.request(SET_FILAMENT, {
                "canvas_id": 0, "tray_id": tray_id, "brand": brand,
                "filament_type": material.material, "filament_name": material.name, "filament_code": material.code,
                "filament_color": colour, "filament_min_temp": material.min_temp, "filament_max_temp": material.max_temp,
            })
            tray = next(t for t in self._read_canvas() if t["tray_id"] == tray_id)
        if (tray["name"], tray["colour"].upper()) != (material.name, colour.upper()):
            LOG.warning("bobine %s : demandé %s %s, l'imprimante affiche %s %s",
                        tray["label"], material.name, colour, tray["name"], tray["colour"])
        return tray

    def follow_trays(self) -> None:
        """Relit les bobines de près, tant que l'appli suit un changement de filament.

        Pendant ce temps, les messages de l'imprimante sont notés dans le journal
        du serveur : on cherche si la lecture d'une puce RFID s'y annonce.
        """
        now = time.monotonic()
        self._journal_until = now + JOURNAL_TIME
        if self.online and now - self._canvas_read >= FOLLOW_PAUSE:
            self._read_canvas()

    def _read_canvas(self) -> list[dict[str, Any]]:
        self._canvas_read = time.monotonic()
        canvas = self.request(CANVAS).get("canvas_info") or {}
        trays = _trays(canvas)
        if trays != _trays(self._canvas):
            self._note("bobines", trays)
        with self._lock:
            self._canvas = canvas
        self.store.remember_trays(trays)
        return trays

    def _note_step(self) -> None:
        """Note chaque changement d'étape d'une impression, même inconnue : on voit ainsi ce que la machine annonce."""
        machine, job = self._status.get("machine_status") or {}, self._status.get("print_status") or {}
        before, now = self._journal_step, (machine.get("status"), machine.get("sub_status"))
        self._journal_step = now
        if now[0] in (IDLE, RENDERING) or now[1] in STOPPING_STEPS:
            self._stop_waiting = False
        if now != before and PRINTING in (now[0], before[0]):
            LOG.info("étape %s/%s, couche %s : %s", *now, job.get("current_layer"),
                     _step(*now, job.get("current_layer")) or STATES.get(now[0]) or "inconnue")

    def _note(self, what: str, content: Any) -> None:
        if time.monotonic() < self._journal_until:
            LOG.info("filament, %s : %s", what, json.dumps(content, ensure_ascii=False)[:JOURNAL_LINE])

    def home(self, axes: str = "xyz") -> None:
        with self.exclusive():
            self._require_idle()
            self.request(HOME, {"homed_axes": axes}, wait=False)

    def move(self, axis: str, distance: float) -> None:
        with self.exclusive():
            if axis not in self._require_idle()["homed"]:
                raise AppError(tr("Lance d'abord le retour à l'origine"), 409)
            self.request(MOVE, {"axes": axis, "distance": distance})

    def release_video(self) -> None:
        """Coupe la caméra, sauf si elle sert encore.

        Pendant une impression elle peut filmer un timelapse, et ElegooSlicer
        peut la regarder en même temps que nous.
        """
        for _ in range(VIDEO_RELEASE_TRIES):
            if not self.status().get("idle"):
                return
            # L'imprimante met un instant à voir que notre propre flux est fermé.
            if not self.request(ATTRIBUTES).get("video_connections"):
                self.set_video(False)
                return
            time.sleep(1)

    def set_video(self, on: bool) -> None:
        self.request(VIDEO, {"enable": int(on)})

    # ── Fichiers et historique ──────────────────────────────────────────────

    def files(self) -> list[dict[str, Any]]:
        listing = self.request(FILES, {"storage_media": "local", "offset": 0, "limit": MAX_FILES}).get("file_list") or []
        files = [
            {
                "filename": f.get("filename"), "size": f.get("size"), "created": f.get("create_time"),
                "layers": f.get("layer"), "print_time_s": f.get("print_time"),
                "filament_g": f.get("total_filament_used"),
                "colours": [
                    {"tool": c.get("t"), "colour": c.get("color"), "material": c.get("name")}
                    for c in f.get("color_map") or []
                ],
            }
            for f in listing if f.get("type", "file") == "file"
        ]
        return sorted(files, key=lambda f: f["created"] or 0, reverse=True)

    def file_thumbnail(self, name: str) -> str:
        encoded = self.request(FILE_THUMBNAIL, {"storage_media": "local", "file_name": name}, check=False).get("thumbnail")
        if not encoded:
            raise AppError(tr("Pas d'aperçu pour ce fichier"), 404)
        return encoded

    def delete_file(self, name: str) -> None:
        with self.exclusive():
            job = self.fresh().get("job")
            if job and job["filename"] == name:
                raise AppError(tr("Ce fichier est en cours d'impression"), 409)
            self.request(FILE_DELETE, {"storage_media": "local", "file_path": [name]})
            # Un « OK » ne prouve pas la suppression : seule la liste fait foi.
            if any(f["filename"] == name for f in self.files()):
                raise AppError(tr("L'imprimante a gardé le fichier"), 502)

    def delete_files(self, names: list[str]) -> list[str]:
        """Efface plusieurs fichiers et renvoie ceux qui restent, dont celui en cours d'impression."""
        with self.exclusive():
            job = self.fresh().get("job")
            for name in names:
                if job and job["filename"] == name:
                    continue
                try:
                    self.request(FILE_DELETE, {"storage_media": "local", "file_path": [name]})
                except codes.Refused as err:
                    LOG.warning("suppression de %s : %s", name, err)
            left = {f["filename"] for f in self.files()}
            return [name for name in names if name in left]

    def disk(self) -> dict[str, int] | None:
        """La mémoire de l'imprimante, en octets. Rien si elle ne sait pas répondre."""
        found = self.request(DISK, {"storage_media": "local"}, check=False, slow=True)
        total, free, used = (found.get(key) for key in ("total_bytes", "free_bytes", "used_bytes"))
        if isinstance(total, int) and total > 0 and (isinstance(used, int) or isinstance(free, int)):
            return {"used": used if isinstance(used, int) else total - free, "total": total}
        if not self._disk_noted:
            self._disk_noted = True
            LOG.info("espace de l'imprimante inconnu, réponse : %s", found)
        return None

    @property
    def working(self) -> bool:
        """Un envoi, une suppression ou un lancement est en cours."""
        return self._operation.locked()

    def history(self) -> list[dict[str, Any]]:
        results = {1: tr("Terminée"), 2: tr("Interrompue"), 3: tr("Interrompue"), 4: tr("En cours"), 5: tr("En pause")}
        tasks = self.request(HISTORY).get("history_task_list") or []
        out = []
        for task in tasks:
            url = str(task.get("time_lapse_video_url") or "")
            video = task.get("time_lapse_video_status")
            printing = task.get("task_status") in (4, 5)
            out.append({
                "timelapse_state": "none" if printing else TIMELAPSE_STATES.get(video, "none"),
                "id": task.get("task_id"), "filename": task.get("task_name"),
                "begin": task.get("begin_time"), "end": task.get("end_time"),
                "outcome": {1: "done", 2: "stopped", 3: "stopped"}.get(task.get("task_status"), ""),
                "result": results.get(task.get("task_status"), tr("Inconnu")),
                "timelapse": url if video == 2 else None,
                "timelapse_to_render": url if video == 1 else None,
                "timelapse_s": task.get("time_lapse_video_duration") or None,
                "timelapse_bytes": task.get("time_lapse_video_size") or None,
            })
        return sorted(out, key=lambda t: t["begin"] or 0, reverse=True)

    def render_timelapse(self, url: str) -> None:
        if not any(t["timelapse_to_render"] == url for t in self.history()):
            raise AppError(tr("Ce timelapse n'est pas à créer"), 404)
        self.request(RENDER_TIMELAPSE, {"url": url})

    def timelapse(self, url: str) -> Generator[bytes]:
        """Relaie une vidéo."""
        if not self.status().get("idle"):
            raise AppError(tr("L'imprimante ne donne aucune vidéo pendant qu'elle travaille. Réessaie ensuite."), 409)
        if not any(t["timelapse"] == url for t in self.history()):
            raise AppError(tr("Timelapse introuvable"), 404)
        return self._relay(url, tr("La vidéo n'est plus sur l'imprimante"))

    def gcode(self, name: str) -> Generator[bytes]:
        """Relaie un G-code, tel qu'il a été envoyé à l'imprimante."""
        if not self.status().get("idle"):
            raise AppError(tr("L'imprimante ne donne aucun fichier pendant qu'elle travaille. Réessaie ensuite."), 409)
        gone = tr("Ce fichier n'est plus sur l'imprimante")
        if not any(f["filename"] == name for f in self.files()):
            raise AppError(gone, 404)
        return self._relay(name, gone)

    def _relay(self, name: str, gone: str) -> Generator[bytes]:
        """Un fichier de l'imprimante, qui ne répond rien s'il a disparu."""
        client = httpx.Client(timeout=httpx.Timeout(10, read=15))
        try:
            # L'imprimante veut des espaces en %20 : avec « + », elle ne répond rien.
            query = f"X-Token={quote(self.settings.printer_access_code, safe='')}&file_name={quote(name, safe='')}"
            response = client.send(client.build_request(
                "GET", f"http://{self.host}:{self.settings.http_port}/download?{query}"), stream=True)
            if response.status_code != 200:
                response.close()
                raise AppError(gone, 404)
        except httpx.HTTPError:
            client.close()
            raise AppError(gone, 404) from None
        except AppError:
            client.close()
            raise

        def stream() -> Generator[bytes]:
            try:
                yield from response.iter_bytes(256 * 1024)
            finally:
                response.close()
                client.close()

        return stream()


class _Exclusive:
    """Refuse une deuxième opération au lieu de la faire attendre."""

    def __init__(self, lock: threading.Lock):
        self._lock = lock

    def __enter__(self) -> None:
        if not self._lock.acquire(blocking=False):
            raise AppError(tr("Une autre opération est en cours sur l'imprimante"), 409)

    def __exit__(self, *_: object) -> None:
        self._lock.release()


def _heater(data: dict[str, Any] | None) -> dict[str, Any]:
    data = data or {}
    return {"current": data.get("temperature"), "target": data.get("target")}


def _detected(data: dict[str, Any] | None) -> bool | None:
    """Du filament est-il dans la tête ? Rien si l'imprimante ne le dit pas."""
    value = (data or {}).get("filament_detected")
    return None if value is None else bool(value)


def _connected(canvas: dict[str, Any]) -> bool:
    return any(box.get("connected") for box in canvas.get("canvas_list") or [])


def _percent(speed: Any) -> int | None:
    return round(speed * 100 / 255) if isinstance(speed, (int, float)) else None


def _trays(canvas: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for box in canvas.get("canvas_list") or []:
        if not box.get("connected"):
            continue
        letter = chr(ord("A") + int(box.get("canvas_id") or 0))
        for tray in box.get("tray_list") or []:
            tray_id = int(tray.get("tray_id") or 0)
            out.append({
                "canvas_id": int(box.get("canvas_id") or 0), "tray_id": tray_id,
                "label": f"{letter}{tray_id + 1}",
                "loaded": tray.get("status") in LOADED,
                "active": tray.get("status") == 2,
                "material": tray.get("filament_type") or "", "name": tray.get("filament_name") or "",
                "brand": tray.get("brand") or "", "colour": tray.get("filament_color") or "",
            })
    return out
