"""Conversion d'une pièce dans une autre matière, et impression du TPU sans le CANVAS."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import bambu, project3mf, shape
from app.conversion import plan
from app.errors import AppError
from app.shape import Shape
from app.slicer import forget_canvas
from tests.bambu_project import bambu_project
from tests.fake_printer import FakePrinter
from tests.test_real_slicer import box

BED = bambu.Bed(256, 256, (128, 128))
SMALL = Shape(((-20, -20, 20, 20),))
BIG = Shape(((-60, -20, 60, 20),))
PROJECT = {
    "wall_loops": "2", "sparse_infill_density": "15%", "sparse_infill_pattern": "grid", "enable_support": "1",
    "support_top_z_distance": "0.2", "support_bottom_z_distance": "0", "reduce_crossing_wall": "0"}


def test_petg() -> None:
    found = plan("PETG", "normal", PROJECT, SMALL, BED)
    assert found.settings == {
        "wall_loops": "3", "sparse_infill_pattern": "gyroid", "reduce_crossing_wall": "1", "support_top_z_distance": "0.3"}
    assert {"label": "Écart des supports", "before": "0,2 mm", "after": "0,3 mm"} in found.changes
    # Une pièce plus solide que le minimum garde les choix du créateur.
    assert "wall_loops" not in plan("PETG", "normal", {**PROJECT, "wall_loops": "5"}, SMALL, BED).settings


@pytest.mark.parametrize(("infill", "walls", "size", "wanted"), [
    ("80%", "8", SMALL, ("50%", "6", None)), ("40%", "4", BIG, ("25%", None, "8")), ("15%", "2", BIG, (None, None, "8")),
])
def test_abs(infill, walls, size, wanted) -> None:
    found = plan("ABS", "normal", {**PROJECT, "sparse_infill_density": infill, "wall_loops": walls}, size, BED).settings
    assert (found.get("sparse_infill_density"), found.get("wall_loops"), found.get("brim_width")) == wanted


def test_abs_brim_stays_on_the_bed() -> None:
    wide = Shape(((-122, -20, 122, 20),))
    assert plan("ABS", "normal", PROJECT, wide, BED).settings["brim_width"] == "5"
    full = plan("ABS", "normal", PROJECT, Shape(((-126, -20, 126, 20),)), BED)
    assert "brim_width" not in full.settings and any("décoller" in note for note in full.notes)
    drawn = {**PROJECT, "brim_type": "outer_only", "brim_width": "12"}
    assert "brim_width" not in plan("ABS", "normal", drawn, BIG, BED).settings


def test_tpu_firmness() -> None:
    found = {f: plan("TPU", f, PROJECT, SMALL, BED) for f in ("soft", "normal", "firm")}
    assert [(p.walls, p.infill) for p in found.values()] == [(2, 10), (3, 20), (4, 30)]


def test_special_pieces_and_hand_made_values() -> None:
    vase = plan("TPU", "firm", {**PROJECT, "spiral_mode": "1", "wall_loops": "1", "sparse_infill_density": "0%"}, SMALL, BED)
    assert not {"wall_loops", "sparse_infill_density", "sparse_infill_pattern"} & set(vase.settings)
    hollow = plan("TPU", "normal", {**PROJECT, "sparse_infill_density": "0%"}, SMALL, BED)
    assert hollow.infill == 0 and "sparse_infill_pattern" not in hollow.settings
    solid = plan("PETG", "normal", {**PROJECT, "sparse_infill_density": "100%"}, SMALL, BED).settings
    assert solid["sparse_infill_pattern"] == "rectilinear"  # le gyroïde n'existe pas à 100 %
    chosen = plan("ABS", "normal", PROJECT, SMALL, BED, infill=70, walls=1).settings
    assert (chosen["sparse_infill_density"], chosen["wall_loops"]) == ("70%", "1")
    assert plan("PLA", "normal", PROJECT, BIG, BED).settings == {}


STANDARD = {"support_top_z_distance": "0.2", "support_bottom_z_distance": "0.2", "outer_wall_speed": "160", "bridge_speed": "50"}


def test_what_was_meant_for_the_old_material_is_forgotten() -> None:
    def to(material: str, source: str, **project: str) -> tuple[dict[str, str], list[str]]:
        found = plan(material, "normal", {**PROJECT, **project}, BIG, BED, source=source, standard=STANDARD)
        return found.settings, [f"{c['label']} {c['before']} {c['after']}" for c in found.changes]

    settings, changes = to("PLA", "ASA", brim_type="outer_only", brim_width="10", draft_shield="enabled")
    assert settings == {"brim_type": "auto_brim", "draft_shield": "disabled"}
    assert changes == ["Bordure anti-décollement 10 mm automatique", "Paroi de protection oui non"]
    # Rien à oublier quand la matière ne change pas, est inconnue, ou que le projet n'avait rien réglé.
    assert to("ABS", "ASA", brim_type="outer_only", brim_width="10")[0].get("brim_type") is None
    assert to("PLA", "", brim_type="outer_only")[0] == to("PLA", "PLA-CF", brim_type="outer_only")[0] == to("PLA", "ABS")[0] == {}

    settings, changes = to("PLA", "PETG", support_top_z_distance="0.35", reduce_crossing_wall="1")
    assert settings == {"support_top_z_distance": "0.2", "reduce_crossing_wall": "0"}
    assert changes[0] == "Écart des supports 0,35 mm 0,2 mm"

    settings, _ = to("PLA", "TPU", sparse_infill_density="8%", wall_loops="1")
    assert (settings["sparse_infill_density"], settings["wall_loops"], settings["outer_wall_speed"]) == ("15%", "2", "160")
    assert settings["small_perimeter_speed"] == "50%"
    assert to("PLA", "TPU", sparse_infill_density="0%")[0].get("sparse_infill_density") is None
    # Puis viennent les règles de la nouvelle matière.
    settings, _ = to("PETG", "TPU", sparse_infill_density="8%", wall_loops="1")
    assert (settings["sparse_infill_density"], settings["wall_loops"], settings["sparse_infill_pattern"]) == ("15%", "3", "gyroid")
    assert to("ABS", "PETG", support_top_z_distance="0.35")[0]["brim_width"] == "8"


def test_size_of_an_stl(tmp_path: Path) -> None:
    path = tmp_path / "a.stl"
    path.write_bytes(box(120, 30, 200))
    assert shape.of_stl(path, orient=False).boxes == ((-60, -15, 60, 15),)
    assert shape.of_stl(path, orient=True).boxes == ((-100, -60, 100, 60),)
    path.write_text("solid x\nfacet\nvertex 0 0 0\nvertex 50 0 0\nvertex 0 20 1\nendfacet")
    assert shape.of_stl(path, orient=False).longest == 50


def size_of(data: bytes, plate: int = 1) -> Shape | None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        config = json.loads(archive.read(project3mf.SETTINGS))
        return shape.of_project(archive, config, archive.read(project3mf.MODEL_SETTINGS), plate)


def edit(data: bytes, name: str, *changes: tuple[str, str], add: dict[str, str] | None = None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for item in src.namelist():
            text = src.read(item)
            if item == name:
                for old, new in changes:
                    assert old in text.decode(), old
                    text = text.decode().replace(old, new).encode()
            dst.writestr(item, text)
        for item, text in (add or {}).items():
            dst.writestr(item, text)
    return out.getvalue()


def test_size_of_a_project() -> None:
    data = bambu_project(size=40, plates=3)
    for plate in (1, 2, 3):
        assert size_of(data, plate).boxes == (pytest.approx((-20, -20, 20, 20), abs=0.01),)
    # Tournée de 45° et deux fois plus large.
    turned = edit(bambu_project(size=40), project3mf.MODEL, ("1 0 0 0 1 0 0 0 1", "1.414214 1.414214 0 -1.414214 1.414214 0 0 0 1"))
    assert size_of(turned).longest == pytest.approx(113.14, abs=0.1)


def test_size_with_parts_in_other_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forme des projets Bambu Studio récents : pièces dans des fichiers à part, et un volume de modification."""
    monkeypatch.setattr(shape, "CHUNK", 37)  # balises coupées à chaque lecture
    points = '<vertex x="0" y="0" z="0"/><vertex x="30" y="10" z="5"/>'
    part = f'<model><resources><object id="7" type="model"><mesh><vertices>{points}</vertices></mesh></object>' \
           f'<object id="8" type="model"><mesh><vertices>{points.replace("30", "300")}</vertices></mesh></object></resources></model>'
    whole = bambu_project()
    with zipfile.ZipFile(io.BytesIO(whole)) as archive:
        text = archive.read(project3mf.MODEL).decode()
    mesh = text[text.index("<mesh>"):text.index("</mesh>") + 7]
    data = edit(
        whole, project3mf.MODEL,
        (mesh, '<components><component p:path="/3D/Objects/a.model" objectid="7" transform="1 0 0 0 1 0 0 0 1 5 0 0"/>'
               '<component p:path="/3D/Objects/a.model" objectid="8"/></components>'),
        add={"3D/Objects/a.model": part})
    data = edit(data, project3mf.MODEL_SETTINGS, ("</object>", '<part id="8" subtype="modifier_part"/></object>'))
    assert size_of(data).boxes == (pytest.approx((5, 0, 35, 10)),)


