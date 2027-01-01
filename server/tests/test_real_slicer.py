"""Tranchage avec le vrai ElegooSlicer. Ignoré si SLICER_DIR est absent.

PROJECT_3MF peut désigner un projet multicolore à ajouter au contrôle.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import struct
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import bambu, mesh
from app.main import create_app
from app.presets import PresetStore
from app.slicer import read_config
from tests.bambu_project import bambu_project, family_project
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
    assert job["gcode_name"] == "cube_PLA.gcode"
    assert job["details"] == {
        "filament": "Elegoo PLA", "profile": "0.20mm Standard", "layer": "0.2", "walls": "5", "infill": "37%", "supports": "yes",
        "nozzle": "210", "bed": "60"}
    assert real.get(f"/api/jobs/{job['id']}/thumbnail").content.startswith(b"\x89PNG")
    assert b"; thumbnail begin 144x144" in real.get(f"/api/jobs/{job['id']}/gcode").content[:100_000]


def test_bambu_project(real: TestClient) -> None:
    """Un projet H2C multicolore : choix de l'auteur gardés, tout le reste d'Elegoo."""
    data = bambu_project(paint=[1, 2, 3, 4, 2, 3], object_settings={"wall_loops": "5"})
    job, config = run(real, "bambu.3mf", data, plate="textured")
    assert job["warnings"] == [] and job["tools"] == [0, 1, 2, 3]
    assert (config["layer_height"], config["sparse_infill_pattern"], config["wall_loops"]) == ("0.16", "gyroid", "3")
    assert config["printer_settings_id"].startswith("Elegoo") and config["enable_prime_tower"] == "1"
    gcode = real.app.state.jobs.gcode(job["id"])[0].read_text(errors="replace")
    assert "CC2_START_GCODE" in gcode and "M620" not in gcode and "M1002" not in gcode
    x0, y0, x1, y1 = job["area"]
    assert 0 < x0 < x1 < 256 and 0 < y0 < y1 < 256
    # La pièce est mesurée même sans le nivellement complet.
    start = gcode[gcode.index("CC2_START_GCODE"):gcode.index(";LAYER:0")]
    assert start.count("BED_MESH_CALIBRATE ") == 1 and "FROM_SLICER" not in start
    assert start.index("G180 S7") < start.index("G180 S8\nBED_MESH_PROFILE LOAD=ADAPTIVE\nM400\n")


def convert(client: TestClient, model: dict, tray: int, unused: tuple[int, ...] = (), **wanted: object) -> tuple[dict, dict[str, str], str]:
    """Tranche une pièce convertie, avec la même bobine pour chaque couleur, sauf celles que le plateau n'utilise pas."""
    trays = client.app.state.trays
    trays.store.remember_trays([{
        "canvas_id": 0, "tray_id": i, "label": f"A{i + 1}", "loaded": True, "active": False,
        "material": m, "name": m, "brand": "ELEGOO", "colour": "#FFFFFF"} for i, m in enumerate(("PETG", "ABS", "PLA"))])
    count = len(model["filaments"]) or 1
    body = {"model_id": model["id"], "plate": "textured", "trays": [None if i in unused else tray for i in range(count)], "conversion": wanted}
    if model["kind"] == "stl":
        body["process"] = "0.20mm Standard @Elegoo CC2 0.4 nozzle"
    job = client.post("/api/jobs", json=body).json()
    wait_until(lambda: client.get(f"/api/jobs/{job['id']}").json()["state"] in ("done", "failed"), 300)
    job = client.get(f"/api/jobs/{job['id']}").json()
    assert job["state"] == "done", job
    path = client.app.state.jobs.gcode(job["id"])[0]
    return job, read_config(path), path.read_text(errors="replace")


def test_four_colours_to_tpu(real: TestClient) -> None:
    """Tout sort d'une seule bobine, sans passer par le CANVAS."""
    data = bambu_project(paint=[1, 2, 3, 4, 2, 3], object_settings={"extruder": "3"})
    model = real.post("/api/models", files={"file": ("bambu.3mf", data)}).json()
    job, config, gcode = convert(real, model, 99, material="TPU", firmness="firm")
    assert job["warnings"] == [] and job["tools"] == [0] and job["stats"]["filament_changes"] == 0
    assert (config["wall_loops"], config["sparse_infill_density"], config["sparse_infill_pattern"]) == ("4", "30%", "gyroid")
    assert config["layer_height"] == "0.16" and set(config["filament_type"].split(";")) == {"TPU"}
    assert job["gcode_name"] == "bambu_TPU.gcode"
    assert (job["details"]["conversion"], job["details"]["bed"], job["details"]["walls"]) == ("TPU", "35", "4")
    assert "M104 S225" in gcode or "M109 S225" in gcode
    assert gcode.count("\nM6211 ") == 1 and "CANVAS_SET_COLOR_TABLE T= CHANNEL=\nM6211 A1 " in gcode


