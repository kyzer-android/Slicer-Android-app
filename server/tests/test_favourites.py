"""Les favoris du navigateur, et la face du plateau proposée."""

from __future__ import annotations

import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.store import Store
from tests.conftest import TOKEN


def picture(size: tuple[int, int] = (1200, 900), kind: str = "WEBP") -> str:
    out = BytesIO()
    Image.new("RGBA", size, "#0a7").save(out, kind)
    return base64.b64encode(out.getvalue()).decode()


VASE = {"url": "https://makerworld.com/en/models/2593518-vase", "title": "Vase nervuré", "image": picture()}
HOOK = {"url": "https://www.nexprint.com/models/G7905802", "title": "Skadis Row Hooks"}


def test_favourites_are_kept_with_their_picture(client: TestClient, settings: Settings) -> None:
    assert client.get("/api/favourites").json() == []
    client.put("/api/favourites/makerworld-2593518", json=VASE)
    listed = client.put("/api/favourites/nexprint-G7905802", json=HOOK).json()
    assert [(f["id"], f["title"], f["image"]) for f in listed] == [
        ("nexprint-G7905802", "Skadis Row Hooks", False), ("makerworld-2593518", "Vase nervuré", True)]
    image = client.get("/api/favourites/makerworld-2593518/image")
    assert image.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(image.content)).size == (640, 480)
    assert client.get("/api/favourites/nexprint-G7905802/image").status_code == 404

    # Un serveur redémarré les retrouve.
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as again:
        assert again.get("/api/favourites").json() == listed
        assert len(again.delete("/api/favourites/makerworld-2593518").json()) == 1
        assert again.get("/api/favourites/makerworld-2593518/image").status_code == 404


def test_the_same_model_is_listed_once(client: TestClient) -> None:
    client.put("/api/favourites/makerworld-2593518", json=VASE)
    listed = client.put("/api/favourites/makerworld-2593518", json={**VASE, "title": "Nouveau titre", "image": None}).json()
    assert [(f["title"], f["image"]) for f in listed] == [("Nouveau titre", True)]


def test_a_bad_favourite_is_refused(client: TestClient) -> None:
    for key in ("makerworld", "makerworld-1.json", "makerworld-..%2F..%2Fx"):
        assert client.put(f"/api/favourites/{key}", json=VASE).status_code in (404, 405, 422)
    ok = "/api/favourites/makerworld-1"
    assert client.put(ok, json={**VASE, "url": "javascript:alert(1)"}).status_code == 422
    assert client.put(ok, json={**VASE, "image": "@@"}).status_code == 400
    assert client.put(ok, json={**VASE, "image": base64.b64encode(b"non").decode()}).status_code == 400
    assert client.get("/api/favourites").json() == []
    assert client.get("/api/favourites", headers={"Authorization": "Bearer non"}).status_code == 401


def test_favourites_go_into_folders(client: TestClient, settings: Settings) -> None:
    assert client.get("/api/folders").json() == []  # aucun n'est créé d'avance
    for key, body in (("makerworld-2593518", VASE), ("nexprint-G7905802", HOOK)):
        client.put(f"/api/favourites/{key}", json=body)
    deco = client.post("/api/folders", json={"name": "  Déco  maison "}).json()
    assert deco["folders"] == [{"id": deco["id"], "name": "Déco maison"}]
    tools = client.post("/api/folders", json={"name": "atelier"}).json()
    client.post("/api/folders", json={"name": "Écrous"})
    assert [f["name"] for f in client.get("/api/folders").json()] == ["atelier", "Déco maison", "Écrous"]

    def places(c: TestClient = client) -> dict[str, str | None]:
        return {f["id"]: f["folder"] for f in c.get("/api/favourites").json()}

    assert set(places().values()) == {None}
    vase = "/api/favourites/makerworld-2593518"
    moved = client.put(f"{vase}/folder", json={"folder": deco["id"]}).json()
    assert [f["id"] for f in moved] == ["nexprint-G7905802", "makerworld-2593518"]  # l'ordre ne bouge pas
    # Remis à jour depuis sa page, il reste dans son dossier.
    client.put(vase, json={**VASE, "title": "Vase"})
    assert places() == {"makerworld-2593518": deco["id"], "nexprint-G7905802": None}

    assert client.put(f"/api/folders/{deco['id']}", json={"name": "Salon"}).status_code == 200
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as again:
        assert [f["name"] for f in again.get("/api/folders").json()] == ["atelier", "Écrous", "Salon"]
        assert places(again)["makerworld-2593518"] == deco["id"]

    # Un dossier supprimé rend ses favoris, sans en perdre.
    assert len(client.delete(f"/api/folders/{deco['id']}").json()) == 2
    assert places() == {"makerworld-2593518": None, "nexprint-G7905802": None}
    client.put(f"{vase}/folder", json={"folder": tools["id"]})
    client.put(f"{vase}/folder", json={"folder": None})
    assert places()["makerworld-2593518"] is None


def test_a_bad_folder_is_refused(client: TestClient) -> None:
    first = client.post("/api/folders", json={"name": "Jouets"}).json()["id"]
    assert client.post("/api/folders", json={"name": "jouets "}).status_code == 409
    assert client.post("/api/folders", json={"name": "   "}).status_code == 400
    assert client.post("/api/folders", json={"name": "x" * 41}).status_code == 422
    assert client.put(f"/api/folders/{first}", json={"name": "JOUETS"}).status_code == 200  # le sien
    assert client.put("/api/folders/000000000000", json={"name": "Autre"}).status_code == 404
    assert client.put("/api/favourites/makerworld-1/folder", json={"folder": first}).status_code == 404
    client.put("/api/favourites/makerworld-1", json=VASE)
    assert client.put("/api/favourites/makerworld-1/folder", json={"folder": "000000000000"}).status_code == 404
    assert client.get("/api/folders", headers={"Authorization": "Bearer non"}).status_code == 401


def test_favourites_from_before_folders_are_kept(settings: Settings) -> None:
    folder = settings.data_dir / "favourites"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "liste.json").write_text('[{"id": "makerworld-1", "url": "https://makerworld.com/models/1", "title": "Ancien", "added": 1}]')
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as old:
        assert [(f["title"], f["folder"]) for f in old.get("/api/favourites").json()] == [("Ancien", None)]


def test_the_last_side_survives_a_restart(settings: Settings) -> None:
    store = Store(settings)
    assert store.plate == "textured"
    store.remember_plate("smooth")
    assert Store(settings).plate == "smooth"
