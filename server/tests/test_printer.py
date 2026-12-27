from __future__ import annotations

import socket
import threading
from dataclasses import replace

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import TOKEN, wait_until
from tests.fake_printer import CODE, JPEG, SERIAL, FakePrinter

START = {"plate": "textured", "confirm": True}


def upload(client: TestClient, content: bytes, name: str = "a.gcode") -> dict:
    path = client.app.state.jobs.settings.data_dir / name
    path.write_bytes(content)
    return client.app.state.printer.upload(path, name)


def sent(fake: FakePrinter, method: int) -> list[dict]:
    return [params for m, params in fake.commands if m == method]


def test_status_and_delta(linked: TestClient, fake: FakePrinter) -> None:
    status = linked.get("/api/printer/status").json()
    assert (status["name"], status["state"], status["light"]) == ("Ma Centauri", "Prête", True)
    assert status["fans"] == {"piece": 100, "auxiliaire": 0, "caisson": 20}
    assert [t["loaded"] for t in status["trays"]] == [True, True, False, True]
    fake.push(1, {"extruder": {"temperature": 99}})
    wait_until(lambda: linked.get("/api/printer/status").json()["nozzle"] == {"current": 99, "target": 0})


def test_upload_uses_one_connection(linked: TestClient, fake: FakePrinter) -> None:
    content = b"T0\n" + b"G1 X1\n" * 600_000
    assert upload(linked, content)["bytes"] == len(content)
    assert fake.uploads["a.gcode"] == content
    assert fake.http_connections == 1


def test_multicolour_start(linked: TestClient, fake: FakePrinter) -> None:
    upload(linked, b"T0\nT1\n")

    def start(**changes: object):
        return linked.post("/api/printer/print", json={**START, "filename": "a.gcode", **changes})

    assert "couleur 2" in start(slot_map={"0": 0}).json()["error"]
    assert "A3 est vide" in start(slot_map={"0": 0, "1": 2}).json()["error"]
    assert "PETG" in start(slot_map={"0": 0, "1": 3}).json()["error"]
    assert start(slot_map={"0": 0, "1": 1}, confirm=False).status_code == 422
    assert start(slot_map={"0": 0}, filename="absent.gcode").status_code == 404
    assert not sent(fake, 1020)

    assert start(slot_map={"0": 1, "1": 0}, bed_leveling=False).json()["started"]
    [params] = sent(fake, 1020)
    assert params["config"] == {
        "slot_map": [{"t": 0, "canvas_id": 0, "tray_id": 1}, {"t": 1, "canvas_id": 0, "tray_id": 0}],
        "print_layout": "A", "printer_check": False, "bedlevel_force": False, "delay_video": False}
    assert start(slot_map={"0": 1, "1": 0}).status_code == 409
    assert linked.post("/api/printer/home").status_code == 409


def test_remaining_time_while_heating(linked: TestClient, fake: FakePrinter) -> None:
    """Mesuré sur une vraie Carbon 2 : 0 seconde restante pendant la chauffe."""
    fake.files["b.gcode"] = {"filename": "b.gcode", "layer": 75, "print_time": 900}
    fake.status["machine_status"] = {"status": 2, "sub_status": 1045, "progress": 0}
    fake.status["print_status"] = {"filename": "b.gcode", "current_layer": 0, "remaining_time_sec": 0}

    def job() -> dict:
        return linked.app.state.printer._fresh()["job"]

    assert (job()["remaining_s"], job()["layers"]) == (900, 75)
    fake.status["print_status"].update(current_layer=3, remaining_time_sec=700)
    assert job()["remaining_s"] == 700
    fake.status["print_status"].update(filename="inconnu.gcode", current_layer=0, remaining_time_sec=0)
    assert job()["remaining_s"] is None


def test_multicolour_needs_trays(linked: TestClient, fake: FakePrinter) -> None:
    fake.trays = []
    upload(linked, b"T0\nT1\n")
    response = linked.post("/api/printer/print", json={**START, "filename": "a.gcode"})
    assert response.status_code == 409


