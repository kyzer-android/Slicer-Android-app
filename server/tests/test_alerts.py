from __future__ import annotations

import base64
import json
import threading
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.alerts import Alerts
from app.main import create_app
from app.push import Push, load_account
from tests.conftest import wait_until
from tests.fake_printer import FakePrinter

PHONE = "jeton-du-telephone-numero-1"


class Watched:
    """Une impression racontée message par message."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.printer = SimpleNamespace(stop_asked=False)
        self.alerts = Alerts(self.printer, lambda title, text: self.sent.append((title, text)))  # type: ignore[arg-type]
        self.now = 0.0

    def see(self, state: str, step: int = 2075, progress: int | None = 0, *, faults: tuple[int, ...] = (), after: float = 1,
            name: str = "Cube.gcode", layer: int = 0) -> list[str]:
        """Les titres envoyés par ce message."""
        self.now += after
        before = len(self.sent)
        self.alerts.look({
            "online": state != "offline", "idle": state == "idle", "printing": state == "printing", "step_code": step,
            "faults": [{"code": c, "message": f"Panne {c}."} for c in faults],
            "job": {"filename": name, "progress": progress, "layer": layer, "layers": 75},
        }, self.now)
        return [title for title, _ in self.sent[before:]]


def test_print_ends_once() -> None:
    w = Watched()
    assert w.see("idle", 0) == []
    assert w.see("printing", 1045, 100) == []  # avancée de l'impression d'avant
    assert w.see("printing", 2075, 0) == w.see("printing", 2075, 60) == []
    assert w.see("printing", 2077, 100) == ["Impression terminée"]
    assert "Cube »" in w.sent[0][1]
    assert w.see("printing", 0, 100) == w.see("idle", 0, 100) == w.see("idle", 0, None) == []
    # La même pièce relancée est une nouvelle impression.
    assert w.see("printing", 1405, 0) == []
    assert w.see("printing", 2077, 100) == ["Impression terminée"]


def test_end_without_its_own_step() -> None:
    w = Watched()
    w.see("printing", progress=99, layer=75)
    assert w.see("busy", 3020) == ["Impression terminée"]  # création du timelapse
    assert w.see("idle", 0) == []


def test_stopping_on_purpose_is_silent() -> None:
    w = Watched()
    w.see("printing", progress=40)
    assert w.see("printing", 2503, 40) == w.see("printing", 0, 40) == w.see("idle", 0, 0) == []
    w.see("printing", progress=40)
    w.printer.stop_asked = True  # depuis l'appli
    assert w.see("idle", 0, 0) == []
    w.see("printing", progress=40)
    assert w.printer.stop_asked is False
    assert w.see("idle", 0, 0) == ["Impression arrêtée"]
    assert "40 %" in w.sent[-1][1]


def test_empty_spool_is_told_once() -> None:
    w = Watched()
    w.see("printing", progress=40)
    assert w.see("printing", 2075, 40, faults=(1211,)) == ["Bobine vide"]
    assert w.see("printing", 2505, 40, faults=(1211, 803)) == w.see("printing", 2505, 40, faults=(803,)) == []
    assert w.see("printing", 2075, 41) == w.see("printing", 2075, 60, after=100) == []
    assert w.see("printing", 2505, 61) == ["Bobine vide"]
    assert w.see("printing", 2502, 61) == []  # simple pause


def test_faults_only_during_a_print() -> None:
    w = Watched()
    assert w.see("idle", 0, faults=(1242,)) == []
    w.see("printing", progress=10)
    assert w.see("printing", 2502, 10, faults=(1263,)) == ["Problème d'impression"]
    assert w.sent[-1][1] == "Panne 1263. (code 1263)"
    assert w.see("printing", 2502, 10) == w.see("printing", 2502, 10, faults=(1263,)) == []  # elle clignote
    assert w.see("printing", 2502, 10, faults=(1263, 103)) == ["Problème d'impression"]


def test_silent_printer() -> None:
    w = Watched()
    assert w.see("offline", after=1000) == []  # rien en cours
    w.see("printing", progress=10)
    assert w.see("offline") == w.see("offline", after=200) == w.see("printing", progress=11) == []
    assert w.see("offline") == [] and w.see("offline", after=301) == ["Imprimante injoignable"]
    assert w.see("offline", after=301) == []
    assert w.see("printing", 2077, 100) == ["Impression terminée"]


@pytest.fixture
def firebase(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """Google simulé : la connexion et l'envoi."""
    fake = SimpleNamespace(messages=[], replies=[], tokens=0)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            pass

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            code, answer = 200, {}
            if self.path == "/token":
                fake.tokens += 1
                answer = {"access_token": "acces", "expires_in": 3600, "token_type": "Bearer"}
            else:
                assert (self.path, self.headers["Authorization"]) == ("/projet", "Bearer acces")
                fake.messages.append(json.loads(body)["message"])
                code = fake.replies.pop(0) if fake.replies else 200
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr("app.push.SEND", address + "/{}")
    monkeypatch.setattr("app.push.PAUSES", (0, 0, 0))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    account: dict[str, Any] = {
        "type": "service_account", "project_id": "projet", "client_email": "a@b.c", "private_key": key, "token_uri": f"{address}/token"}
    encoded = base64.b64encode(json.dumps(account).encode()).decode()
    fake.key = encoded[:60] + "\n " + encoded[60:]  # comme après un copier-coller
    yield fake
    server.shutdown()
    server.server_close()


