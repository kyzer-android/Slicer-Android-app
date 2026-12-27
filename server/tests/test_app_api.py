"""Le parcours de l'appli : réglages, bobines, tranchage, lancement."""

from __future__ import annotations

import json
import stat
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.slicer import level_part_every_time
from tests.bambu_project import bambu_project
from tests.conftest import TOKEN, wait_until
from tests.fake_printer import CODE, SERIAL, FakePrinter

GCODE = (
    "; HEADER_BLOCK_START\n; HEADER_BLOCK_END\n"
    "BED_MESH_CALIBRATE mesh_min=100,100 mesh_max={max},{max} ALGORITHM=bicubic FROM_SLICER=1\nG180 S8\n{tools}\n"
    "; estimated printing time (normal mode) = 12m 5s\n; printer_model = Elegoo Centauri Carbon 2\n")


@pytest.fixture
def phone(linked: TestClient, tmp_path: Path) -> TestClient:
    """Un serveur relié, avec un faux slicer qui écrit un G-code choisi par le test."""
    fake_slicer = tmp_path / "AppRun"
    fake_slicer.write_text(
        '#!/bin/sh\nwhile [ "$1" != --outputdir ]; do shift; done\ncp "' + str(tmp_path) + '/faux.gcode" "$2/plate_1.gcode"\n')
    fake_slicer.chmod(0o755)
    store = linked.app.state.store
    store._base = replace(store._base, slicer_bin=fake_slicer)
    store.current = store._merged()
    linked.output = lambda tools="T0", size=140: (tmp_path / "faux.gcode").write_text(  # type: ignore[attr-defined]
        GCODE.format(tools=tools, max=size))
    linked.output()  # type: ignore[attr-defined]
    return linked


def slice_model(phone: TestClient, trays: list[int | None], data: bytes | None = None) -> dict:
    model = phone.post("/api/models", files={"file": ("cube.3mf", data or bambu_project())}).json()
    response = phone.post("/api/jobs", json={"model_id": model["id"], "trays": trays, "plate": "textured"})
    assert response.status_code == 202, response.text
    url = f"/api/jobs/{response.json()['id']}"
    wait_until(lambda: phone.get(url).json()["state"] in ("done", "failed"))
    job = phone.get(url).json()
    assert job["state"] == "done", job
    return job


def launch(phone: TestClient, fake: FakePrinter, job: dict):
    fake.status["machine_status"], fake.status["print_status"] = {"status": 1, "sub_status": 0}, {}
    return phone.post(f"/api/jobs/{job['id']}/launch", json={"bed_leveling": True, "confirm": True})


def test_settings_from_the_app(client: TestClient, fake: FakePrinter, settings) -> None:
    client.app.state.store._base = replace(
        settings, mqtt_port=fake.mqtt_port, http_port=fake.http_port, camera_port=fake.camera_port)
    assert client.get("/api/settings").json()["printer_host"] == ""
    assert client.put("/api/settings", json={"printer_host": "192.168.1.5; rm"}).status_code == 400
    body = {"printer_host": "127.0.0.1", "printer_serial": SERIAL, "printer_access_code": "mauvais"}
    assert client.put("/api/settings", json=body).json()["access_code_set"] is True
    assert "code d'accès" in client.post("/api/settings/test").json()["error"]
    client.put("/api/settings", json={"printer_access_code": CODE})
    assert client.post("/api/settings/test").json()["serial"] == SERIAL
    # Le code n'est jamais renvoyé, et son fichier n'est lisible que par le serveur.
    assert CODE not in client.get("/api/settings").text
    saved = settings.data_dir / "settings.json"
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    with TestClient(create_app(client.app.state.store._base), headers={"Authorization": f"Bearer {TOKEN}"}) as again:
        wait_until(lambda: again.app.state.printer.status()["online"])


def test_nozzle_changes_without_restart(client: TestClient) -> None:
    assert client.put("/api/settings", json={"nozzle": "0.5"}).status_code == 400
    assert client.put("/api/settings", json={"nozzle": "0.6"}).json()["nozzle"] == "0.6"
    assert [p["name"] for p in client.get("/api/presets").json()["process"]] == ["0.30mm Standard"]
    assert client.post("/api/models", files={"file": ("a.3mf", bambu_project())}).json()["nozzle_wanted"] == "0.4"


def test_preset_comes_from_the_spool(phone: TestClient, fake: FakePrinter) -> None:
    def presets() -> list[str | None]:
        return [t["preset"] for t in phone.get("/api/trays").json()["trays"]]

    fake.trays[0].update(filament_name="PLA Silk")
    fake.trays[1].update(brand="Marque X", filament_name="PLA mystère")
    phone.app.state.printer._full_refresh()
    assert presets() == ["Elegoo PLA Silk @ECC2", "Generic PLA @Elegoo Centauri", None, "Elegoo PETG @ECC2", "Elegoo TPU 95A @ECC2"]
    assert phone.put("/api/trays/1/preset", json={"preset": "Elegoo PETG @ECC2"}).status_code == 400
    phone.put("/api/trays/1/preset", json={"preset": "Elegoo PLA @ECC2"})
    assert presets()[1] == "Elegoo PLA @ECC2"
    phone.put("/api/trays/1/preset", json={"preset": None})
    assert presets()[1] == "Generic PLA @Elegoo Centauri"