def test_pause_resume_stop(linked: TestClient, fake: FakePrinter) -> None:
    assert linked.post("/api/printer/pause").status_code == 409
    fake.status["machine_status"] = {"status": 2, "sub_status": 2075}
    assert linked.post("/api/printer/pause").status_code == 204
    assert linked.post("/api/printer/resume").status_code == 409
    fake.status["machine_status"] = {"status": 2, "sub_status": 2502}
    assert linked.post("/api/printer/resume").status_code == 204
    assert linked.post("/api/printer/stop").status_code == 422
    assert linked.post("/api/printer/stop", json={"confirm": True}).status_code == 204
    wait_until(lambda: len(sent(fake, 1023)) == 1)
    assert len(sent(fake, 1021)) == len(sent(fake, 1022)) == 1


def test_controls(linked: TestClient, fake: FakePrinter) -> None:
    def post(path: str, **body: object) -> int:
        return linked.post(f"/api/printer/{path}", json=body).status_code

    assert post("temperature", target="bed", value=60) == 204
    assert post("temperature", target="bed", value=111) == 400
    assert post("fan", fan="caisson", percent=50) == 204
    assert post("speed", mode="sport") == 204
    assert post("light", on=False) == 204
    assert post("auto-refill", on=True) == 204
    assert post("move", axis="z", distance=10) == 409  # origine inconnue
    fake.status["toolhead"] = {"homed_axes": "xyz"}
    assert post("move", axis="z", distance=10) == 204
    assert post("move", axis="z", distance=300) == 422
    assert [c for c in fake.commands if c[0] != 1042] == [
        (1028, {"heater_bed": 60}), (1030, {"box_fan": 128}), (1031, {"mode": 2}),
        (1029, {"power": 0, "brightness": 0}), (2004, {"auto_refill": True}), (1027, {"axes": "z", "distance": 10})]


def test_home_one_axis_or_all(linked: TestClient, fake: FakePrinter) -> None:
    assert linked.post("/api/printer/home").status_code == 204  # sans corps, comme les anciennes applis
    assert linked.post("/api/printer/home", json={}).status_code == 204
    assert linked.post("/api/printer/home", json={"axes": "z"}).status_code == 204
    assert linked.post("/api/printer/home", json={"axes": "w"}).status_code == 422
    wait_until(lambda: len(sent(fake, 1026)) == 3)
    assert sent(fake, 1026) == [{"homed_axes": "xyz"}, {"homed_axes": "xyz"}, {"homed_axes": "z"}]


