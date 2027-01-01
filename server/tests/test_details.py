"""La fiche d'une pièce : ce que dit son 3MF, ses photos et la place qu'elle prend."""

from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.details import plain
from tests.bambu_project import bambu_project
from tests.fake_printer import FakePrinter
from tests.test_mesh import add, box, sliced


def picture(width: int, height: int, kind: str = "WEBP") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "#3060C0").save(out, kind)
    return out.getvalue()


def signed(**metadata: str) -> bytes:
    """Un projet avec les informations et les photos de son créateur."""
    source, out = zipfile.ZipFile(io.BytesIO(bambu_project(plates=2))), io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name in source.namelist():
            data = source.read(name)
            if name == "3D/3dmodel.model":
                # Une balise vide puis une refermée : la deuxième ne doit pas être avalée par la première.
                extra = '<metadata name="Copyright"/>' + "".join(f'<metadata name="{k}">{v}</metadata>' for k, v in metadata.items())
                data = data.replace(b"<resources>", extra.encode() + b"<resources>", 1)
            archive.writestr(name, data)
        archive.writestr("Auxiliaries/Profile Pictures/a.webp", picture(50, 50))
        archive.writestr("Auxiliaries/Model Pictures/a.webp", picture(3000, 1500))
        archive.writestr("Auxiliaries/Model Pictures/b.PNG", picture(20, 10, "PNG"))
        archive.writestr("Auxiliaries/Model Pictures/abimee.jpg", b"rien")
        archive.writestr("Auxiliaries/Model Pictures/notice.pdf", b"%PDF")
    return out.getvalue()


@pytest.mark.parametrize(("written", "read"), [
    ("&amp;lt;p&amp;gt;It&amp;amp;#39;s &amp;lt;b&amp;gt;small&amp;lt;/b&amp;gt;&amp;lt;/p&amp;gt;&amp;lt;p&amp;gt;Two&amp;lt;/p&amp;gt;", "It's small\nTwo"),
    ("&lt;ul&gt;&lt;li&gt;un&lt;/li&gt;&lt;li&gt;deux&amp;nbsp;&lt;/li&gt;&lt;/ul&gt;", "• un\n• deux"),
    ("22 parts; 0.20 mm", "22 parts; 0.20 mm"), ("[]", ""), ("  ", ""), ("a &lt; b", "a < b"),
])
def test_description_without_html(written: str, read: str) -> None:
    assert plain(written) == read


def test_what_the_3mf_says(linked: TestClient) -> None:
    model = add(linked, signed(Designer="CRASH_3D", License="[]", Description="&lt;p&gt;Un cube&lt;/p&gt;", ProfileTitle="Recommended"))
    linked.post(f"/api/jobs/{sliced(linked, model, 'a', plate=2)}/upload")
    linked.post(f"/api/jobs/{sliced(linked, model, 'b', plate=1)}/upload")
    found = linked.get("/api/printer/files/piece2.gcode/details").json()
    assert {k: found[k] for k in ("title", "designer", "license", "description", "profile", "application")} == {
        "title": "Cube de test", "designer": "CRASH_3D", "license": "", "description": "Un cube", "profile": "Recommended",
        "application": "BambuStudio 02.05.03.61"}
    assert (found["plate"], found["plates"], found["objects"], found["size"]) == (2, 2, ["Cube 2"], [16.0, 16.0, 16.0])
    assert found["printer"] == "Bambu Lab H2C" and [f["material"] for f in found["filaments"]] == ["PLA"]
    assert found["shared"] == ["piece1.gcode"] and found["pictures"] == 3
    assert linked.get("/api/printer/files/piece2.gcode/details").json() == found  # relu sans tout refaire


def test_photos_of_the_creator(linked: TestClient) -> None:
    linked.post(f"/api/jobs/{sliced(linked, add(linked, signed()), 'a')}/upload")
    replies = [linked.get(f"/api/printer/files/piece1.gcode/photos/{i}") for i in range(-1, 4)]
    assert [r.status_code for r in replies] == [404, 200, 200, 404, 404]
    sizes = [Image.open(io.BytesIO(r.content)).size for r in replies if r.status_code == 200]
    assert sizes == [(900, 450), (20, 10)] and replies[1].headers["content-type"] == "image/jpeg"


def test_an_stl_has_only_its_size(linked: TestClient, fake: FakePrinter) -> None:
    linked.post(f"/api/jobs/{sliced(linked, add(linked, box(20, 30, 10), 'pied.stl'), 'a')}/upload")
    found = linked.get("/api/printer/files/piece1.gcode/details").json()
    assert (found["kind"], found["filename"], found["size"], found["pictures"]) == ("stl", "pied.stl", [20.0, 30.0, 10.0], 0)
    assert linked.get("/api/printer/files/piece1.gcode/photos/0").status_code == 404
    fake.files["ailleurs.gcode"] = {"filename": "ailleurs.gcode", "size": 1, "type": "file"}
    assert linked.get("/api/printer/files/ailleurs.gcode/details").status_code == 404


def test_space_taken_on_the_server(linked: TestClient, fake: FakePrinter) -> None:
    data = signed()
    linked.post(f"/api/jobs/{sliced(linked, add(linked, data), 'a')}/upload")
    fake.files["ailleurs.gcode"] = {"filename": "ailleurs.gcode", "size": 1, "type": "file"}
    taken = {f["filename"]: f["server_size"] for f in linked.get("/api/printer/files").json()}
    assert taken["ailleurs.gcode"] == 0 and len(data) < taken["piece1.gcode"] < len(data) + 50_000
