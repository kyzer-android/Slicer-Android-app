"""Une Carbon 2 simulée : mini-broker MQTT, dépôt HTTP et caméra."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import socketserver
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

SERIAL = "CC2TEST0001"
CODE = "secret42"
JPEG = b"\xff\xd8" + b"image" * 200 + b"\xff\xd9"


def _tray(tray_id: int, status: int, material: str = "PLA") -> dict[str, Any]:
    return {"tray_id": tray_id, "status": status, "filament_type": material, "filament_name": material,
            "filament_color": "#112233", "brand": "ELEGOO"}


class FakePrinter:
    def __init__(self) -> None:
        self.commands: list[tuple[int, dict[str, Any]]] = []
        self.files: dict[str, dict[str, Any]] = {}
        self.uploads: dict[str, bytes] = {}
        self.trays = [_tray(0, 1), _tray(1, 2), _tray(2, 0), _tray(3, 1, "PETG")]
        self.registration = "ok"
        self.start_works = True
        self.keep_deleted = False
        self.refuse_filament = False
        self.leveled = {"A", "B"}
        self.start_refusal = 0
        self.unload_time = 0.3
        self.camera_viewers = 0
        self.camera_peak = 0
        self.http_connections = 0
        self.clients: list[Any] = []
        self.status = {
            "machine_status": {"status": 1, "sub_status": 0, "exception_status": [], "progress": 0},
            "print_status": {}, "extruder": {"temperature": 25.2, "target": 0},
            "heater_bed": {"temperature": 24, "target": 0}, "ztemperature_sensor": {"temperature": 26},
            "fans": {"fan": {"speed": 255}, "aux_fan": {"speed": 0}, "box_fan": {"speed": 51}},
            "led": {"status": 1}, "gcode_move_inf": {"x": 1, "y": 2, "z": 3, "speed_mode": 1},
            "toolhead": {"homed_axes": ""},
        }
        self._servers = [self._mqtt(), self._http(), self._camera()]
        self.mqtt_port, self.http_port, self.camera_port = (s.server_address[1] for s in self._servers)
        for server in self._servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def close(self) -> None:
        for server in self._servers:
            server.shutdown()
            server.server_close()

    # ── MQTT ──

    def _mqtt(self) -> socketserver.ThreadingTCPServer:
        fake = self

        class Handler(socketserver.BaseRequestHandler):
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

            def send(self, topic: str, payload: dict[str, Any]) -> None:
                name = topic.encode()
                body = struct.pack("!H", len(name)) + name + json.dumps(payload).encode()
                size, length = b"", len(body)
                while True:
                    length, digit = length >> 7, length & 127
                    size += bytes([digit | (128 if length else 0)])
                    if not length:
                        break
                self.request.sendall(b"\x30" + size + body)

            def handle(self) -> None:
                try:
                    self.session()
                except (ConnectionError, OSError):
                    pass
                finally:
                    if self in fake.clients:
                        fake.clients.remove(self)

            def session(self) -> None:
                _, body = self.packet()
                fields, at = [], 10
                while at < len(body):
                    size = struct.unpack_from("!H", body, at)[0]
                    fields.append(body[at + 2:at + 2 + size].decode())
                    at += 2 + size
                if fields[1:] != ["elegoo", CODE]:
                    self.request.sendall(b"\x20\x02\x00\x05")
                    return
                self.request.sendall(b"\x20\x02\x00\x00")
                while True:
                    kind, body = self.packet()
                    if kind == 8:
                        count = body[2:].count(b"elegoo/")
                        self.request.sendall(bytes([0x90, 2 + count]) + body[:2] + b"\0" * count)
                    elif kind == 12:
                        self.request.sendall(b"\xd0\x00")
                    elif kind == 14:
                        return
                    elif kind == 3:
                        size = struct.unpack_from("!H", body)[0]
                        self.message(body[2:2 + size].decode(), json.loads(body[2 + size:]))

            def message(self, topic: str, payload: dict[str, Any]) -> None:
                if topic == f"elegoo/{SERIAL}/api_register":
                    if fake.registration == "ok":
                        fake.clients.append(self)
                    self.send(f"elegoo/{SERIAL}/{payload['request_id']}/register_response", {"error": fake.registration})
                elif "method" in payload:
                    result = fake.answer(payload["method"], payload["params"])
                    if result is not None:
                        self.send(topic.replace("api_request", "api_response"),
                                  {"id": payload["id"], "method": payload["method"], "result": result})

        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        return server

    def push(self, event: int, update: dict[str, Any]) -> None:
        for client in self.clients:
            client.send(f"elegoo/{SERIAL}/api_status", {"id": event, "method": 6000, "result": update})

    def move(self, state: int, step: int) -> None:
        self.status["machine_status"] = {"status": state, "sub_status": step, "progress": 0}
        self.push(2, {"machine_status": self.status["machine_status"]})

    def unloaded(self, tray_id: int) -> None:
        self.trays[tray_id]["status"] = 1
        self.move(1, 1165)

    def answer(self, method: int, params: dict[str, Any]) -> dict[str, Any] | None:
        if method not in (1001, 1002, 2005):
            self.commands.append((method, params))
        ok: dict[str, Any] = {"error_code": 0}
        if method == 1001:
            return {**ok, "hostname": "Ma Centauri", "software_version": {"ota_version": "02.01"},
                    "video_connections": self.camera_viewers}
        if method == 1002:
            return {**ok, **self.status}
        if method == 2005:
            boxes = [{"canvas_id": 0, "connected": 1, "tray_list": self.trays}] if self.trays else []
            return {**ok, "canvas_info": {"auto_refill": True, "canvas_list": boxes}}
        if method == 1020 and self.start_refusal:
            return {"error_code": self.start_refusal}
        if method == 1020 and params["config"]["bedlevel_force"]:
            self.leveled.add(params["config"]["print_layout"])
        if method == 1020 and params["config"]["print_layout"] not in self.leveled:
            return {"error_code": 1026}
        if method == 1020 and self.start_works:
            self.status["machine_status"] = {"status": 2, "sub_status": 2901, "progress": 0}
            self.status["print_status"] = {"filename": params["filename"], "current_layer": 0}
        if method == 1022:
            self.status["machine_status"] = {"status": 1, "sub_status": 0, "progress": 0}
            self.status["print_status"] = {}
            self.push(2, {"machine_status": self.status["machine_status"]})
        if method == 2002 and self.refuse_filament:
            return {"error_code": 1009}
        if method == 2002:
            # La vraie machine ne répond qu'une fois le filament sorti.
            self.move(4, 1161)
            threading.Timer(self.unload_time, self.unloaded, [params["tray_id"]]).start()
            return None
        if method == 2003:
            self.trays[params["tray_id"]].update(
                {k: params[k] for k in ("brand", "filament_type", "filament_name", "filament_color")})
        if method == 1023:
            return None  # la vraie machine ne répond qu'après deux minutes
        if method == 1036:
            return {**ok, "history_task_list": [
                {"task_id": "a", "task_name": "x.gcode", "begin_time": 5, "task_status": 1,
                 "time_lapse_video_status": 2, "time_lapse_video_url": "video/ma piece.mp4",
                 "time_lapse_video_duration": 7, "time_lapse_video_size": 5000}]}
        if method == 1044:
            return {**ok, "file_list": list(self.files.values())}
        if method == 1045:
            return {**ok, "thumbnail": base64.b64encode(b"\x89PNG").decode()}
        if method == 1046:
            return {**ok, **self.files[params["filename"]]} if params["filename"] in self.files else {"error_code": 1003}
        if method == 1047:
            if not isinstance(params.get("file_path"), list):
                return {"error_code": 1003}
            if not self.keep_deleted:
                self.files.pop(params["file_path"][0], None)
        return ok

    # ── HTTP ──

    def _http(self) -> ThreadingHTTPServer:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self) -> None:
                super().setup()
                fake.http_connections += 1

            def log_message(self, *_: object) -> None:
                pass

            def do_PUT(self) -> None:
                data = self.rfile.read(int(self.headers["Content-Length"]))
                name = self.headers["X-File-Name"]
                start, end, total = map(int, re.findall(r"\d+", self.headers["Content-Range"]))
                stored = fake.uploads[name] = (fake.uploads.get(name, b"") if start else b"") + data
                code = 0 if self.headers["X-Token"] == CODE and end - start + 1 == len(data) else 1000
                if len(stored) == total:
                    if hashlib.md5(stored).hexdigest() != self.headers["X-File-MD5"]:
                        code = 9004
                    tools = sorted({int(t) for t in re.findall(rb"^T(\d+)", stored, re.M)}) or [0]
                    fake.files[name] = {
                        "filename": name, "size": total, "layer": 58, "print_time": 60, "type": "file",
                        "total_filament_used": 3.2, "create_time": int(time.time()),
                        "color_map": [{"t": t, "color": "#ffffff", "name": "PLA"} for t in tools]}
                self.reply(json.dumps({"error_code": code}).encode())

            def do_GET(self) -> None:
                if "file_name=video%2Fma%20piece.mp4" not in self.path:
                    time.sleep(1)  # la vraie machine ne répond jamais
                    self.close_connection = True
                    return
                self.reply(b"video" * 1000)

            def reply(self, body: bytes) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        return server

    def _camera(self) -> ThreadingHTTPServer:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                pass

            def do_GET(self) -> None:
                fake.camera_viewers += 1
                fake.camera_peak = max(fake.camera_peak, fake.camera_viewers)
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=--frame_boundary")
                    self.end_headers()
                    while True:
                        self.wfile.write(b"--frame_boundary\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n")
                        time.sleep(0.05)
                except OSError:
                    pass
                finally:
                    fake.camera_viewers -= 1

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        return server
