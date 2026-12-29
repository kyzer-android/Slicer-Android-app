"""La prise connectée de l'imprimante, commandée par Zigbee2MQTT.

Le serveur parle au MQTT de Home Assistant (l'add-on Mosquitto). Couper une buse
chaude arrête son ventilateur et peut la boucher : l'extinction attend donc
qu'elle ait refroidi. Demandée pendant une impression, elle attend aussi la fin
de celle-ci et le refroidissement de la chambre.
"""

from __future__ import annotations

import json
import logging
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import paho.mqtt.client as mqtt

from .errors import AppError
from .printer import Printer
from .store import Store
from .words import tr

LOG = logging.getLogger("plug")

COOL = 50  # °C : la buse ne risque plus rien sans son ventilateur
CHAMBER_COOL = 40
WATCH = 5
WAIT_MAX = 90 * 60
STARTING = 4 * 60  # au-delà, une imprimante muette est vraiment hors ligne
REPLY = 6
PORT = 1883
DEVICES = "+/bridge/devices"


@dataclass(eq=False)
class Order:
    """Une extinction demandée, qui attend le bon moment."""

    working: bool  # l'impression en cours n'est pas finie
    chamber: bool  # attendre aussi que la chambre ait refroidi
    since: float = field(default_factory=time.monotonic)  # début du refroidissement


class ForceNeeded(AppError):
    """La température de la buse est inconnue : l'appli demande confirmation."""

    extra = {"force_needed": True}


def _plugs(base: str, devices: Any) -> dict[str, dict[str, str]]:
    """Les interrupteurs de la liste de Zigbee2MQTT, par adresse Zigbee : un appareil renommé reste le même."""
    out: dict[str, dict[str, str]] = {}
    for device in devices if isinstance(devices, list) else []:
        if not isinstance(device, dict) or device.get("disabled"):
            continue
        exposes = (device.get("definition") or {}).get("exposes") or []
        states = [
            feature for expose in exposes if isinstance(expose, dict) and expose.get("type") == "switch"
            for feature in expose.get("features") or [] if feature.get("name") == "state" and feature.get("property")
        ]
        for state in states:
            name = str(device.get("friendly_name") or device.get("ieee_address"))
            out[f"{device.get('ieee_address')}:{state['property']}"] = {
                "topic": f"{base}/{name}", "base": base, "property": state["property"],
                "name": f"{name} ({state.get('endpoint') or state['property']})" if len(states) > 1 else name,
                "on": state.get("value_on", "ON"), "off": state.get("value_off", "OFF"),
            }
    return out


