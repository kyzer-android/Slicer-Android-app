"""Tranchage avec le vrai ElegooSlicer. Ignoré si SLICER_DIR est absent.

PROJECT_3MF peut désigner un projet multicolore à ajouter au contrôle.
"""

from __future__ import annotations

import json
import os
import struct
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.slicer import read_config
from tests.conftest import TOKEN, wait_until

PLA = "Elegoo PLA @ECC2"


def box(x: float, y: float, z: float) -> bytes:
    v = [(a, b, c) for a in (0, x) for b in (0, y) for c in (0, z)]
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    body = b"".join(struct.pack("<12fH", 0, 0, 0, *(n for i in f for n in v[i]), 0) for f in faces)
    return b"\0" * 80 + struct.pack("<I", len(faces)) + body


@pytest.fixture
def real(settings, slicer_dir: Path):
    app = create_app(replace(
        settings, slicer_bin=slicer_dir / "AppRun", system_profiles=slicer_dir / "resources" / "profiles"))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        yield client


def run(client: TestClient, name: str, data: bytes, **request: object) -> tuple[dict, dict[str, str]]:
    model = client.post("/api/models", files={"file": (name, data)}).json()
    request.setdefault("filaments", [f["suggested"] for f in model["filaments"]])
    response = client.post("/api/jobs", json={"model_id": model["id"], **request})
    assert response.status_code == 202, response.text
    url = f"/api/jobs/{response.json()['id']}"
    wait_until(lambda: client.get(url).json()["state"] in ("done", "failed"), 300)
    job = client.get(url).json()
    assert job["state"] == "done", job
    return job, read_config(client.app.state.jobs.gcode(job["id"])[0])


def test_stl(real: TestClient) -> None:
    job, config = run(
        real, "cube.stl", box(30, 20, 10), plate="textured", process="0.20mm Standard @Elegoo CC2 0.4 nozzle",
        filaments=[PLA], overrides={"infill": 37, "walls": 5, "supports": True})
    assert job["warnings"] == []
    assert (config["sparse_infill_density"], config["wall_loops"], config["enable_support"]) == ("37%", "5", "1")
    assert config["curr_bed_type"] == "Textured PEI Plate"
    assert job["stats"]["layers"] == 50 and job["stats"]["print_time_s"] > 60
    assert real.get(f"/api/jobs/{job['id']}/thumbnail").content.startswith(b"\x89PNG")
    assert b"; thumbnail begin 144x144" in real.get(f"/api/jobs/{job['id']}/gcode").content[:100_000]


def test_project(real: TestClient) -> None:
    path = os.environ.get("PROJECT_3MF")
    if not path:
        pytest.skip("PROJECT_3MF absent")
    job, config = run(real, "圣诞.3mf", Path(path).read_bytes(), plate="smooth")
    assert job["warnings"] == []
    assert config["enable_prime_tower"] == "1"
    assert set(config["filament_settings_id"].replace('"', "").split(";")) == {PLA}
    assert all(grams > 0 for grams in job["stats"]["filament_g_by_slot"])

    # Aucun réglage de l'ancien filament ne doit rester : on compare à un STL.
    _, reference = run(
        real, "cube.stl", box(30, 20, 10), plate="smooth", process="0.20mm Standard @Elegoo CC2 0.4 nozzle",
        filaments=[PLA])
    with zipfile.ZipFile(path) as archive:
        settings = json.loads(archive.read("Metadata/project_settings.config"))
    count = len(settings["filament_colour"])
    per_filament = {k for k, v in settings.items() if isinstance(v, list) and len(v) == count}
    # Couleurs voulues, numéros d'ordre, géométrie du plateau et valeurs vides.
    ignored = {
        "filament_colour", "filament_multi_colour", "filament_colour_type", "filament_self_index",
        "default_filament_colour", "filament_notes", "filament_change_extrusion_role_gcode",
        "volumetric_speed_coefficients", "bed_exclude_area", "bed_texture_area", "printable_area",
    }
    different = {
        key: (config[key], reference[key]) for key in sorted(per_filament - ignored)
        if key in config and key in reference
        and config[key] not in (sep.join([reference[key]] * count) for sep in (",", ";"))
    }
    assert not different, json.dumps(different, indent=1)
