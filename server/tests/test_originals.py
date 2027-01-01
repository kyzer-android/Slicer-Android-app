"""Trancher sans bobine, retrancher, et faire le ménage."""

from __future__ import annotations

import os
import time

from fastapi.testclient import TestClient

from tests.bambu_project import bambu_project
from tests.fake_printer import FakePrinter
from tests.test_mesh import add, box, sliced


def sent(client: TestClient, model: dict, letter: str, plate: int = 1) -> str:
    """Un G-code rangé sur l'imprimante. Renvoie son nom."""
    assert client.post(f"/api/jobs/{sliced(client, model, letter, plate)}/upload").status_code == 200
    return f"piece{plate}.gcode"


def models(client: TestClient) -> set[str]:
    return {p.name for p in client.app.state.jobs.models.iterdir()}


def files(client: TestClient) -> dict[str, bool]:
    return {f["filename"]: f["original"] for f in client.get("/api/printer/files").json()}


def test_slice_again_from_the_original(linked: TestClient, fake: FakePrinter) -> None:
    model = add(linked, bambu_project(plates=2))
    name = sent(linked, model, "a", plate=2)
    linked.app.state.jobs.finished(name)
    fake.files["ailleurs.gcode"] = {"filename": "ailleurs.gcode", "size": 1, "type": "file"}
    assert files(linked) == {name: True, "ailleurs.gcode": False}
    again = linked.get(f"/api/printer/files/{name}/model").json()
    assert (again["model"]["id"], again["plate_index"], again["model"]["plates"]) == (model["id"], 2, 2)
    assert linked.get("/api/printer/files/ailleurs.gcode/model").status_code == 404


def test_a_model_stays_for_its_last_file(linked: TestClient) -> None:
    model = add(linked, bambu_project(plates=2))
    first, second = sent(linked, model, "a"), sent(linked, model, "b", plate=2)
    assert linked.post("/api/printer/files/delete", json={"filenames": [first]}).json() == {"kept": []}
    assert models(linked) == {model["id"]} and files(linked) == {second: True}
    linked.post("/api/printer/files/delete", json={"filenames": [second]})
    assert not models(linked) and not files(linked)


def test_a_replaced_file_frees_its_old_model(linked: TestClient) -> None:
    old, new = add(linked, box(20, 20, 20), "b.stl"), add(linked, box(30, 30, 30), "b.stl")
    sent(linked, old, "a")
    sent(linked, new, "b")
    assert models(linked) == {new["id"]}


def test_models_in_use_survive_the_limit(linked: TestClient, settings) -> None:
    kept = add(linked, box(20, 20, 20), "b.stl")
    sent(linked, kept, "a")
    for _ in range(settings.keep_jobs + 2):
        add(linked, box(10, 10, 10), "c.stl")
    assert kept["id"] in models(linked) and len(models(linked)) == settings.keep_jobs + 1


def test_several_files_but_not_the_one_printing(linked: TestClient, fake: FakePrinter) -> None:
    for name in ("a.gcode", "b.gcode", "c.gcode", "d.gcode"):
        fake.files[name] = {"filename": name, "size": 1, "type": "file"}
    fake.status["print_status"] = {"filename": "b.gcode", "progress": 3}
    fake.move(2, 2075)
    reply = linked.post("/api/printer/files/delete", json={"filenames": ["a.gcode", "b.gcode", "c.gcode", "a.gcode"]})
    assert reply.json() == {"kept": ["b.gcode"]}
    assert set(fake.files) == {"b.gcode", "d.gcode"}
    assert linked.post("/api/printer/files/delete", json={"filenames": []}).status_code == 422


def test_files_deleted_on_the_printer_itself(linked: TestClient, fake: FakePrinter) -> None:
    model = add(linked, box(20, 20, 20), "b.stl")
    name = sent(linked, model, "a")
    note = linked.app.state.jobs.originals._path(name)
    content = fake.files.pop(name)
    assert files(linked) == {} and models(linked)  # une liste vide ne prouve rien
    fake.files["autre.gcode"] = {"filename": "autre.gcode", "size": 1, "type": "file"}
    assert files(linked) == {"autre.gcode": False} and models(linked)  # trop récent : il vient peut-être d'arriver
    os.utime(note, (time.time() - 300,) * 2)
    fake.files[name] = content
    assert files(linked)[name] and models(linked)
    del fake.files[name]
    files(linked)
    assert not models(linked) and not note.exists()


def test_storage(linked: TestClient, fake: FakePrinter, settings) -> None:
    (settings.data_dir / "gros").write_bytes(b"0" * 5000)
    fake.files["a.gcode"] = {"filename": "a.gcode", "size": 700, "type": "file"}
    found = linked.get("/api/storage").json()
    assert found["printer"] == {"used": 700, "total": None}  # elle ne connaît pas la commande
    assert found["server"]["used"] >= 5000 and found["server"]["free"] > 0
    fake.disk = {"total_bytes": 8000, "free_bytes": 5000, "used_bytes": 3000}
    assert linked.get("/api/storage").json()["printer"] == {"used": 3000, "total": 8000}


def test_storage_without_printer(client: TestClient) -> None:
    assert client.get("/api/storage").json()["printer"] is None


def save(client: TestClient, model: dict, **more: object) -> dict:
    return client.post("/api/jobs", json={"model_id": model["id"], "plate": "textured", "save": True, **more})


def test_slicing_without_any_spool(client: TestClient) -> None:
    """Imprimante éteinte, rien de chargé : la matière du modèle suffit."""
    job = save(client, add(client, bambu_project(filament_type=["PETG"] * 4))).json()
    assert set(job["request"]["filaments"]) == {"Elegoo PETG @ECC2"} and job["request"]["trays"] is None
    assert job["gcode_name"].endswith("_PETG.gcode")
    stl = add(client, box(20, 20, 20), "b.stl")
    reply = save(client, stl, process="0.20mm Standard")
    assert reply.status_code == 400 and reply.json()["error"] == "Choisis une matière"
    job = save(client, stl, process="0.20mm Standard", material="ASA").json()
    assert job["request"]["filaments"] == ["Elegoo ASA @ECC2"] and job["gcode_name"] == "b_ASA.gcode"
    assert save(client, stl, process="0.20mm Standard", material="PC").status_code == 409


def test_slicing_for_later_follows_a_loaded_spool(linked: TestClient) -> None:
    """Son profil évite de retrancher au moment d'imprimer."""
    linked.put("/api/trays/0/preset", json={"preset": "Elegoo PLA Silk @ECC2"})
    spools = linked.get("/api/trays").json()["trays"]
    assert spools[0]["material"] == "PLA"
    stl = add(linked, box(20, 20, 20), "b.stl")
    for tray in spools:
        if tray["loaded"] and tray["material"] == "PLA":
            linked.put(f"/api/trays/{tray['tray_id']}/preset", json={"preset": "Elegoo PLA Silk @ECC2"})
    assert save(linked, stl, process="0.20mm Standard", material="PLA").json()["request"]["filaments"] == ["Elegoo PLA Silk @ECC2"]


def test_tpu_for_later_still_avoids_the_canvas(client: TestClient) -> None:
    job = save(client, add(client, box(20, 20, 20), "b.stl"), process="0.20mm Standard", material="TPU").json()
    assert [t["tray_id"] for t in job["request"]["trays"]] == [99]
    reply = save(client, add(client, bambu_project()), conversion={"material": "ABS"})
    assert reply.status_code == 202, reply.text
    assert set(reply.json()["request"]["filaments"]) == {"Elegoo ASA @ECC2"}
