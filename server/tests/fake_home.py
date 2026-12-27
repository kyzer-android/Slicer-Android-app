"""Mosquitto et Zigbee2MQTT simulés, avec une prise et une lampe."""

from __future__ import annotations

import json
import socket
import socketserver
import struct
import threading
from typing import Any

from tests.mqtt_handler import MqttHandler

USER, PASSWORD = "slicer", " mot de passe "
PLUG = "0xaaa:state"


def _switch(name: str = "state", **more: Any) -> dict[str, Any]:
    return {"type": "switch", "features": [
        {"type": "binary", "name": "state", "property": name, "value_on": "ON", "value_off": "OFF", **more}]}


class FakeHome:
    def __init__(self) -> None:
        self.on = False
        self.answers = True
        self.commands: list[tuple[str, Any]] = []
        self.clients: list[Any] = []
        self.name = "Bureau/Prise imprimante"
        self.server = self._mqtt()
        self.address = f"127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    @property
    def devices(self) -> list[dict[str, Any]]:
        return [
            {"ieee_address": "0x000", "type": "Coordinator", "friendly_name": "Coordinator", "definition": None},
            {"ieee_address": "0xaaa", "friendly_name": self.name, "definition": {"exposes": [_switch(), {"type": "numeric", "name": "power"}]}},
            {"ieee_address": "0xbbb", "friendly_name": "Lampe", "definition": {"exposes": [{"type": "light", "features": []}]}},
            {"ieee_address": "0xccc", "friendly_name": "Double", "definition": {"exposes": [
                _switch("state_l1", endpoint="l1"), _switch("state_l2", endpoint="l2")]}},
        ]

    def publish(self, topic: str, payload: Any) -> None:
        for client in list(self.clients):
            client.send(topic, payload)

    def hang_up(self) -> None:
        for client in list(self.clients):
            client.request.shutdown(socket.SHUT_RDWR)

    def turn(self, on: bool) -> None:
        self.on = on
        self.publish(f"zigbee2mqtt/{self.name}", {"state": "ON" if on else "OFF", "power": 3})

    def _mqtt(self) -> socketserver.ThreadingTCPServer:
        home = self

        class Handler(MqttHandler):
            def handle(self) -> None:
                try:
                    self.session()
                except (ConnectionError, OSError):
                    pass
                finally:
                    if self in home.clients:
                        home.clients.remove(self)

            def session(self) -> None:
                _, body = self.packet()
                fields, at = [], 10
                while at < len(body):
                    size = struct.unpack_from("!H", body, at)[0]
                    fields.append(body[at + 2:at + 2 + size].decode())
                    at += 2 + size
                if fields[1:] != [USER, PASSWORD]:
                    self.request.sendall(b"\x20\x02\x00\x05")
                    return
                self.request.sendall(b"\x20\x02\x00\x00")
                home.clients.append(self)
                while True:
                    kind, body = self.packet()
                    if kind == 8:
                        topics, at = [], 2
                        while at < len(body):
                            size = struct.unpack_from("!H", body, at)[0]
                            topics.append(body[at + 2:at + 2 + size].decode())
                            at += 3 + size
                        self.request.sendall(bytes([0x90, 2 + len(topics)]) + body[:2] + b"\0" * len(topics))
                        if "+/bridge/devices" in topics:
                            self.send("zigbee2mqtt/bridge/devices", home.devices)
                    elif kind == 12:
                        self.request.sendall(b"\xd0\x00")
                    elif kind == 14:
                        return
                    elif kind == 3:
                        size = struct.unpack_from("!H", body)[0]
                        home.received(body[2:2 + size].decode(), json.loads(body[2 + size:]))

        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        return server

    def received(self, topic: str, payload: Any) -> None:
        self.commands.append((topic, payload))
        if topic == f"zigbee2mqtt/{self.name}/get":
            self.turn(self.on)
        elif topic == f"zigbee2mqtt/{self.name}/set" and self.answers:
            self.turn(payload["state"] == "ON")