def test_a_part_of_the_third_colour_to_tpu(real: TestClient) -> None:
    """Les autres couleurs du projet n'ont pas de bobine : la pièce, ramenée à la 1re, doit quand même partir."""
    model = real.post("/api/models", files={"file": ("bambu.3mf", bambu_project(object_settings={"extruder": "3"}))}).json()
    job, config, _ = convert(real, model, 99, unused=(0, 1, 3), material="TPU")
    assert job["tools"] == [0] and set(config["filament_type"].split(";")) == {"TPU"}
    assert real.get(f"/api/jobs/{job['id']}/launch").json().get("warnings") == []


def test_abs_and_tpu_projects_to_pla(real: TestClient) -> None:
    """Rien de l'ancienne matière ne reste dans le G-code."""
    def project(material: str, **settings: str) -> dict:
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(bambu_project())) as src, zipfile.ZipFile(out, "w") as dst:
            for name in src.namelist():
                data = src.read(name)
                if name == "Metadata/project_settings.config":
                    config = json.loads(data)
                    config.update(settings, filament_type=[material] * len(config["filament_colour"]))
                    data = json.dumps(config).encode()
                dst.writestr(name, data)
        return real.post("/api/models", files={"file": ("a.3mf", out.getvalue())}).json()

    job, config, _ = convert(real, project("ABS", brim_type="outer_only", brim_width="10", draft_shield="enabled"), 2, material="PLA")
    assert job["warnings"] == [] and (config["brim_type"], config["draft_shield"]) == ("auto_brim", "disabled")
    assert set(config["filament_type"].split(";")) == {"PLA"}
    slow = project("TPU", outer_wall_speed=["30"], inner_wall_speed=["30"], sparse_infill_speed=["30"], sparse_infill_density="8%", wall_loops="1")
    job, config, _ = convert(real, slow, 2, material="PLA")
    assert job["warnings"] == [] and (config["wall_loops"], config["sparse_infill_density"]) == ("2", "15%")
    assert float(config["outer_wall_speed"]) > 100 and float(config["sparse_infill_speed"]) > 100


def test_stl_to_petg_and_abs(real: TestClient) -> None:
    model = real.post("/api/models", files={"file": ("a.stl", box(120, 40, 6))}).json()
    job, config, gcode = convert(real, model, 0, material="PETG")
    assert job["warnings"] == [] and "CANVAS_SET_COLOR_TABLE" not in gcode
    assert (config["wall_loops"], config["sparse_infill_pattern"], config["reduce_crossing_wall"]) == ("3", "gyroid", "1")
    assert config["support_top_z_distance"] == "0.3"
    narrow = job["area"]
    job, config, _ = convert(real, model, 1, material="ABS", infill=100)
    assert job["warnings"] == [] and (config["brim_type"], config["brim_width"]) == ("outer_only", "8")
    assert (config["sparse_infill_density"], config["sparse_infill_pattern"]) == ("100%", "rectilinear")
    # La bordure est bien posée autour de la pièce.
    assert narrow[0] - job["area"][0] == pytest.approx(8, abs=1.5)


def test_bambu_second_plate(real: TestClient) -> None:
    job, _ = run(real, "deux.3mf", bambu_project(plates=3), plate="textured", plate_index=3)
    x0, y0, x1, y1 = job["area"]
    assert ((x0 + x1) / 2, (y0 + y1) / 2) == pytest.approx((128, 128), abs=1)


def test_bambu_part_too_big(real: TestClient) -> None:
    """300 mm tiennent sur une H2C, pas sur la Carbon 2."""
    model = real.post("/api/models", files={"file": ("grand.3mf", bambu_project(size=300))}).json()
    job = real.post("/api/jobs", json={"model_id": model["id"], "plate": "textured", "filaments": [PLA] * 4}).json()
    wait_until(lambda: real.get(f"/api/jobs/{job['id']}").json()["state"] in ("done", "failed"), 300)
    job = real.get(f"/api/jobs/{job['id']}").json()
    assert job["state"] == "failed"
    assert "trop grande" in job["error"]