# ── API ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def phone(linked: TestClient, fake: FakePrinter) -> TestClient:
    linked.app.state.printer._full_refresh()
    return linked


def test_advice_for_a_project(phone: TestClient) -> None:
    model = phone.post("/api/models", files={"file": ("a.3mf", bambu_project(size=120))}).json()
    url = f"/api/models/{model['id']}/conversion"
    advice = phone.get(url, params={"material": "ABS"}).json()
    assert (advice["infill"], advice["infill_before"], advice["walls"]) == (22, 22, 3)
    assert {"label": "Bordure anti-décollement", "before": "automatique", "after": "8 mm"} in advice["changes"]
    assert advice["suggested"] == [None] * 4  # aucune bobine d'ABS dans le CANVAS
    assert phone.get(url, params={"material": "PETG"}).json()["suggested"] == [3] * 4
    assert phone.get(url, params={"material": "TPU"}).json()["suggested"] == [99] * 4
    assert phone.get(url, params={"material": "BOIS"}).status_code == 422
    assert phone.get(url, params={"material": "PETG", "plate": 2}).status_code == 400


def test_advice_for_an_stl(phone: TestClient) -> None:
    model = phone.post("/api/models", files={"file": ("a.stl", box(30, 30, 30))}).json()
    params = {"material": "TPU", "firmness": "soft", "process": "0.20mm Standard"}
    advice = phone.get(f"/api/models/{model['id']}/conversion", params=params).json()
    assert (advice["infill"], advice["walls"], advice["suggested"]) == (10, 2, [99])


