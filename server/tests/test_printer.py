from __future__ import annotations

import itertools
import socket
import threading
from dataclasses import replace

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import codes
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

    assert start(slot_map={"0": 1, "1": 0}).json()["started"]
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
        return linked.app.state.printer.fresh()["job"]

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


def test_unload_only_what_is_in_the_nozzle(
    linked: TestClient, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.printer.REFUSAL_TIMEOUT", 0.1)
    monkeypatch.setattr("app.printer.FOLLOW_PAUSE", 0)

    def active() -> list[int]:
        trays = linked.get("/api/trays", params={"follow": True}).json()["trays"]
        return [t["tray_id"] for t in trays if t["active"]]

    fake.refuse_filament = True
    assert linked.post("/api/printer/unload").status_code == 409
    fake.refuse_filament = False
    assert active() == [1]
    assert linked.post("/api/printer/unload").status_code == 204
    assert linked.post("/api/printer/unload").status_code == 409  # la machine travaille
    wait_until(lambda: active() == [] and linked.get("/api/printer/status").json()["idle"])
    assert linked.get("/api/printer/status").json()["step_code"] == 1165
    assert linked.post("/api/printer/unload").status_code == 204  # plus rien à sortir
    assert sent(fake, 2002) == [{"canvas_id": 0, "tray_id": 1}] * 2


def test_spool_is_described_like_on_the_printer(linked: TestClient, fake: FakePrinter) -> None:
    def put(tray: int, **body: str) -> tuple[int, dict]:
        reply = linked.put(f"/api/trays/{tray}/filament", json=body)
        return reply.status_code, reply.json()

    linked.put("/api/trays/0/preset", json={"preset": None})
    code, tray = put(0, brand="ELEGOO", name="PLA Matte", colour="#F72221")
    assert (code, tray["name"], tray["material"], tray["colour"]) == (200, "PLA Matte", "PLA", "#F72221")
    assert sent(fake, 2003) == [{
        "canvas_id": 0, "tray_id": 0, "brand": "ELEGOO", "filament_type": "PLA", "filament_name": "PLA Matte",
        "filament_code": "0x0006", "filament_color": "#F72221", "filament_min_temp": 190, "filament_max_temp": 230}]
    assert put(0, brand="ELEGOO", name="PA12", colour="#F72221")[0] == 400  # pas dans la gamme
    assert put(0, brand="Generic", name="PA12", colour="rouge")[0] == 422
    assert put(9, brand="Generic", name="PA12", colour="#000000")[0] == 404
    fake.status["machine_status"] = {"status": 2, "sub_status": 2075}
    assert put(0, brand="Generic", name="PLA", colour="#000000")[0] == 409
    listing = linked.get("/api/filaments").json()
    assert (len(listing["materials"]), len(listing["colours"]), listing["brands"]) == (50, 24, ["ELEGOO", "Generic"])


def test_printer_messages_are_noted_during_a_change(
    linked: TestClient, fake: FakePrinter, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO", "printer")
    fake.push(5, {"rfid": "avant"})
    linked.get("/api/trays", params={"follow": True})
    fake.push(6, {"rfid": "PLA", "extruder": {"temperature": 20}})
    fake.clients[0].send(f"elegoo/{SERIAL}/api_status", {"id": 7, "method": 6008, "result": {"tag": "abc"}})
    wait_until(lambda: "abc" in caplog.text)
    assert '"rfid": "PLA"' in caplog.text
    assert "avant" not in caplog.text and "extruder" not in caplog.text


def test_colour_change_is_followed(
    linked: TestClient, fake: FakePrinter, caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO", "printer")
    numbers = itertools.count(1)  # un numéro répété ferait tout relire, comme un message perdu

    def shown(state: int, step: int, layer: int) -> tuple[str, bool]:
        fake.push(next(numbers), {"machine_status": {"status": state, "sub_status": step}, "print_status": {"current_layer": layer}})
        wait_until(lambda: linked.app.state.printer._journal_step == (state, step))
        status = linked.get("/api/printer/status").json()
        return status["step"], status["paused"]

    assert shown(4, 1163, 0) == ("Coupe du filament", False)  # hors impression
    assert "étape" not in caplog.text
    assert shown(2, 1156, 0) == ("Purge", False)  # premier chargement
    assert shown(2, 1163, 12) == ("Changement de couleur : coupe du filament", False)
    assert shown(2, 1155, 12) == ("Changement de couleur : arrivée du nouveau filament", False)
    assert shown(2, 1156, 12) == ("Changement de couleur : purge", False)
    assert shown(2, 1158, 12) == ("Échec du chargement du filament", False)
    assert shown(2, 2505, 12) == ("En pause : bobine vide", True)
    assert shown(2, 7777, 12) == ("", False)
    assert "étape 2/1156, couche 12 : Changement de couleur : purge" in caplog.text
    assert "étape 2/7777, couche 12 : Impression" in caplog.text
    assert caplog.text.count("étape 2/1163") == 1


def test_gcode_back_from_the_printer(linked: TestClient, fake: FakePrinter) -> None:
    """Aussi pour un fichier tranché ailleurs, et à l'octet près."""
    data = b"; ailleurs\nT0\n" + b"G1 X1 Y1 E.1\n" * 60_000
    upload(linked, data, "01 mobile+PLA.gcode")
    url = "/api/printer/files/01%20mobile%2BPLA.gcode/gcode"
    assert linked.get(url).content == data
    assert linked.get("/api/printer/files/inconnu.gcode/gcode").status_code == 404
    fake.uploads.clear()  # encore dans la liste, mais l'imprimante ne répond plus rien
    assert linked.get(url).status_code == 404
    fake.move(2, 2075)
    wait_until(lambda: not linked.get("/api/printer/status").json()["idle"])
    assert linked.get(url).status_code == 409


def test_files_and_history(linked: TestClient, fake: FakePrinter) -> None:
    upload(linked, b"T0\n", "ma piece.gcode")
    assert [f["filename"] for f in linked.get("/api/printer/files").json()] == ["ma piece.gcode"]
    assert linked.get("/api/printer/files/ma%20piece.gcode/thumbnail").content == b"\x89PNG"
    fake.keep_deleted = True
    assert linked.delete("/api/printer/files/ma%20piece.gcode").status_code == 502
    fake.keep_deleted = False
    assert linked.delete("/api/printer/files/ma%20piece.gcode").status_code == 204
    [task] = linked.get("/api/printer/history").json()
    assert (task["result"], task["outcome"], task["timelapse"]) == ("Terminée", "done", "video/ma piece.mp4")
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
    assert client.get("/api/printer/status").json() == {"online": False, "error": "L'adresse de l'imprimante n'est pas réglée", "plug": None, "last_plate": "textured"}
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


def test_smooth_side_never_leveled(linked: TestClient, fake: FakePrinter) -> None:
    """Vu sur la vraie Carbon 2 : refus 1026 à la première impression sur la face lisse."""
    fake.leveled = {"A"}
    upload(linked, b"T0\n")
    body = {**START, "filename": "a.gcode", "slot_map": {"0": 0}, "plate": "smooth"}
    refused = linked.post("/api/printer/print", json=body)
    assert (refused.status_code, refused.json()["leveling_needed"]) == (409, True)
    assert "face lisse" in refused.json()["error"] and "1026" in refused.json()["error"]
    # La face n'est retenue pour la fois suivante que si l'impression est vraiment partie.
    assert linked.get("/api/printer/status").json()["last_plate"] == "textured"
    assert linked.post("/api/printer/print", json={**body, "level": True}).json()["started"]
    assert linked.get("/api/printer/status").json()["last_plate"] == "smooth"
    forced = [p["config"]["bedlevel_force"] for p in sent(fake, 1020)]
    assert forced == [False, True]


def test_refusal_is_explained(linked: TestClient, fake: FakePrinter) -> None:
    upload(linked, b"T0\n")
    body = {**START, "filename": "a.gcode", "slot_map": {"0": 0}}
    for code, expected, status in ((1009, "occupée", 409), (1014, "Tranche à nouveau", 502), (4242, "Regarde son écran", 502)):
        fake.start_refusal = code
        refused = linked.post("/api/printer/print", json=body)
        assert refused.status_code == status and "leveling_needed" not in refused.json()
        assert expected in refused.json()["error"] and f"(code {code})" in refused.json()["error"]


def test_faults_are_explained(linked: TestClient, fake: FakePrinter) -> None:
    def faults() -> list[dict]:
        return linked.get("/api/printer/status").json()["faults"]

    assert faults() == []
    fake.push(1, {"machine_status": {"exception_status": [1211, 1211, 4242, 0]}})
    wait_until(lambda: len(faults()) == 2)
    assert [f["code"] for f in faults()] == [1211, 4242]
    assert "Reprendre" in faults()[0]["message"] and "écran" in faults()[1]["message"]
    fake.push(1, {"machine_status": {"exception_status": []}})
    wait_until(lambda: faults() == [])
    assert codes.faults(None) == codes.faults("109") == []
