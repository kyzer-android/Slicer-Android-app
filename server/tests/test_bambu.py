from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import bambu, flush, project3mf
from tests.bambu_project import bambu_project, family_project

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
        source, target, presets, "Elegoo Centauri Carbon 2", [pla] * count, "textured", ["#FFFFFF", "#000000", "#FF0000", "#00FF00"][:count], {})
    archive = zipfile.ZipFile(target)
    assert json.loads(archive.read(SETTINGS)) == config
    return config, warnings, archive


def test_author_choices_are_kept_and_the_rest_is_elegoo(client: TestClient, tmp_path: Path) -> None:
    config, _, archive = convert(client, tmp_path, bambu_project())
    assert (config["layer_height"], config["wall_loops"], config["sparse_infill_density"]) == ("0.16", "3", "22%")
    assert (config["sparse_infill_pattern"], config["top_surface_pattern"]) == ("gyroid", "monotonicline")
    assert config["only_one_wall_top"] == "1"
    assert config["printer_model" if "printer_model" in config else "printer_settings_id"].startswith("Elegoo")
    # Ni G-code, ni valeur « automatique » de Bambu.
    for key in ("machine_start_gcode", "machine_max_speed_x", "tree_support_wall_count",
                "raft_first_layer_expansion"):
        assert key not in config
    assert config["nozzle_temperature"] == ["210"] * 4
    everything = b"".join(archive.read(n) for n in archive.namelist())
    assert b"M620" not in everything and b"M1002" not in everything
    assert b'"Application">ElegooSlicer-' in archive.read("3D/3dmodel.model")
    assert b"filament_maps" not in archive.read("Metadata/model_settings.config")


PROCESS = {
    "outer_wall_speed": ["160"], "inner_wall_speed": ["200"], "default_acceleration": ["10000"], "wipe_speed": "100%",
    "outer_wall_acceleration": ["5000"], "inner_wall_acceleration": ["0"], "gap_infill_speed": ["250"],
    "overhang_1_4_speed": ["0"], "overhang_2_4_speed": ["50"], "overhang_3_4_speed": ["30"]}


def test_slower_speeds_of_the_author_win() -> None:
    slow = {
        "outer_wall_speed": ["60", "60"], "inner_wall_speed": ["120"], "default_acceleration": ["4000"],
        "outer_wall_acceleration": ["50%"], "inner_wall_acceleration": ["0"], "overhang_1_4_speed": ["0"],
        "overhang_2_4_speed": ["50%"], "small_perimeter_speed": ["50%"], "wipe_speed": "80%"}
    assert bambu.author_speeds(slow, PROCESS) == {
        "outer_wall_speed": "60", "inner_wall_speed": "120", "default_acceleration": "4000",
        "outer_wall_acceleration": "2000", "inner_wall_acceleration": "4000", "overhang_1_4_speed": "60",
        "overhang_2_4_speed": "30", "small_perimeter_speed": "30", "wipe_speed": "80%"}


def test_elegoo_speeds_are_never_exceeded() -> None:
    fast = {
        "outer_wall_speed": ["200"], "default_acceleration": ["20000"], "gap_infill_speed": ["0"],
        "overhang_1_4_speed": ["0"], "overhang_2_4_speed": ["0"], "overhang_3_4_speed": ["80%"]}
    assert bambu.author_speeds(fast, PROCESS) == {
        "outer_wall_speed": "160", "default_acceleration": "10000",
        "overhang_1_4_speed": "0", "overhang_2_4_speed": "50", "overhang_3_4_speed": "30"}


def test_author_cooling_needs_the_same_material(client: TestClient, tmp_path: Path) -> None:
    config, _, _ = convert(client, tmp_path, bambu_project(
        filament_type=["PLA", "PETG", "PLA", "PLA"], filament_self_index=["1", "1", "2", "2", "3", "3", "4", "4"],
        additional_cooling_fan_speed=["70", "71", "72", "73"], fan_min_speed=["100"] * 4,
        slow_down_layer_time=["8", "8", "2", "2"], slow_down_min_speed=["10", "10", "11", "11", "30", "30", "12", "12"]))
    assert config["additional_cooling_fan_speed"] == ["70", "0", "72", "73"]
    assert config["fan_min_speed"] == ["100", "50", "100", "100"]
    # Le plus prudent des deux : jamais moins de temps par couche que chez Elegoo.
    assert config["slow_down_layer_time"] == ["8", "4", "4", "4"]
    assert config["slow_down_min_speed"] == ["10", "20", "20", "12"]