@pytest.mark.parametrize(("printer", "bed", "zero"), [
    ("Elegoo Centauri 2", (256, 256), (0, 0)), ("Elegoo Centauri Carbon", (256, 256), (0, 0)),
    ("Elegoo Neptune 4 Pro", (230, 235), (0, 0)), ("Elegoo Neptune 4 Max", (426, 426), (0, 0)),
    ("FLSun V400", (300, 300), (150, 150)),
])
def test_project_of_another_printer(real: TestClient, slicer_dir: Path, printer: str, bed, zero) -> None:
    """Les vrais profils de l'autre machine, tels qu'ElegooSlicer les écrit dans un projet."""
    settings = other_printer(slicer_dir, printer)
    data = family_project(printer, bed, zero, paint=[1, 2, 3, 4, 2, 3], plates=2, **settings, wall_loops="4")
    job, config = run(real, "autre.3mf", data, plate="textured", plate_index=2)
    # Le projet fabriqué ne contient pas d'image de son deuxième plateau : le serveur la dessine.
    assert job["warnings"] == [] and job["tools"] == [0, 1, 2, 3]
    assert (config["wall_loops"], config["sparse_infill_pattern"], config["infill_anchor"]) == ("4", "gyroid", "300%")
    assert config["printer_settings_id"].startswith("Elegoo Centauri Carbon 2 ")
    assert set(config["filament_settings_id"].replace('"', "").split(";")) == {PLA}
    gcode = real.app.state.jobs.gcode(job["id"])[0].read_text(errors="replace")
    assert "CC2_START_GCODE" in gcode and "AUTRE" not in gcode
    x0, y0, x1, y1 = job["area"]
    assert 0 < x0 < x1 < 256 and 0 < y0 < y1 < 256
    # Vitesses et débits : jamais au-dessus du profil de la Carbon 2, ni du créateur.
    standard = real.app.state.jobs.presets.closest_process("0.2")
    for key in bambu.FLOWS & set(settings):
        assert float(config[key]) <= min(float(settings[key]), float(standard.get(key) or 1)) + 1e-6, key
    for key in bambu.SPEEDS & set(standard):
        used, limit = bambu.speed(config, key), bambu.speed(standard, key)
        assert used is None or limit is None or used <= limit + 0.01, key


def other_printer(slicer_dir: Path, printer: str) -> dict:
    """Le profil d'impression d'une autre imprimante Elegoo, fusionné ; rien pour une autre marque."""
    machine = f"{printer} 0.4 nozzle"
    store = PresetStore(slicer_dir / "resources" / "profiles", Path("/absent"), machine)
    if not store.compatible("process"):
        return {}
    process = store.closest_process("0.2")
    return {k: v for k, v in process.items() if k in bambu.SPEEDS | bambu.FLOWS}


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