def project(client: TestClient, *materials: str) -> dict:
    whole = bambu_project()
    with zipfile.ZipFile(io.BytesIO(whole)) as archive:
        text = archive.read(project3mf.SETTINGS).decode()
    data = edit(whole, project3mf.SETTINGS, (text, json.dumps({**json.loads(text), "filament_type": list(materials)})))
    return client.post("/api/models", files={"file": ("a.3mf", data)}).json()


def test_only_spools_of_the_right_material_are_chosen(phone: TestClient) -> None:
    """Le CANVAS simulé contient du PLA (0 et 1), un emplacement vide et du PETG (3)."""
    def suggested(*materials: str) -> list:
        return phone.get(f"/api/models/{project(phone, *materials)['id']}/trays").json()["suggested"]

    assert set(suggested("PLA", "PLA", "PLA", "PLA")) <= {0, 1}
    assert suggested("PETG", "PETG", "PETG", "PETG") == [3] * 4
    assert suggested("ABS", "TPU", "PLA-CF", "PETG") == [None, 99, None, 3]
    assert None not in suggested("", "", "", "")  # matière inconnue : la couleur seule décide


def test_old_material_is_read_from_the_project(phone: TestClient) -> None:
    def advice(*materials: str) -> dict:
        return phone.get(f"/api/models/{project(phone, *materials)['id']}/conversion", params={"material": "PLA"}).json()

    assert advice("TPU", "TPU", "TPU", "TPU")["speeds_reset"] is True
    assert advice("PLA", "PLA", "PLA", "PLA")["speeds_reset"] is False