def test_filament_moves_only_when_it_makes_sense(
    linked: TestClient, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.printer.REFUSAL_TIMEOUT", 0.3)

    def post(tray: int, load: bool) -> int:
        return linked.post("/api/printer/filament", json={"tray_id": tray, "load": load}).status_code

    # L'emplacement 1 est dans la buse, le 2 est vide.
    assert [post(1, True), post(0, False), post(2, True), post(9, True)] == [409] * 4
    fake.refuse_filament = True
    assert post(0, True) == 409
    fake.refuse_filament = False
    assert post(0, True) == 204
    assert post(1, False) == 409  # la machine travaille
    fake.status["machine_status"] = {"status": 1, "sub_status": 0}
    assert post(1, False) == 204
    assert sent(fake, 2001) == [{"canvas_id": 0, "tray_id": 0}] * 2
    assert sent(fake, 2002) == [{"canvas_id": 0, "tray_id": 1}]


def test_files_and_history(linked: TestClient, fake: FakePrinter) -> None:
    upload(linked, b"T0\n", "ma piece.gcode")
    assert [f["filename"] for f in linked.get("/api/printer/files").json()] == ["ma piece.gcode"]
    assert linked.get("/api/printer/files/ma%20piece.gcode/thumbnail").content == b"\x89PNG"
    fake.keep_deleted = True
    assert linked.delete("/api/printer/files/ma%20piece.gcode").status_code == 502
    fake.keep_deleted = False
    assert linked.delete("/api/printer/files/ma%20piece.gcode").status_code == 204
    [task] = linked.get("/api/printer/history").json()
    assert (task["result"], task["timelapse"]) == ("Terminée", "video/ma piece.mp4")
    assert (task["timelapse_state"], task["timelapse_s"], task["timelapse_bytes"]) == ("ready", 7, 5000)
    assert len(linked.get("/api/printer/timelapse", params={"url": "video/ma piece.mp4"}).content) == 5000
    assert linked.get("/api/printer/timelapse", params={"url": "../secret"}).status_code == 404


def test_camera_stays_on_while_printing(
    linked: TestClient, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.printer.VIDEO_RELEASE_TRIES", 1)
    fake.status["machine_status"] = {"status": 2, "sub_status": 2075}
    linked.app.state.printer._full_refresh()
    linked.app.state.printer.release_video()
    assert linked.get("/api/printer/timelapse", params={"url": "video/ma piece.mp4"}).status_code == 409
    fake.status["machine_status"] = {"status": 1, "sub_status": 0}
    linked.app.state.printer._full_refresh()
    fake.camera_viewers = 1  # ElegooSlicer regarde
    linked.app.state.printer.release_video()
    assert sent(fake, 1042) == []
    fake.camera_viewers = 0
    linked.app.state.printer.release_video()
    assert sent(fake, 1042) == [{"enable": 0}]


def test_camera_is_shared_then_released(linked: TestClient, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import camera as module
    from app.camera import Camera

    monkeypatch.setattr(module, "LINGER", 0.2)
    camera = Camera(linked.app.state.printer)
    one, two = camera.frames(), camera.frames()
    assert next(one) == next(two) == JPEG
    assert fake.camera_peak == 1
    one.close()
    two.close()
    wait_until(lambda: fake.camera_viewers == 0 and sent(fake, 1042) == [{"enable": 1}, {"enable": 0}])
    assert camera.snapshot() == JPEG
    assert linked.get("/api/camera/snapshot").content == JPEG


@pytest.mark.parametrize(("code", "registration", "expected"), [
    ("mauvais", "ok", "code d'accès"), (CODE, "too many clients", "Trop d'applications")])
def test_connection_errors_are_explained(settings, fake: FakePrinter, code, registration, expected) -> None:
    fake.registration = registration
    app = create_app(replace(
        settings, printer_host="127.0.0.1", printer_serial=SERIAL, printer_access_code=code, mqtt_port=fake.mqtt_port))
    with TestClient(app):
        wait_until(lambda: expected in app.state.printer.status().get("error", ""))


def test_offline_printer(client: TestClient) -> None:
    assert client.get("/api/printer/status").json() == {"online": False, "error": "L'adresse de l'imprimante n'est pas réglée"}
    assert client.post("/api/printer/home").status_code == 503


def test_camera_closes_when_the_phone_leaves(settings, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch) -> None:
    """Par une vraie connexion : le client de test ne simule pas un départ."""
    from app import camera as module

    monkeypatch.setattr(module, "LINGER", 0.2)
    app = create_app(replace(
        settings, printer_host="127.0.0.1", printer_serial=SERIAL, printer_access_code=CODE,
        mqtt_port=fake.mqtt_port, camera_port=fake.camera_port))
    listener = socket.create_server(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    wait_until(lambda: app.state.printer.status()["online"])
    with socket.create_connection(listener.getsockname()) as phone:
        phone.sendall(f"GET /api/camera/stream?token={TOKEN} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        wait_until(lambda: JPEG in phone.recv(65536))
    wait_until(lambda: fake.camera_viewers == 0 and sent(fake, 1042)[-1] == {"enable": 0})
    server.should_exit = True
    thread.join(10)