def test_phones_receive_the_end(settings, linked: TestClient, fake: FakePrinter, firebase: SimpleNamespace) -> None:
    app = linked.app
    assert linked.post("/api/devices", json={"token": PHONE}).json() == {"enabled": False}
    app.state.push.__init__(app.state.store, firebase.key)
    assert linked.post("/api/devices", json={"token": PHONE}).json() == {"enabled": True}
    assert linked.post("/api/devices", json={"token": "avec un espace dedans"}).status_code == 422
    assert app.state.store.devices == [PHONE]
    assert PHONE not in linked.get("/api/settings").text

    fake.push(1, {"machine_status": {"status": 2, "sub_status": 2075, "progress": 50}, "print_status": {"filename": "Vase.gcode"}})
    fake.push(2, {"machine_status": {"status": 2, "sub_status": 2077, "progress": 100}})
    wait_until(lambda: firebase.messages)
    assert firebase.messages == [{
        "token": PHONE, "data": {"title": "Impression terminée", "text": "« Vase » est prête."},
        "android": {"priority": "HIGH", "ttl": "43200s"}}]


def test_sending_survives_failures(client: TestClient, firebase: SimpleNamespace) -> None:
    store = client.app.state.store
    push = Push(store, firebase.key)
    store.remember_device(PHONE)
    firebase.replies = [503, 200]
    push.send("a", "b")
    assert len(firebase.messages) == 2 and store.devices == [PHONE]
    firebase.replies = [400]
    push.send("a", "b")
    assert len(firebase.messages) == 3 and store.devices == [PHONE]
    firebase.replies = [404]
    push.send("a", "b")
    assert (len(firebase.messages), store.devices, firebase.tokens) == (4, [], 1)


def test_unreadable_key_does_not_stop_the_server(settings, caplog: pytest.LogCaptureFixture) -> None:
    assert load_account("") is None and not caplog.records
    for bad in ("pas du base64 !", base64.b64encode(b"{}").decode(), base64.b64encode(b"[1]").decode()):
        assert load_account(bad) is None
    assert "illisible" in caplog.text
    half = {"project_id": "p", "client_email": "a", "private_key": "secret-abime", "token_uri": "http://x"}
    encoded = base64.b64encode(json.dumps(half).encode()).decode()
    app = create_app(replace(settings, firebase_credentials=encoded))
    assert app.state.push.enabled is False
    assert "secret-abime" not in caplog.text and encoded not in repr(replace(settings, firebase_credentials=encoded))