def test_job_must_use_the_right_spool(phone: TestClient) -> None:
    model = phone.post("/api/models", files={"file": ("a.stl", box(30, 30, 30))}).json()
    body = {"model_id": model["id"], "plate": "textured", "process": "0.20mm Standard", "conversion": {"material": "PETG", "walls": 4}}
    refused = phone.post("/api/jobs", json={**body, "trays": [0]})
    assert refused.status_code == 409 and "convertie en PETG" in refused.json()["error"]
    job = phone.post("/api/jobs", json={**body, "trays": [3]}).json()
    assert job["request"]["settings"]["wall_loops"] == "4"
    project = phone.post("/api/models", files={"file": ("a.3mf", bambu_project())}).json()
    mixed = phone.post("/api/jobs", json={"model_id": project["id"], "plate": "textured", "trays": [0, 99, 0, 0]})
    assert mixed.status_code == 409 and "seule" in mixed.json()["error"]


def test_everything_in_one_colour(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    layers = '<custom_gcodes_per_layer><plate><layer top_z="1" type="2" extruder="2"/><layer top_z="2" type="1" extruder="2"/></plate></custom_gcodes_per_layer>'
    path = tmp_path / "a.3mf"
    path.write_bytes(bambu_project(paint=[1, 2, 3, 4, 2, 3], object_settings={"support_filament": "3", "wall_loops": "5"}, layer_gcode=layers))
    text = edit(path.read_bytes(), project3mf.MODEL_SETTINGS, ('key="extruder" value="1"', 'key="extruder" value="3"'))
    path.write_bytes(text)
    project3mf._merge_colours(path)
    with zipfile.ZipFile(path) as archive:
        model, settings = archive.read(project3mf.MODEL), archive.read(project3mf.MODEL_SETTINGS).decode()
        assert b"paint_color" not in model and model.count(b"<triangle ") == 12 and model.endswith(b"</model>")
        assert 'key="extruder" value="1"' in settings and "support_filament" not in settings
        assert 'key="wall_loops" value="5"' in settings
        kept = archive.read(project3mf.LAYER_GCODE).decode()
        assert 'type="1"' in kept and 'type="2"' not in kept


# ── Lancement du TPU ────────────────────────────────────────────────────────


def test_forgetting_the_canvas(tmp_path: Path) -> None:
    path = tmp_path / "a.gcode"
    path.write_bytes(b"; M6211 en commentaire\nG28\nM6211 A1 L200 T0\nT0\nM6211 T1\n")
    assert forget_canvas(path)
    assert path.read_bytes() == b"; M6211 en commentaire\nG28\nCANVAS_SET_COLOR_TABLE T= CHANNEL=\nM6211 A1 L200 T0\nT0\nM6211 T1\n"
    path.write_bytes(b"G28\n")
    assert not forget_canvas(path) and [p.name for p in tmp_path.iterdir()] == ["a.gcode"]


def tpu_file(fake: FakePrinter, tools: int = 1) -> None:
    fake.files["tpu.gcode"] = {
        "filename": "tpu.gcode", "size": 1, "layer": 5, "print_time": 60, "type": "file",
        "color_map": [{"t": t, "color": "#808080", "name": "TPU"} for t in range(tools)]}


START = {"filename": "tpu.gcode", "plate": "textured", "confirm": True, "level": True}


@pytest.mark.parametrize("slots", [{"0": 99}, {"0": 0}, {}])
def test_tpu_refused_while_the_canvas_is_there(phone: TestClient, fake: FakePrinter, slots: dict) -> None:
    tpu_file(fake)
    assert phone.get("/api/printer/status").json()["canvas"] is True
    reply = phone.post("/api/printer/print", json={**START, "slot_map": slots})
    assert reply.status_code == 409 and "débranche son câble" in reply.json()["error"]
    assert not [m for m, _ in fake.commands if m == 1020]


def test_tpu_without_the_canvas(phone: TestClient, fake: FakePrinter) -> None:
    fake.trays = []
    fake.start_works = True
    tpu_file(fake, tools=2)
    fake.status.setdefault("extruder", {})["filament_detected"] = 0
    body = {**START, "slot_map": {"0": 99}}
    assert "Aucun filament" in phone.post("/api/printer/print", json=body).json()["error"]
    fake.status["extruder"]["filament_detected"] = 1
    assert "plusieurs couleurs" in phone.post("/api/printer/print", json=body).json()["error"]
    tpu_file(fake)
    assert phone.post("/api/printer/print", json=body).status_code == 200
    assert next(p for m, p in fake.commands if m == 1020)["config"]["slot_map"] == []
    status = phone.get("/api/printer/status").json()
    assert (status["canvas"], status["filament"]) == (False, True)


def test_nothing_is_sent_while_the_canvas_is_there(phone: TestClient, fake: FakePrinter) -> None:
    jobs = phone.app.state.jobs
    folder = jobs.jobs / ("a" * 12)
    folder.mkdir()
    (folder / "result.gcode").write_bytes(struct.pack("4s", b"G28\n"))
    tray = next(t for t in phone.get("/api/trays").json()["trays"] if t["tray_id"] == 99)
    jobs._write(folder / "job.json", {
        "id": "a" * 12, "state": "done", "created": 1, "gcode_name": "a.gcode", "nozzle": "0.4", "tools": [0],
        "stats": {"print_time_s": 5}, "warnings": [],
        "request": {"model_id": "b" * 12, "plate": "textured", "trays": [{**tray, "unused": False}]}})
    assert phone.get(f"/api/jobs/{'a' * 12}/launch").json()["warnings"] == []
    reply = phone.post(f"/api/jobs/{'a' * 12}/launch", json={"confirm": True})
    assert reply.status_code == 409 and "CANVAS" in reply.json()["error"]
    assert not fake.uploads


def test_tpu_prints_whatever_the_colour_of_the_part(phone: TestClient, fake: FakePrinter) -> None:
    """La pièce est de la 2e couleur du projet : la 1re, sans bobine, sert quand même à tout imprimer en TPU."""
    fake.trays = []
    fake.start_works = True
    fake.status.setdefault("extruder", {})["filament_detected"] = 1
    app = phone.app.state
    folder = app.jobs.jobs / ("a" * 12)
    folder.mkdir()
    (folder / "result.gcode").write_bytes(b"G28\n")
    app.jobs._write(folder / "job.json", {
        "id": "a" * 12, "state": "done", "created": 1, "gcode_name": "a.gcode", "nozzle": "0.4", "tools": [0],
        "stats": {"print_time_s": 5}, "warnings": [],
        "request": {"model_id": "b" * 12, "plate": "textured", "trays": app.trays.select([None, 99])}})
    assert phone.get(f"/api/jobs/{'a' * 12}/launch").json().get("warnings") == []
    assert phone.post(f"/api/jobs/{'a' * 12}/launch", json={"confirm": True}).status_code == 200
    assert next(p for m, p in fake.commands if m == 1020)["config"]["slot_map"] == []


def test_direct_spool_is_not_proposed_for_other_materials(phone: TestClient, fake: FakePrinter) -> None:
    model = phone.post("/api/models", files={"file": ("a.stl", box(30, 30, 30))}).json()
    found = phone.get(f"/api/models/{model['id']}/trays").json()
    assert found["suggested"] == [0]
    direct = found["trays"][-1]
    assert (direct["tray_id"], direct["material"], direct["preset"], direct["direct"]) == (99, "TPU", "Elegoo TPU 95A @ECC2", True)


def test_unknown_material_is_refused() -> None:
    with pytest.raises(AppError):
        plan("BOIS", "normal", PROJECT, SMALL, BED)


# ── Matière prévue par le créateur ──────────────────────────────────────────


def test_expected_material(phone: TestClient) -> None:
    def filaments(*changes: tuple[str, object]) -> list[dict]:
        whole = bambu_project()
        with zipfile.ZipFile(io.BytesIO(whole)) as archive:
            text = archive.read(project3mf.SETTINGS).decode()
        config = {**json.loads(text), **dict(changes)}
        data = edit(whole, project3mf.SETTINGS, (text, json.dumps(config)))
        reply = phone.post("/api/models", files={"file": ("a.3mf", data)})
        assert reply.status_code == 200, reply.text
        return reply.json()["filaments"]

    names = ["Bambu PLA Basic @BBL A1(ma piece (v2).3mf)", "PETG", "Mon PLA(x.3mf)", ""]
    found = filaments(("filament_type", ["PLA", "PETG", "PLA"]), ("filament_settings_id", names))
    # La quatrième couleur n'a pas de matière : on ne prétend plus que c'est du PLA.
    assert [(f["material"], f["name"]) for f in found] == [("PLA", "Bambu PLA Basic"), ("PETG", ""), ("PLA", "Mon PLA"), ("", "")]
    assert found[3]["suggested"] == found[0]["suggested"]