def test_creator_settings_are_described(client: TestClient) -> None:
    data = bambu_project(outer_wall_speed=["60"], inner_wall_speed=["300"], additional_cooling_fan_speed=["70"] * 4)
    creator = client.post("/api/models", files={"file": ("a.3mf", data)}).json()["creator"]
    assert creator["speeds"] == [
        {"label": "Paroi extérieure", "unit": "mm/s", "used": 60, "author": 60, "standard": 160},
        {"label": "Paroi intérieure", "unit": "mm/s", "used": 200, "author": 300, "standard": 200}]
    assert creator["cooling"][1] == {"slot": 1, "min": None, "max": None, "auxiliary": 70, "nozzle": 220}


def test_spool_reserved_for_a_part_of_the_model(client: TestClient, tmp_path: Path) -> None:
    config, _, _ = convert(client, tmp_path, bambu_project(wall_filament="3", sparse_infill_filament="1"))
    assert config["outer_wall_filament_id"] == config["inner_wall_filament_id"] == "3"
    assert "sparse_infill_filament_id" not in config and "wall_filament" not in config
    model = client.post("/api/models", files={"file": ("a.3mf", bambu_project(wall_filament="3"))}).json()
    assert model["used_filaments"] == [[0, 2]]


def test_object_settings_are_filtered_too(client: TestClient, tmp_path: Path) -> None:
    _, _, archive = convert(client, tmp_path, bambu_project(
        inner_wall_speed=["90"], object_settings={
            "wall_loops": "6", "outer_wall_speed": "500", "inner_wall_speed": "70,70", "sparse_infill_speed": "nil",
            "wall_filament": "2", "raft_first_layer_expansion": "-1"}))
    xml = archive.read("Metadata/model_settings.config").decode()
    assert 'key="wall_loops" value="6"' in xml and 'key="extruder" value="1"' in xml
    assert 'key="inner_wall_speed" value="70"' in xml and 'key="inner_wall_filament_id" value="2"' in xml
    assert "500" not in xml and "nil" not in xml and "raft_first" not in xml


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


@pytest.mark.parametrize(("printer", "bed", "zero", "application"), [
    ("Elegoo Centauri 2", (256, 256), (0, 0), "ElegooSlicer-1.5.3.5"),
    ("Elegoo Centauri Carbon", (256, 256), (0, 0), "ElegooSlicer-1.3.2.9"),
    ("Elegoo Neptune 4 Max", (426, 426), (0, 0), "ElegooSlicer-1.1.0"),
    ("Creality K1", (220, 220), (0, 0), "BambuStudio-2.3.0-orca"),
    ("FLSun V400", (300, 300), (150, 150), "OrcaSlicer-2.3.1"),
])
def test_project_of_another_printer(
    client: TestClient, tmp_path: Path, printer: str, bed: tuple[int, int], zero: tuple[int, int], application: str,
) -> None:
    data = family_project(printer, bed, zero, application=application, plates=2, outer_wall_speed=["60"], inner_wall_speed=["900"])
    model = client.post("/api/models", files={"file": ("a.3mf", data)}).json()
    assert (model["converted"], model["source_printer"], model["wall_loops"]) == (True, printer, "3")
    assert [(s["used"], s["author"]) for s in model["creator"]["speeds"]] == [(60, 60), (200, 900)]

    config, warnings, archive = convert(client, tmp_path, data)
    assert warnings == []
    # Les choix du créateur, y compris ceux que Bambu Studio ne connaît pas.
    kept = ("wall_loops", "sparse_infill_pattern", "only_one_wall_top", "infill_anchor", "gap_fill_target")
    assert [config[key] for key in kept] == ["3", "gyroid", "0", "300%", "topbottom"]
    assert (config["outer_wall_speed"], config["inner_wall_speed"]) == ("60", "200")
    # La machine, son G-code et les températures restent ceux de la Carbon 2. Le débit ne monte jamais.
    assert config["printer_settings_id"].startswith("Elegoo Centauri Carbon 2")
    assert config["nozzle_temperature"] == ["210"] * 4
    assert not {"machine_start_gcode", "change_filament_gcode", "travel_speed"} & set(config)
    assert config["print_flow_ratio"] == "1"
    everything = b"".join(archive.read(n) for n in archive.namelist())
    assert b"AUTRE" not in everything and b'"Application">ElegooSlicer-1.5.3.5<' in everything
    moved = re.findall(r'transform="1 0 0 0 1 0 0 0 1 (\S+) (\S+) 0"', archive.read("3D/3dmodel.model").decode())
    assert [float(v) for p in moved for v in p] == pytest.approx([128, 128, 128 + 307.2, 128])
    assert 5 <= float(config["wipe_tower_x"][0]) <= 211 and 5 <= float(config["wipe_tower_y"][0]) <= 211


