"""La vue 3D : lecture des pièces, version légère, et ce qui est gardé après une impression."""

from __future__ import annotations

import gzip
import io
import json
import struct
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import mesh
from app.errors import AppError
from app.shapes import Shapes
from tests.bambu_project import bambu_project
from tests.conftest import wait_until
from tests.fake_printer import FakePrinter
from tests.test_real_slicer import box


def unpack(data: bytes) -> tuple[dict[str, Any], list[tuple[float, ...]], tuple[int, ...]]:
    """Relit le fichier comme la page de l'appli."""
    raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    assert raw[:4] == b"P3D1"
    length = struct.unpack_from("<I", raw, 4)[0]
    head = json.loads(raw[8:8 + length])
    start = 8 + length
    assert start % 4 == 0
    size = 6 * head["points"]
    points = [tuple(v * head["step"] for v in p) for p in struct.iter_unpack("<3H", raw[start:start + size])]
    corners = struct.unpack_from(f"<{head['corners']}I", raw, start + (size + 3) // 4 * 4)
    assert len(raw) == start + (size + 3) // 4 * 4 + 4 * head["corners"]
    return head, points, corners


def surface(found: mesh.Mesh, slot: int) -> float:
    p, total = found.points, 0.0
    corners = found.triangles.get(slot, [])
    for t in range(len(corners) // 3):
        a, b, c = ([p[3 * i + axis] for axis in range(3)] for i in corners[3 * t:3 * t + 3])
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        total += sum(x * x for x in n) ** 0.5 / 2
    return total


def test_stl(tmp_path: Path) -> None:
    path = tmp_path / "a.stl"
    path.write_bytes(box(120, 30, 20))
    head, points, corners = unpack(mesh.pack(mesh.from_stl(path), ["#FF0000"], mesh.FULL))
    assert (head["points"], head["corners"], head["colours"]) == (8, 36, ["#FF0000"])  # points répétés fusionnés
    assert head["size"] == pytest.approx([120, 30, 20]) and max(p[0] for p in points) == pytest.approx(120)
    assert max(corners) == 7 and head["parts"] == [{"slot": 0, "start": 0, "count": 36}]
    path.write_text("solid x\nvertex 0 0 0\nvertex 50 0 0\nvertex 0 20 1\nendsolid")
    assert mesh.from_stl(path).count == 1


def saved(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "a.3mf"
    path.write_bytes(data)
    return path


def test_project_plate_and_colours(tmp_path: Path) -> None:
    # Deux triangles par face de 40 x 40 mm : une face garde la couleur de la pièce.
    path = saved(tmp_path, bambu_project(size=40, plates=2, paint=[0, 2, 3, 4, 2, 3], object_settings={}))
    found = mesh.from_project(path, 2)
    assert found.count == 12
    assert {slot: round(surface(found, slot)) for slot in found.triangles} == {0: 1600, 1: 3200, 2: 3200, 3: 1600}
    # Centrée sur son plateau, pas sur le premier.
    assert max(abs(v) for v in found.points[0::3]) == pytest.approx(20, abs=0.01)


@pytest.mark.parametrize(("code", "share"), [("8", 1), ("085", 0.5), ("0089", 0.5), ("80003", 0.25), ("8006", 0.25), ("0806", 0.25), ("0086", 0.5)])
def test_partly_painted_triangle(tmp_path: Path, code: str, share: float) -> None:
    """Codes comparés au G-code du vrai slicer : le rouge tombe dans la zone calculée."""
    data = bambu_project(size=40)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            text = src.read(name)
            if name == "3D/3dmodel.model":
                text = text.replace(b'v1="1" v2="5" v3="7"/>', f'v1="1" v2="5" v3="7" paint_color="{code}"/>'.encode())
            dst.writestr(name, text)
    found = mesh.from_project(saved(tmp_path, out.getvalue()), 1)
    assert surface(found, 1) == pytest.approx(800 * share)
    assert surface(found, 0) + surface(found, 1) == pytest.approx(6 * 1600)  # aucun trou


def test_light_version_is_smaller_and_keeps_the_size() -> None:
    fine = mesh.Mesh()  # une plaque ondulée de 100 mm, 45 000 triangles
    n = 150
    for i in range(n + 1):
        for j in range(n + 1):
            fine.points.extend((i * 100 / n, j * 100 / n, (i + j) % 2 * 0.1))
    for i in range(n):
        for j in range(n):
            a = i * (n + 1) + j
            fine.triangles[j % 2].extend((a, a + 1, a + n + 1, a + 1, a + n + 2, a + n + 1))
    assert mesh.lighter(fine, 50_000) is fine
    head, points, _ = unpack(mesh.pack(fine, [], 10_000))
    assert head["corners"] // 3 <= 10_000 and head["points"] == len(points)
    assert head["size"][0] == pytest.approx(100, abs=2) and {p["slot"] for p in head["parts"]} == {0, 1}


def test_unreadable_pieces(tmp_path: Path) -> None:
    with pytest.raises(AppError):
        mesh.pack(mesh.Mesh(), [], mesh.FULL)
    with pytest.raises(AppError):
        mesh.from_project(saved(tmp_path, bambu_project()), 7)


def test_kept_shapes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.shapes.KEPT", 2)
    shapes, source = Shapes(tmp_path), tmp_path / "s.gz"
    for i, name in enumerate(("../a/é.gcode", "b.gcode", "c.gcode")):
        source.write_bytes(bytes([i]))
        shapes.keep(name, source)
        time.sleep(0.02)
    assert [shapes.get(n) for n in ("../a/é.gcode", "b.gcode", "c.gcode")] == [None, b"\x01", b"\x02"]
    shapes.keep("b.gcode", tmp_path / "absent.gz")  # nouveau fichier du même nom, sans vue 3D
    shapes.forget("c.gcode")
    assert shapes.get("b.gcode") is None and shapes.get("c.gcode") is None
    assert not list((tmp_path / "shapes").iterdir())


# ── De l'envoi à la fin de l'impression ─────────────────────────────────────


def sliced(client: TestClient, model: dict, letter: str, plate: int = 1, created: int = 1) -> str:
    """Un tranchage terminé, sans passer par le slicer."""
    jobs = client.app.state.jobs
    job_id = letter * 12
    folder = jobs.jobs / job_id
    folder.mkdir()
    (folder / "result.gcode").write_bytes(b"G28\n")
    request = {"model_id": model["id"], "plate": "textured", "plate_index": plate, "colours": ["#123456", "#C12E1F", "#000000", "#A0A0A0"], "trays": []}
    jobs._write(folder / "job.json", {
        "id": job_id, "state": "done", "created": created, "gcode_name": f"piece{plate}.gcode", "nozzle": "0.4", "tools": [0],
        "stats": {"print_time_s": 5}, "warnings": [], "request": request})
    jobs._keep_shape(folder, *jobs.model(model["id"]), plate, request)
    return job_id


def shape(client: TestClient, name: str = "piece1.gcode") -> Any:
    return client.get(f"/api/printer/files/{name}/shape")


def add(client: TestClient, data: bytes, name: str = "a.3mf") -> dict:
    return client.post("/api/models", files={"file": (name, data)}).json()


def test_picture_of_a_piece_without_one(linked: TestClient) -> None:
    def red(url: str, **params: object) -> tuple[int, bool]:
        """Largeur de l'image, et si la pièce y est rouge."""
        reply = linked.get(url, params=params)
        assert reply.status_code == 200 and reply.headers["content-type"] == "image/png"
        with Image.open(io.BytesIO(reply.content)) as image:
            r, g, b, a = image.convert("RGBA").getpixel((image.width // 2, image.height // 2))
            assert a == 255
            return image.width, r > 1.5 * max(g, b)

    stl = f"/api/models/{add(linked, box(30, 30, 30), 'a.stl')['id']}/preview"
    assert red(stl, colour="#FF0000") == (512, True)
    assert red(stl, colour="#0000FF") == red(stl) == red(stl, colour="n'importe quoi") == (512, False)
    # Un projet sans image est dessiné aussi, plateau par plateau.
    project = f"/api/models/{add(linked, bambu_project(plates=2))['id']}/preview"
    assert red(project, plate=2, colour="#FF0000") == (512, True)
    assert linked.get(project, params={"plate": 5}).status_code == 404


def test_original_then_light(linked: TestClient, fake: FakePrinter) -> None:
    jobs = linked.app.state.jobs
    model = add(linked, bambu_project(paint=[1, 2, 3, 4, 2, 3]))
    direct = linked.get(f"/api/models/{model['id']}/shape")
    assert direct.headers["content-encoding"] == "gzip" and unpack(direct.content)[0]["colours"][0] == "#FFFFFF"
    assert linked.get(f"/api/models/{model['id']}/shape", params={"plate": 4}).status_code == 422

    assert shape(linked).status_code == 404
    job = sliced(linked, model, "a")
    assert shape(linked).status_code == 404  # pas encore sur l'imprimante
    assert linked.post(f"/api/jobs/{job}/upload").status_code == 200
    # Pendant l'impression, la pièce vient de l'original. Les couleurs sont celles des bobines.
    light = linked.app.state.shapes.get("piece1.gcode")
    linked.app.state.shapes.forget("piece1.gcode")
    assert unpack(shape(linked).content)[0]["colours"][0] == "#123456"
    linked.app.state.shapes.keep("piece1.gcode", jobs.light_shape(job))

    # Imprimée, son modèle reste : elle peut être retranchée tant que son fichier est là.
    linked.app.state.alerts.on_complete("piece1.gcode")
    assert len(list(jobs.models.iterdir())) == 1 and not list(jobs.jobs.iterdir())
    assert shape(linked).content == gzip.decompress(light)
    linked.app.state.alerts.on_complete("inconnu.gcode")

    fake.files["piece1.gcode"] = {"filename": "piece1.gcode", "size": 1, "type": "file"}
    assert linked.delete("/api/printer/files/piece1.gcode").status_code == 204
    assert shape(linked).status_code == 404 and not list(jobs.models.iterdir())


def test_original_is_kept_when_it_can_still_serve(linked: TestClient) -> None:
    jobs = linked.app.state.jobs
    several = add(linked, bambu_project(plates=2))
    linked.post(f"/api/jobs/{sliced(linked, several, 'a')}/upload")
    jobs.finished("piece1.gcode")
    assert (jobs.models / several["id"]).is_dir() and shape(linked).status_code == 200  # il reste un plateau

    again = add(linked, box(20, 20, 20), "b.stl")
    linked.post(f"/api/jobs/{sliced(linked, again, 'b', created=5)}/upload")
    newer = sliced(linked, again, "c", created=9)
    jobs.finished("piece1.gcode")
    assert (jobs.models / again["id"]).is_dir() and jobs.job(newer)


def test_stopped_print_keeps_the_original(linked: TestClient, fake: FakePrinter, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.alerts.TICK", 0.05)
    jobs = linked.app.state.jobs

    def play(progress: int) -> None:
        for state, values in ((2, {"filename": "piece1.gcode", "progress": 0}), (2, {"filename": "piece1.gcode", "progress": progress}), (1, {})):
            fake.status["machine_status"] = {"status": state, "sub_status": 2075 if state == 2 else 0}
            fake.status["print_status"] = values
            linked.app.state.printer.fresh()
            time.sleep(0.2)

    model = add(linked, box(20, 20, 20), "b.stl")
    linked.post(f"/api/jobs/{sliced(linked, model, 'a')}/upload")
    play(40)
    assert (jobs.jobs / ("a" * 12)).is_dir()
    play(100)
    wait_until(lambda: not (jobs.jobs / ("a" * 12)).exists())
    assert (jobs.models / model["id"]).is_dir()
    assert shape(linked).status_code == 200
