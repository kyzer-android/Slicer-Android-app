"""Le strict nécessaire de MQTT pour les appareils simulés."""

from __future__ import annotations

import json
import socketserver
import struct
from typing import Any


class MqttHandler(socketserver.BaseRequestHandler):
    def exact(self, n: int) -> bytes:
        data = b""
        while len(data) < n:
            part = self.request.recv(n - len(data))
            if not part:
                raise ConnectionError
            data += part
        return data

    def packet(self) -> tuple[int, bytes]:
        kind, length, shift = self.exact(1)[0], 0, 0
        while True:
            byte = self.exact(1)[0]
            length |= (byte & 127) << shift
            shift += 7
            if not byte & 128:
                return kind >> 4, self.exact(length)

    def send(self, topic: str, payload: Any) -> None:
        name = topic.encode()
        body = struct.pack("!H", len(name)) + name + json.dumps(payload).encode()
        size, length = b"", len(body)
        while True:
            length, digit = length >> 7, length & 127
            size += bytes([digit | (128 if length else 0)])
            if not length:
                break
        self.request.sendall(b"\x30" + size + body)
