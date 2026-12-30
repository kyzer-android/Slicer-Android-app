from __future__ import annotations

import io
import json
import struct
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.slicer import gcode_name

SETTINGS = "Metadata/project_settings.config"


def project(**changes: object) -> bytes:
    config = {
        "printer_model": "Elegoo Centauri Carbon 2", "nozzle_diameter": ["0.4"],
        "print_settings_id": "0.20mm Standard", "layer_height": "0.2", "wall_loops": "4",
        "enable_prime_tower": "1", "filament_colour": ["#ff0000", "#00ff00"], "filament_type": ["PLA", "PETG"],
        "filament_settings_id": ["Generic PLA @BBL A1", "Elegoo PETG @ECC2"],
        "nozzle_temperature": ["220", "255"], **changes,
    }
    return archive({SETTINGS: json.dumps(config)})


def archive(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return out.getvalue()


def send(client: TestClient, name: str, data: bytes):
    return client.post("/api/models", files={"file": (name, data)})


def test_filaments_are_suggested_by_material(client: TestClient) -> None:
    model = send(client, "roue.3mf", project()).json()
    first, second = model["filaments"]
    assert (first["native"], first["suggested"]) == (False, "Elegoo PLA @ECC2")
    assert (second["native"], second["suggested"]) == (True, "Elegoo PETG @ECC2")


@pytest.mark.parametrize(("data", "expected"), [
    (project(printer_model=""), "quelle imprimante"),
    (project(nozzle_diameter=["0.6"]), "0.6"),
    (archive({"Metadata/Slic3r_PE.config": "x"}), "PrusaSlicer"),
    (archive({"3D/3dmodel.model": "x"}), "STL"),
    (b"pas un zip", "illisible"),
])
def test_other_projects_are_refused_with_a_reason(client: TestClient, data: bytes, expected: str) -> None:
    response = send(client, "x.3mf", data)
    assert response.status_code in (400, 422)
    assert expected in response.json()["error"]
    assert not list(client.app.state.jobs.models.iterdir())


def test_only_the_chosen_filament_changes(client: TestClient, tmp_path) -> None:
    from app import project3mf

    presets = client.app.state.jobs.presets
    source, target = tmp_path / "a.3mf", tmp_path / "b.3mf"
    source.write_bytes(project())
    chosen = [presets.require("filament", "Elegoo PLA @ECC2"), presets.require("filament", "Elegoo PETG @ECC2")]
    config, warnings = project3mf.prepare(source, target, presets, "Elegoo Centauri Carbon 2", chosen, "textured", None, {})
    assert warnings == []
    with zipfile.ZipFile(target) as z:
        assert json.loads(z.read(SETTINGS)) == config
    assert config["nozzle_temperature"] == ["210", "240"]
    assert config["filament_colour"] == ["#ff0000", "#00ff00"]
    assert (config["wall_loops"], config["enable_prime_tower"]) == ("4", "1")
    assert config["curr_bed_type"] == "Textured PEI Plate"


def test_stl_is_recognised(client: TestClient) -> None:
    stl = b"\0" * 80 + struct.pack("<I", 1) + b"\0" * 50
    assert send(client, "a.STL", stl).json()["kind"] == "stl"
    assert send(client, "a.stl", b"bonjour" * 50).status_code == 422
    assert send(client, "a.obj", stl).status_code == 415


def test_job_requests_are_checked(client: TestClient) -> None:
    stl = send(client, "a.stl", b"\0" * 80 + struct.pack("<I", 1) + b"\0" * 50).json()
    base = {"model_id": stl["id"], "plate": "textured", "filaments": ["Elegoo PLA @ECC2"], "process": "0.20mm Standard"}

    def status(**changes: object) -> int:
        return client.post("/api/jobs", json={**base, **changes}).status_code

    assert status(process="Autre machine") == 400
    assert status(process=None) == 400
    assert status(filaments=["Inconnu"]) == 404
    assert status(overrides={"infill": 101}) == 400
    assert status(overrides={"walls": 0}) == 400
    assert status(model_id="../../etc") == 404
    assert status(plate="verre") == 422


def test_failed_slice_is_reported(client: TestClient) -> None:
    from tests.conftest import wait_until

    stl = send(client, "a.stl", b"\0" * 80 + struct.pack("<I", 1) + b"\0" * 50).json()
    job = client.post("/api/jobs", json={
        "model_id": stl["id"], "plate": "textured", "filaments": ["Elegoo PLA @ECC2"], "process": "0.20mm Standard"}).json()
    wait_until(lambda: client.get(f"/api/jobs/{job['id']}").json()["state"] == "failed")
    assert client.get(f"/api/jobs/{job['id']}/gcode").status_code == 409


def test_token_is_required(client: TestClient) -> None:
    client.headers.pop("Authorization")
    assert client.get("/api/presets").status_code == 401
    assert send(client, "a.stl", b"x").status_code == 401
    assert client.get("/api/presets", params={"token": "jeton-de-test-0123456789"}).status_code == 200
    # Le jeton dans l'adresse ne suffit pas pour agir.
    assert client.post("/api/printer/pause", params={"token": "jeton-de-test-0123456789"}).status_code == 401


def test_custom_preset(client: TestClient) -> None:
    def add(data: object) -> int:
        return client.post("/api/presets", data={"kind": "filament"}, files={"file": ("p.json", json.dumps(data))}).status_code

    assert add({"name": "Mon PLA", "inherits": "Elegoo PLA @ECC2", "nozzle_temperature": ["205"]}) == 200
    assert add({"name": "Orphelin", "inherits": "Inconnu"}) == 404
    assert add({"name": "Elegoo PLA @ECC2"}) == 400
    names = [f["name"] for f in client.get("/api/presets").json()["filament"]]
    assert names[0] == "Mon PLA" and "Orphelin" not in names


@pytest.mark.parametrize(("name", "title", "expected"), [
    ("Pièce été.stl", "", "Piece ete.gcode"),
    ("圣诞摩天轮套卡.3mf", "Christmas Ferris Wheel - 180 mm", "Christmas Ferris Wheel - 180 mm.gcode"),
    ("圣诞.3mf", "", "piece.gcode"),
    ("../../x\r\nA: b.stl", "", "x_A_ b.gcode"),
])
def test_gcode_names_are_safe(name: str, title: str, expected: str) -> None:
    assert gcode_name(name, title) == expected


@pytest.mark.parametrize(("name", "materials", "expected"), [
    ("Support.stl", ["TPU"], "Support_TPU.gcode"),
    ("Support.stl", ["PLA", "PLA", "PETG"], "Support_PLA+PETG.gcode"),
    ("Support tpu.stl", ["TPU"], "Support tpu.gcode"),
    ("Support TPU95A.stl", ["TPU"], "Support TPU95A.gcode"),
    ("Support PLA.stl", ["PLA", "PETG"], "Support PLA_PETG.gcode"),
    ("Support PLA-CF.stl", ["PLA"], "Support PLA-CF_PLA.gcode"),
    ("Plaque.stl", ["PLA"], "Plaque_PLA.gcode"),
    ("圣诞.3mf", ["PLA"], "piece_PLA.gcode"),
    ("a" * 200 + ".stl", ["PETG"], "a" * 75 + "_PETG.gcode"),
])
def test_gcode_names_tell_the_material(name: str, materials: list[str], expected: str) -> None:
    assert gcode_name(name, "", materials) == expected