@pytest.mark.parametrize("code", ["085", "80003", "8006", "0806", "0086"])
def test_painted_zone_is_drawn_where_it_is_printed(real: TestClient, tmp_path: Path, code: str) -> None:
    """La vue 3D découpe les triangles peints comme le slicer : on compare au dessus de la pièce imprimée."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(bambu_project(size=40))) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            text = src.read(name)
            if name == "3D/3dmodel.model":
                text = text.replace(b'v1="1" v2="5" v3="7"/>', f'v1="1" v2="5" v3="7" paint_color="{code}"/>'.encode())
            dst.writestr(name, text)
    path = tmp_path / "peint.3mf"
    path.write_bytes(out.getvalue())
    found = mesh.from_project(path, 1)
    corners = [(found.points[3 * i] + 128, found.points[3 * i + 1] + 128) for i in found.triangles[1]]
    zone = [corners[i:i + 3] for i in range(0, len(corners), 3)]

    def inside(x: float, y: float) -> bool:
        for a, b, c in zone:
            sides = [(q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]) for p, q in ((a, b), (b, c), (c, a))]
            if min(sides) >= 0 or max(sides) <= 0:
                return True
        return False

    model = real.post("/api/models", files={"file": ("peint.3mf", out.getvalue())}).json()
    real.app.state.trays.store.remember_trays([{
        "canvas_id": 0, "tray_id": i, "label": f"A{i + 1}", "loaded": True, "active": False,
        "material": "PLA", "name": "PLA", "brand": "ELEGOO", "colour": c} for i, c in enumerate(("#FFFFFF", "#FF0000"))])
    job = real.post("/api/jobs", json={"model_id": model["id"], "plate": "textured", "trays": [0, 1, 0, 0]}).json()
    wait_until(lambda: real.get(f"/api/jobs/{job['id']}").json()["state"] in ("done", "failed"), 300)
    jobs = real.app.state.jobs
    lengths = {(tool, there): 0.0 for tool in (0, 1) for there in (True, False)}
    tool, kind, x, y, z = 0, "", 0.0, 0.0, 0.0
    for line in jobs.gcode(job["id"])[0].read_text(errors="replace").splitlines():
        if re.fullmatch(r"T\d", line):
            tool = int(line[1:])
        elif line.startswith(";TYPE:"):
            kind = line[6:]
        elif line.startswith("G1 "):
            v = {k: float(n) for k, n in re.findall(r"([XYZE])(-?[\d.]+)", line)}
            nx, ny, z = v.get("X", x), v.get("Y", y), v.get("Z", z)
            if v.get("E", 0) > 0 and kind == "Top surface" and z > 39.9:
                for k in range(20):
                    f = (k + 0.5) / 20
                    lengths[(tool, inside(x + (nx - x) * f, y + (ny - y) * f))] += math.dist((x, y), (nx, ny)) / 20
            x, y = nx, ny
    assert lengths[(1, True)] > 100
    assert lengths[(1, False)] < 0.25 * lengths[(1, True)] and lengths[(0, True)] < 0.25 * lengths[(1, True)]
    # Le tranchage a laissé la version légère, avec ses deux couleurs.
    assert jobs.light_shape(job["id"]).stat().st_size < 5000


def test_slow_author_is_never_sped_up(real: TestClient) -> None:
    """Dans le G-code lui-même : déplacements et surface du dessus."""
    def travel_and_top(**settings: object) -> tuple[dict[str, str], float, float]:
        data = family_project("Elegoo Centauri Carbon", gap_fill_target="everywhere", **settings)
        job, config = run(real, "lent.3mf", data, plate="textured")
        kind, fastest, feed, top = "", 0.0, 0.0, 0.0
        for line in real.app.state.jobs.gcode(job["id"])[0].read_text(errors="replace").splitlines():
            if line.startswith(";TYPE:"):
                kind = line[6:]
            elif line.startswith("G1 "):
                v = {k: float(n) for k, n in re.findall(r"([XYEF])(-?[\d.]+)", line)}
                feed = v.get("F", feed)
                if kind and kind != "Custom" and "X" in v and "E" not in v:
                    fastest = max(fastest, feed / 60)
                if kind == "Top surface" and "X" in v:
                    top += max(v.get("E", 0), 0)
        return config, fastest, top

    config, fastest, top = travel_and_top(travel_speed="200", top_solid_infill_flow_ratio="1")
    assert (config["travel_speed"], config["top_solid_infill_flow_ratio"]) == ("200", "1")
    assert fastest <= 200.5
    config, fastest, more = travel_and_top(travel_speed="900", top_solid_infill_flow_ratio="2")
    standard = real.app.state.jobs.presets.closest_process("0.2")
    assert config["travel_speed"] == standard["travel_speed"] and 200 < fastest <= float(standard["travel_speed"]) + 0.5
    assert more / top == pytest.approx(float(standard["top_solid_infill_flow_ratio"]), abs=0.01)


def test_slicing_for_later_without_a_spool(real: TestClient) -> None:
    """Un projet en quatre couleurs, un STL en TPU : aucune bobine, imprimante éteinte."""
    data = bambu_project(paint=[1, 2, 3, 4, 2, 3], filament_type=["PETG"] * 4)
    job, config = run(real, "boite.3mf", data, plate="textured", save=True, filaments=None)
    assert job["state"] == "done", job.get("error")
    assert job["tools"] == [0, 1, 2, 3] and job["gcode_name"] == "boite_PETG.gcode"
    assert config["filament_colour"] == "#FFFFFF;#C12E1F;#000000;#A0A0A0"
    assert job["details"]["nozzle"] == "250" and job["details"]["filament"] == "Elegoo PETG"
    job, _ = run(real, "pied.stl", box(20, 20, 10), plate="textured", save=True, filaments=None, material="TPU", process="0.20mm Standard @Elegoo CC2 0.4 nozzle")
    assert job["state"] == "done", job.get("error")
    assert job["gcode_name"] == "pied_TPU.gcode" and job["details"]["bed"] == "35"
    gcode = real.get(f"/api/jobs/{job['id']}/gcode").text
    assert "CANVAS_SET_COLOR_TABLE T= CHANNEL=" in gcode