class Plug:
    def __init__(self, store: Store, printer: Printer):
        self.store = store
        self.printer = printer
        store.on_plug_change = self.reconnect
        self._lock = threading.RLock()
        self._client: mqtt.Client | None = None
        self._error = ""
        self._connected = False
        self._found: dict[str, dict[str, str]] = {}
        self._listed = threading.Event()
        self._changed = threading.Condition(self._lock)
        self._on: bool | None = None
        self._reachable = True
        self._started_at: float | None = None
        self._order: Order | None = None
        self.hold: Callable[[], bool] = lambda: False  # une vidéo va être créée : ne pas couper
        self._notice = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Connexion ───────────────────────────────────────────────────────────

    def start(self) -> None:
        self.reconnect()
        self._thread = threading.Thread(target=self._run, name="plug", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._close()
        if self._thread:
            self._thread.join(timeout=10)

    def _close(self) -> None:
        with self._lock:
            client, self._client = self._client, None
            self._connected = False
        if client:
            client.disconnect()
            client.loop_stop()

    def reconnect(self) -> None:
        """Repart des réglages, par exemple après un changement d'adresse ou de prise."""
        self._close()
        with self._lock:
            self._found, self._error, self._notice = {}, "", ""
            self._on, self._reachable = None, True
            self._started_at = self._order = None
            self._listed.clear()
            config = self.store.plug
            if not config["host"] or self._stop.is_set():
                return
            self._error = tr("Connexion à Home Assistant en cours")
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"mon-elegoo-{random.randint(1000, 9999)}")
            client.username_pw_set(config["user"], config["password"])
            client.reconnect_delay_set(2, 60)
            client.on_connect = self._on_connect
            client.on_connect_fail = self._on_connect_fail
            client.on_disconnect = self._on_disconnect
            client.on_message = self._on_message
            host, _, port = config["host"].partition(":")
            self._client = client
            client.connect_async(host, int(port or PORT), keepalive=30)
            client.loop_start()

    def _on_connect(self, client: mqtt.Client, _data: Any, _flags: Any, reason: Any, _props: Any) -> None:
        with self._lock:
            if client is not self._client:
                return
            self._connected = not reason.is_failure
            if reason.is_failure:
                self._error = tr("Home Assistant refuse la connexion. Vérifie l'identifiant et le mot de passe.")
                LOG.warning("prise : connexion refusée (%s)", reason)
                return
            self._error = ""
            # Les abonnements ne survivent pas à une coupure : on repart de la liste.
            self._found, self._on, self._reachable = {}, None, True
            self._listed.clear()
        client.subscribe(DEVICES)

    def _on_connect_fail(self, client: mqtt.Client, _data: Any) -> None:
        with self._lock:
            if client is self._client:
                self._error = tr("Home Assistant est injoignable. Vérifie son adresse, et que Mosquitto est démarré.")

    def _on_disconnect(self, client: mqtt.Client, _data: Any, _flags: Any, reason: Any, _props: Any) -> None:
        with self._lock:
            if client is not self._client:
                return
            self._connected, self._on = False, None
            self._error = self._error or tr("Connexion à Home Assistant perdue")

    def _on_message(self, client: mqtt.Client, _data: Any, message: mqtt.MQTTMessage) -> None:
        try:
            payload = json.loads(message.payload)
        except ValueError:
            payload = message.payload.decode(errors="replace")
        with self._lock:
            if client is not self._client:
                return
            if message.topic.endswith("/bridge/devices"):
                self._on_devices(client, message.topic.removesuffix("/bridge/devices"), payload)
                return
            plug = self._plug
            if not plug:
                return
            if message.topic == f"{plug['topic']}/availability":
                state = payload.get("state") if isinstance(payload, dict) else payload
                self._reachable = state != "offline"
            elif message.topic == plug["topic"] and isinstance(payload, dict):
                if (value := payload.get(plug["property"])) in (plug["on"], plug["off"]):
                    self._seen(value == plug["on"])
            self._changed.notify_all()

    def _on_devices(self, client: mqtt.Client, base: str, devices: Any) -> None:
        before = self._plug
        # Deux Zigbee2MQTT peuvent partager le même serveur, chacun avec sa liste.
        self._found = {k: p for k, p in self._found.items() if p["base"] != base} | _plugs(base, devices)
        self._listed.set()
        plug = self._plug
        if plug and plug != before:
            topic = plug["topic"]
            client.subscribe([(topic, 0), (f"{topic}/availability", 0)])
            # L'état n'est pas toujours gardé par le serveur MQTT : on le demande.
            client.publish(f"{topic}/get", json.dumps({plug["property"]: ""}))

    def _seen(self, on: bool) -> None:
        before, self._on = self._on, on
        if on == before:
            return
        LOG.info("prise %s", "allumée" if on else "éteinte")
        if on and before is False:
            self._started_at = time.monotonic()
            self._notice = ""
            self.printer.expect(True)
        elif not on:
            self._started_at = self._order = None
            self.printer.expect(False)

    # ── État ────────────────────────────────────────────────────────────────

    @property
    def _plug(self) -> dict[str, str] | None:
        return self._found.get(self.store.plug["id"])

    def _problem(self) -> str:
        if self._error:
            return self._error
        if self._listed.is_set() and not self._plug:
            return tr("La prise choisie n'existe plus dans Zigbee2MQTT.")
        if not self._reachable:
            return tr("La prise ne répond plus sur le réseau Zigbee.")
        return ""

    def status(self) -> dict[str, Any] | None:
        """Ce que l'appli affiche, ou rien si aucune prise n'est choisie."""
        if not (self.store.plug["host"] and self.store.plug["id"]):
            return None
        with self._lock:
            starting = self._started_at is not None and time.monotonic() - self._started_at < STARTING
            return {
                "name": (self._plug or {}).get("name", ""), "on": self._on, "error": self._problem(),
                "starting": bool(starting and self._on and not self.printer.online),
                "stopping": self._order is not None, "limit": COOL, "chamber_limit": CHAMBER_COOL,
                "after_print": bool(self._order and self._order.working),
                "chamber": bool(self._order and self._order.chamber), "notice": self._notice,
            }

    def choices(self) -> dict[str, Any]:
        """Les prises à proposer. Attend la connexion et la liste de Zigbee2MQTT."""
        if not self.store.plug["host"]:
            return {"online": False, "error": "", "plugs": []}
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and not self._listed.wait(0.2):
            if self._error and "en cours" not in self._error:
                break
        with self._lock:
            error = self._error
            if not error and not self._listed.is_set():
                error = tr("Zigbee2MQTT ne répond pas. Vérifie qu'il est démarré et relié à ce serveur MQTT.")
            plugs = [{"id": key, "name": plug["name"]} for key, plug in self._found.items()]
        return {"online": not error, "error": error, "plugs": sorted(plugs, key=lambda p: p["name"].lower())}

    # ── Commandes ───────────────────────────────────────────────────────────

    def turn_on(self) -> None:
        with self._lock:
            self._order, self._notice = None, ""
        self._send(True)
        if not self.printer.online:
            with self._lock:
                self._started_at = time.monotonic()
            self.printer.expect(True)

    def turn_off(self, force: bool = False) -> None:
        """Coupe maintenant si la buse est froide, sinon dès qu'elle l'est.

        Pendant une impression, attend qu'elle soit finie, puis que la buse et la
        chambre aient refroidi.
        """
        with self._lock:
            self._order, self._notice = None, ""
            if problem := self._problem():
                raise AppError(problem, 503)
        if not self.printer.online:
            if not force:
                raise ForceNeeded(
                    tr("L'imprimante ne répond pas : la température de la buse est inconnue."), 409)
            self._send(False)
            return
        if not self.printer.fresh().get("idle"):
            with self._lock:
                self._order = Order(working=True, chamber=True)
            LOG.info("extinction demandée pour la fin de l'impression")
            return
        if self._cut_when_cool():
            return
        self._stop_heating()
        with self._lock:
            self._order = Order(working=False, chamber=False)
        LOG.info("extinction demandée, la buse refroidit")

    def _stop_heating(self) -> None:
        """Sans cela, une buse préchauffée ne refroidirait jamais."""
        for part in ("nozzle", "bed"):
            self.printer.set_temperature(part, 0)

    def cancel(self, reason: str = "") -> None:
        with self._lock:
            if self._order is None:
                return
            self._order = None
            self._notice = tr("Extinction annulée : {1}.", reason) if reason else ""
        LOG.info("extinction annulée %s", reason)

    def _cut_when_cool(self, order: Order | None = None) -> bool:
        """Vérifie et coupe sans qu'une impression puisse se glisser entre les deux."""
        with self.printer.exclusive():
            if order is not self._order:
                return False  # annulée entre-temps
            status = self.printer.fresh()
            if not status.get("idle"):
                raise AppError(
                    tr("L'imprimante travaille ({1}). Attends la fin.", status.get("step") or status.get("state")), 409)
            nozzle = status["nozzle"]["current"]
            if not isinstance(nozzle, (int, float)):
                raise AppError(tr("L'imprimante ne donne pas la température de la buse. Réessaie."), 502)
            if nozzle > COOL or self.hold():
                return False
            # La chambre chaude ne risque rien : par forte chaleur, elle ne bloque pas l'extinction sans fin.
            if order and order.chamber and (status["chamber"] or 0) > CHAMBER_COOL and not self._too_long(order):
                return False
            self._send(False)
            return True

    def _send(self, on: bool) -> None:
        """Commande la prise et attend qu'elle confirme."""
        with self._changed:
            if problem := self._problem():
                raise AppError(problem, 503)
            plug, client = self._plug, self._client
            if not plug or not client:
                raise AppError(tr("La prise n'est pas encore prête. Réessaie dans un instant."), 503)
            client.publish(f"{plug['topic']}/set", json.dumps({plug["property"]: plug["on" if on else "off"]}))
            if not self._changed.wait_for(lambda: self._on is on, REPLY):
                raise AppError(tr("La prise n'a pas confirmé. Vérifie son état dans Home Assistant."), 504)

    # ── Attente du refroidissement ──────────────────────────────────────────

    def _run(self) -> None:
        while not self._stop.wait(WATCH):
            order = self._order
            if order is not None:
                try:
                    self._watch(order)
                except AppError as err:
                    LOG.warning("extinction en attente : %s", err)  # on réessaie au tour suivant

    @staticmethod
    def _too_long(order: Order) -> bool:
        return time.monotonic() - order.since > WAIT_MAX

    def _watch(self, order: Order) -> None:
        if order.working:
            self._watch_print(order)
            return
        if self.printer.online:
            status = self.printer.fresh()
            # Après une impression, la machine crée encore la vidéo du timelapse.
            if not status.get("idle") and not status.get("rendering") and (status.get("printing") or not order.chamber):
                self.cancel(tr("l'imprimante s'est remise au travail"))
                return
            if (status["nozzle"]["target"] or 0) > 0:
                self.cancel(tr("la buse a été remise en chauffe"))
                return
            if status.get("idle") and self._cut_when_cool(order):
                return
        if self._too_long(order):
            self.cancel(tr("la buse n'a pas refroidi à temps"))

    def _watch_print(self, order: Order) -> None:
        """Attend la fin de l'impression, même arrêtée ou longtemps en pause."""
        if not self.printer.online or not self.printer.fresh().get("idle"):
            return
        self._stop_heating()
        with self._lock:
            order.since, order.working = time.monotonic(), False
        LOG.info("impression finie, la chambre refroidit avant l'extinction")