def test_last_trays_when_the_printer_is_off(phone: TestClient, fake: FakePrinter) -> None:
    phone.app.state.printer.stop()
    answer = phone.get("/api/trays").json()
    assert answer["live"] is False and len(answer["trays"]) == 5


def test_closest_spool_is_suggested(phone: TestClient, fake: FakePrinter) -> None:
    for tray, colour in zip(fake.trays, ("#F8F8F8", "#101010", "#FF0000", "#D02020"), strict=True):
        tray["filament_color"] = colour
    phone.app.state.printer._full_refresh()
    model = phone.post("/api/models", files={"file": ("a.3mf", bambu_project())}).json()
    # Blanc, rouge, noir, gris. A3 est vide et A4 est du PETG : on reste sur du PLA.
    assert phone.get(f"/api/models/{model['id']}/trays").json()["suggested"][::2] == [0, 1]


def test_slice_and_launch_with_spools(phone: TestClient, fake: FakePrinter) -> None:
    fake.trays[1]["filament_color"] = "#000000"
    phone.app.state.printer._full_refresh()
    phone.output("T0\nT2")
    job = slice_model(phone, [1, None, 0, None], bambu_project(paint=[1, 3, 3, 3, 3, 3]))
    assert job["request"]["colours"][0] == "#000000"
    assert launch(phone, fake, job).json()["started"]
    [start] = [p for m, p in fake.commands if m == 1020]
    assert start["config"]["slot_map"] == [
        {"t": 0, "canvas_id": 0, "tray_id": 1}, {"t": 2, "canvas_id": 0, "tray_id": 0}]
    # Une ancienne appli peut encore demander le nivellement complet : il n'est plus lancé.
    assert start["config"]["printer_check"] is False


def test_changed_spool_needs_a_new_slice(phone: TestClient, fake: FakePrinter) -> None:
    job = slice_model(phone, [0, None, None, None])
    url = f"/api/jobs/{job['id']}/launch"
    fake.trays[0]["filament_color"] = "#ABCDEF"
    phone.app.state.printer._full_refresh()
    assert "couleur" in phone.get(url).json()["warnings"][0]
    fake.trays[0]["filament_name"] = "PLA Silk"
    phone.app.state.printer._full_refresh()
    assert "retrancher" in phone.get(url).json()["error"]
    assert launch(phone, fake, job).status_code == 409
    assert not [m for m, _ in fake.commands if m == 1020]


def test_unplanned_colour_is_never_printed(phone: TestClient, fake: FakePrinter) -> None:
    phone.output("T0\nT1")
    job = slice_model(phone, [0, None, None, None])
    assert "sans bobine" in launch(phone, fake, job).json()["error"]


START = b"""G28
BED_MESH_CALIBRATE mesh_min=116,116 mesh_max=140,140 PROBE_COUNT=4,4 ADAPTIVE=0 FROM_SLICER=1
G180 S7
G1 X82
G180 S8 ; carte de la pi\xc3\xa8ce
;LAYER:0
G1 X1
G180 S8
; machine_start_gcode = BED_MESH_CALIBRATE FROM_SLICER=1
"""


def test_the_part_is_leveled_every_time(tmp_path) -> None:
    path = tmp_path / "a.gcode"
    path.write_bytes(START)
    assert level_part_every_time(path)
    assert path.read_bytes() == START.replace(b"ADAPTIVE=0 FROM_SLICER=1", b"ADAPTIVE=0").replace(
        b"ce\n;LAYER:0", b"ce\nBED_MESH_PROFILE LOAD=ADAPTIVE\nM400\n;LAYER:0")
    changed = path.read_bytes()
    assert not level_part_every_time(path) and path.read_bytes() == changed

    # Sans l'endroit où recharger la carte, le fichier reste celui du slicer.
    other = START.replace(b"G180 S8 ;", b";")
    path.write_bytes(other)
    assert not level_part_every_time(path) and path.read_bytes() == other


def test_settings_file_survives_garbage(settings) -> None:
    settings.data_dir.mkdir()
    (settings.data_dir / "settings.json").write_text("{abîmé")
    assert create_app(settings)
    assert json.dumps(settings.printer_host) == '""'


def test_forgotten_purge_tower_is_sliced_again(phone: TestClient, tmp_path: Path) -> None:
    """Le slicer oublie la tour aux deux premiers essais."""
    script = tmp_path / "AppRun"
    script.write_text(
        '#!/bin/sh\nwhile [ "$1" != --outputdir ]; do shift; done\n'
        f'echo x >> {tmp_path}/essais\n[ $(wc -l < {tmp_path}/essais) -ge 3 ] && T=1 || T=0\n'
        f'(cat {tmp_path}/faux.gcode; echo "; enable_prime_tower = $T") > "$2/plate_1.gcode"\n')
    phone.output("T0\nT1")
    job = slice_model(phone, [0, 1, None, None], bambu_project(paint=[1, 2, 1, 1, 1, 1]))
    assert (tmp_path / "essais").read_text().count("x") == 3
    assert job["warnings"] == []