def test_same_project_is_not_converted(client: TestClient, tmp_path: Path) -> None:
    data = family_project("Elegoo Centauri Carbon 2")
    model = client.post("/api/models", files={"file": ("a.3mf", data)}).json()
    assert (model["converted"], model["creator"]) == (False, None)
    config, _, _ = convert(client, tmp_path, data)
    assert (config["travel_speed"], config["print_flow_ratio"]) == (["900"], "1.2")


def test_spool_reserved_in_an_elegoo_project(client: TestClient, tmp_path: Path) -> None:
    """Sous le nom d'ElegooSlicer, « 1 » désigne vraiment la première bobine."""
    data = family_project("Elegoo Centauri 2", top_surface_filament_id="3", object_settings={
        "extruder": "2", "sparse_infill_filament_id": "1", "infill_anchor": "20%", "travel_speed": "700"})
    model = client.post("/api/models", files={"file": ("a.3mf", data)}).json()
    assert model["used_filaments"] == [[0, 1, 2]]
    config, _, archive = convert(client, tmp_path, data)
    assert config["top_surface_filament_id"] == "3" and "outer_wall_filament_id" not in config
    xml = archive.read("Metadata/model_settings.config").decode()
    assert 'key="sparse_infill_filament_id" value="1"' in xml and 'key="infill_anchor" value="20%"' in xml
    assert "travel_speed" not in xml


def test_unreadable_bed(client: TestClient) -> None:
    data = family_project("Elegoo Centauri 2", printable_area=["rond"])
    model = client.post("/api/models", files={"file": ("a.3mf", data)})
    assert model.status_code == 422 and "plateau" in model.json()["error"]


SLOW = {
    "travel_speed": "250", "initial_layer_travel_speed": "50%", "internal_bridge_speed": "40", "skirt_speed": "20",
    "travel_acceleration": "3000", "bridge_acceleration": "20%", "internal_solid_infill_acceleration": "2500",
    "outer_wall_acceleration": "1000"}


def test_travel_moves_are_never_sped_up() -> None:
    standard = {**PROCESS, "travel_speed": "500", "travel_acceleration": "0", "bridge_speed": "50"}
    assert bambu.author_speeds(SLOW, standard) == {
        "travel_speed": "250", "initial_layer_travel_speed": "125", "internal_bridge_speed": "40", "skirt_speed": "20",
        "travel_acceleration": "3000", "bridge_acceleration": "200", "internal_solid_infill_acceleration": "2500",
        "outer_wall_acceleration": "1000"}
    fast = bambu.author_speeds({"travel_speed": "900", "travel_acceleration": "20000", "skirt_speed": "80"}, standard)
    assert fast == {"travel_speed": "500", "travel_acceleration": "0", "skirt_speed": "50"}


def test_flows_are_never_increased() -> None:
    standard = {"print_flow_ratio": "0.97", "top_solid_infill_flow_ratio": "1.09"}
    author = {"print_flow_ratio": "1", "top_solid_infill_flow_ratio": "1", "bridge_flow": "1.2", "outer_wall_flow_ratio": "0.9"}
    kept = {"print_flow_ratio": "0.97", "top_solid_infill_flow_ratio": "1", "bridge_flow": "1"}
    assert bambu.author_flows(author, standard) == kept
    assert bambu.author_flows({**author, "set_other_flow_ratios": "1"}, standard) == {
        **kept, "outer_wall_flow_ratio": "0.9", "set_other_flow_ratios": "1"}
    assert bambu.author_flows({"print_flow_ratio": "0"}, standard) == {}


def test_flow_and_temperature_are_described() -> None:
    found = bambu.describe(
        {"top_solid_infill_flow_ratio": "1", "filament_colour": ["#000000"], "nozzle_temperature": ["210"]},
        {"top_solid_infill_flow_ratio": "1.09"})
    assert found["speeds"] == [
        {"label": "Débit du dessus", "unit": "%", "used": 100, "author": 100, "standard": pytest.approx(109)}]
    assert found["cooling"][0]["nozzle"] == 210
