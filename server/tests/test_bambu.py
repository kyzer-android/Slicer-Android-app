from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import bambu, flush, project3mf
from tests.bambu_project import bambu_project

SETTINGS = "Metadata/project_settings.config"
LAYERS = (
    '<custom_gcodes_per_layer><plate><plate_info id="1"/><layer top_z="1" type="1" extruder="1" extra="" gcode="M400 U1"/>'
    '<layer top_z="2" type="2" extruder="2" extra="" gcode="tool_change"/>'
    '<layer top_z="3" type="4" extruder="1" extra="M620" gcode="M620 S1A"/></plate></custom_gcodes_per_layer>')


def convert(client: TestClient, tmp_path: Path, data: bytes, count: int = 4) -> tuple[dict, list[str], zipfile.ZipFile]:
    presets = client.app.state.jobs.presets
    source, target = tmp_path / "source.3mf", tmp_path / "cible.3mf"
    source.write_bytes(data)
    pla = presets.require("filament", "Elegoo PLA @ECC2")
    config, warnings = project3mf.prepare(
        source, target, presets, [pla] * count, "textured", ["#FFFFFF", "#000000", "#FF0000", "#00FF00"][:count], {})
    archive = zipfile.ZipFile(target)
    assert json.loads(archive.read(SETTINGS)) == config
    return config, warnings, archive


def test_author_choices_are_kept_and_the_rest_is_elegoo(client: TestClient, tmp_path: Path) -> None:
    config, _, archive = convert(client, tmp_path, bambu_project())
    assert (config["layer_height"], config["wall_loops"], config["sparse_infill_density"]) == ("0.16", "3", "22%")
    assert (config["sparse_infill_pattern"], config["top_surface_pattern"]) == ("gyroid", "monotonicline")
    assert config["only_one_wall_top"] == "1"
    assert config["printer_model" if "printer_model" in config else "printer_settings_id"].startswith("Elegoo")
    # Ni vitesse, ni G-code, ni valeur « automatique » de Bambu.
    for key in ("outer_wall_speed", "machine_start_gcode", "machine_max_speed_x", "tree_support_wall_count",
                "raft_first_layer_expansion", "ensure_vertical_shell_thickness"):
        assert key not in config
    assert config["nozzle_temperature"] == ["210"] * 4
    everything = b"".join(archive.read(n) for n in archive.namelist())
    assert b"M620" not in everything and b"M1002" not in everything
    assert b'"Application">ElegooSlicer-' in archive.read("3D/3dmodel.model")
    assert b"filament_maps" not in archive.read("Metadata/model_settings.config")


def test_object_settings_are_filtered_too(client: TestClient, tmp_path: Path) -> None:
    _, _, archive = convert(client, tmp_path, bambu_project(
        object_settings={"wall_loops": "6", "outer_wall_speed": "500", "raft_first_layer_expansion": "-1"}))
    xml = archive.read("Metadata/model_settings.config").decode()
    assert 'key="wall_loops" value="6"' in xml and 'key="extruder" value="1"' in xml
    assert "outer_wall_speed" not in xml and "raft_first" not in xml


def test_only_pauses_and_colour_changes_survive(client: TestClient, tmp_path: Path) -> None:
    _, warnings, archive = convert(client, tmp_path, bambu_project(layer_gcode=LAYERS))
    xml = archive.read("Metadata/custom_gcode_per_layer.xml").decode()
    assert 'gcode="M600"' in xml and 'gcode="tool_change"' in xml and "M620" not in xml
    assert len(warnings) == 1


def test_parts_stay_centred_on_each_plate(client: TestClient, tmp_path: Path) -> None:
    _, _, archive = convert(client, tmp_path, bambu_project(plates=3))
    moved = re.findall(r'transform="1 0 0 0 1 0 0 0 1 (\S+) (\S+) 0"', archive.read("3D/3dmodel.model").decode())
    # Plateaux de 256 mm espacés d'un cinquième, sur deux colonnes.
    assert [float(v) for p in moved for v in p] == pytest.approx([128, 128, 128 + 307.2, 128, 128, 128 - 307.2])


def test_used_filaments(client: TestClient) -> None:
    def used(data: bytes) -> list[list[int]]:
        return client.post("/api/models", files={"file": ("a.3mf", data)}).json()["used_filaments"]

    assert used(bambu_project()) == [[0]]
    assert used(bambu_project(paint=[1, 1, 3, 0, 0, 0])) == [[0, 2]]
    assert used(bambu_project(enable_support="1", support_interface_filament="4")) == [[0, 3]]
    assert used(bambu_project(layer_gcode=LAYERS)) == [[0, 1]]
    assert project3mf.painted_filaments("4") == {1}
    assert project3mf.painted_filaments("1C0C843") == {1, 2, 3, 4}  # triangle redécoupé en quatre


def test_other_nozzle_is_named(client: TestClient) -> None:
    response = client.post("/api/models", files={"file": ("a.3mf", bambu_project(nozzle_diameter=["0.6", "0.6"]))})
    assert response.status_code == 422
    assert response.json()["nozzle_wanted"] == "0.6"


def test_translate() -> None:
    assert bambu.translate("wall_loops", ["4", "4", "4"]) == "4"
    assert bambu.translate("raft_first_layer_expansion", "-1") is None
    assert bambu.translate("xy_hole_compensation", "-0.1") == "-0.1"
    assert bambu.translate("sparse_infill_pattern", "motif inconnu") is None
    assert bambu.translate("layer_height", "0.2; M620") is None


def test_purge_matches_the_slicer() -> None:
    """Valeurs relevées dans un projet enregistré par ElegooSlicer 1.5.3.5."""
    expected = [0, 388, 602, 337, 200, 0, 586, 342, 187, 270, 0, 230, 177, 265, 554, 0]
    assert flush.matrix(["#282929", "#CA263B", "#FFF6E4", "#237A55"], {}) == [str(v) for v in expected]
    assert flush.volume("#000", "#FFFFFF80", {("#FFFFFF", "#FFFFFF"): 42}) == 42
