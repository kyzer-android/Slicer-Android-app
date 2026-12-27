from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.conftest import wait_until
from tests.fake_home import PASSWORD, PLUG, USER, FakeHome
from tests.fake_printer import FakePrinter


@pytest.fixture
def home() -> Iterator[FakeHome]:
    fake = FakeHome()
    yield fake
    fake.close()


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.plug.WATCH", 0.1)
    monkeypatch.setattr("app.plug.REPLY", 0.5)


def plug(client: TestClient) -> dict:
    return client.get("/api/printer/status").json()["plug"]


@pytest.fixture
def powered(linked: TestClient, home: FakeHome) -> TestClient:
    """Une imprimante allumée, avec sa prise réglée."""
    home.on = True
    body = {"plug_host": home.address, "plug_user": USER, "plug_password": PASSWORD, "plug_id": PLUG}
    assert linked.put("/api/settings", json=body).status_code == 200
    wait_until(lambda: plug(linked)["on"] is True)
    return linked


def heat(fake: FakePrinter, client: TestClient, value: float, target: float = 0) -> None:
    fake.status["extruder"] = {"temperature": value, "target": target}
    client.app.state.printer.fresh()


def cuts(home: FakeHome) -> int:
    return sum(topic.endswith("/set") and payload == {"state": "OFF"} for topic, payload in home.commands)


def test_choosing_the_plug(client: TestClient, home: FakeHome) -> None:
    assert plug(client) is None
    assert client.get("/api/plugs").json() == {"online": False, "error": "", "plugs": []}
    assert client.put("/api/settings", json={"plug_host": "http://ha"}).status_code == 400
    client.put("/api/settings", json={"plug_host": home.address, "plug_user": USER, "plug_password": "faux"})
    assert "mot de passe" in client.get("/api/plugs").json()["error"]
    reply = client.put("/api/settings", json={"plug_password": PASSWORD})
    assert reply.json()["plug_password_set"] is True and PASSWORD.strip() not in reply.text
    listing = client.get("/api/plugs").json()
    assert listing["online"] and listing["plugs"] == [
        {"id": PLUG, "name": "Bureau/Prise imprimante"},
        {"id": "0xccc:state_l1", "name": "Double (l1)"}, {"id": "0xccc:state_l2", "name": "Double (l2)"}]
    assert plug(client) is None  # pas encore choisie
    client.put("/api/settings", json={"plug_id": PLUG})
    wait_until(lambda: plug(client)["on"] is False)
    assert plug(client)["name"] == "Bureau/Prise imprimante"
    # Renommée dans Zigbee2MQTT, c'est toujours la même prise.
    home.name = "Elegoo"
    home.publish("zigbee2mqtt/bridge/devices", home.devices)
    wait_until(lambda: plug(client)["name"] == "Elegoo")
    client.put("/api/settings", json={"plug_host": ""})
    assert plug(client) is None


def test_unreachable_home_assistant(client: TestClient, home: FakeHome) -> None:
    address = home.address
    home.close()
    client.put("/api/settings", json={"plug_host": address, "plug_id": PLUG})
    wait_until(lambda: "injoignable" in plug(client)["error"])
    assert client.post("/api/printer/power", json={"on": True}).status_code == 503


def test_turning_on(powered: TestClient, home: FakeHome) -> None:
    home.turn(False)
    wait_until(lambda: plug(powered)["on"] is False)
    assert powered.post("/api/printer/power", json={"on": True}).status_code == 204
    assert plug(powered)["on"] is True
    wait_until(lambda: powered.get("/api/printer/status").json()["online"])
    assert plug(powered)["starting"] is False


def test_cold_nozzle_is_cut_at_once(powered: TestClient, home: FakeHome) -> None:
    assert powered.post("/api/printer/power", json={"on": False}).status_code == 204
    assert (plug(powered)["on"], plug(powered)["stopping"], cuts(home)) == (False, False, 1)


def test_hot_nozzle_cools_first(powered: TestClient, home: FakeHome, fake: FakePrinter) -> None:
    heat(fake, powered, 180, target=200)
    fake.commands.clear()
    fake.status["extruder"]["target"] = 0
    assert powered.post("/api/printer/power", json={"on": False}).status_code == 204
    assert [p for m, p in fake.commands if m == 1028] == [{"extruder": 0}, {"heater_bed": 0}]
    assert plug(powered)["stopping"] and not cuts(home)
    heat(fake, powered, 51)
    assert plug(powered)["stopping"] and not cuts(home)
    heat(fake, powered, 50)
    wait_until(lambda: plug(powered)["on"] is False)
    assert (plug(powered)["stopping"], cuts(home)) == (False, 1)


def test_cancelled_while_cooling(powered: TestClient, home: FakeHome, fake: FakePrinter) -> None:
    heat(fake, powered, 180)
    powered.post("/api/printer/power", json={"on": False})
    assert powered.post("/api/printer/power/cancel").status_code == 204
    assert (plug(powered)["stopping"], plug(powered)["notice"]) == (False, "")
    powered.post("/api/printer/power", json={"on": False})
    # Lancée depuis l'appli, même si le lancement échoue ensuite.
    powered.post("/api/printer/print", json={"filename": "absent.gcode", "plate": "textured", "confirm": True})
    assert "impression a été lancée" in plug(powered)["notice"]
    powered.post("/api/printer/power", json={"on": False})
    fake.status["machine_status"] = {"status": 2, "sub_status": 2075}  # lancée depuis son écran
    wait_until(lambda: "remise au travail" in plug(powered)["notice"])
    heat(fake, powered, 20)
    assert not plug(powered)["stopping"] and not cuts(home)


def work(fake: FakePrinter, state: int, step: int) -> None:
    fake.status["machine_status"] = {"status": state, "sub_status": step}


def test_cut_after_the_print(powered: TestClient, home: FakeHome, fake: FakePrinter, monkeypatch) -> None:
    monkeypatch.setattr("app.plug.WAIT_MAX", 1)
    fake.status["ztemperature_sensor"] = {"temperature": 55}
    heat(fake, powered, 220, target=220)
    work(fake, 2, 2075)
    fake.commands.clear()
    assert powered.post("/api/printer/power", json={"on": False}).status_code == 204
    # Elle attend la fin, même plus longtemps que le refroidissement permis, et sans toucher aux températures.
    for step in (2075, 2502, 2505, 2075):
        work(fake, 2, step)
        time.sleep(0.4)
        assert (plug(powered)["stopping"], plug(powered)["after_print"], cuts(home)) == (True, True, 0)
    assert not [m for m, _ in fake.commands if m == 1028]
    monkeypatch.setattr("app.plug.WAIT_MAX", 60)
    fake.status["extruder"] = {"temperature": 200, "target": 0}
    work(fake, 1, 0)
    wait_until(lambda: not plug(powered)["after_print"])
    assert [p for m, p in fake.commands if m == 1028] == [{"extruder": 0}, {"heater_bed": 0}]
    work(fake, 12, 3020)  # le timelapse se crée
    time.sleep(0.3)
    work(fake, 1, 0)
    heat(fake, powered, 30)
    time.sleep(0.3)
    assert plug(powered)["stopping"] and not cuts(home)  # la chambre est encore à 55 °C
    fake.status["ztemperature_sensor"] = {"temperature": 40}
    wait_until(lambda: plug(powered)["on"] is False)
    assert (plug(powered)["stopping"], cuts(home)) == (False, 1)


def test_hot_room_does_not_wait_forever(powered: TestClient, home: FakeHome, fake: FakePrinter, monkeypatch) -> None:
    monkeypatch.setattr("app.plug.WAIT_MAX", 0.5)
    fake.status["ztemperature_sensor"] = {"temperature": 42}
    work(fake, 2, 2075)
    heat(fake, powered, 30)
    powered.post("/api/printer/power", json={"on": False})
    work(fake, 1, 0)
    wait_until(lambda: plug(powered)["on"] is False)
    assert cuts(home) == 1


def test_new_print_keeps_the_printer_on(powered: TestClient, home: FakeHome, fake: FakePrinter) -> None:
    fake.status["ztemperature_sensor"] = {"temperature": 55}
    work(fake, 2, 2075)
    powered.post("/api/printer/power", json={"on": False})
    assert powered.post("/api/printer/power/cancel").status_code == 204
    assert not plug(powered)["stopping"]
    powered.post("/api/printer/power", json={"on": False})
    work(fake, 1, 0)
    wait_until(lambda: not plug(powered)["after_print"])
    work(fake, 2, 2901)
    wait_until(lambda: "remise au travail" in plug(powered)["notice"])
    assert not cuts(home) and not plug(powered)["stopping"]


def test_silent_printer_needs_a_confirmation(client: TestClient, home: FakeHome) -> None:
    home.on = True
    client.put("/api/settings", json={
        "plug_host": home.address, "plug_user": USER, "plug_password": PASSWORD, "plug_id": PLUG})
    wait_until(lambda: plug(client)["on"] is True)
    refused = client.post("/api/printer/power", json={"on": False})
    assert (refused.status_code, refused.json()["force_needed"], cuts(home)) == (409, True, 0)
    assert client.post("/api/printer/power", json={"on": False, "force": True}).status_code == 204
    assert plug(client)["on"] is False


def test_starting_until_the_printer_answers(client: TestClient, home: FakeHome) -> None:
    client.put("/api/settings", json={
        "plug_host": home.address, "plug_user": USER, "plug_password": PASSWORD, "plug_id": PLUG})
    wait_until(lambda: plug(client)["on"] is False)
    client.post("/api/printer/power", json={"on": True})
    assert plug(client)["starting"] is True


def test_plug_that_does_not_answer(powered: TestClient, home: FakeHome) -> None:
    home.answers = False
    assert powered.post("/api/printer/power", json={"on": False}).status_code == 504
    home.publish(f"zigbee2mqtt/{home.name}/availability", {"state": "offline"})
    wait_until(lambda: "Zigbee" in plug(powered)["error"])
    assert powered.post("/api/printer/power", json={"on": False}).status_code == 503


def test_home_assistant_restarts(powered: TestClient, home: FakeHome) -> None:
    home.publish(f"zigbee2mqtt/{home.name}/availability", {"state": "offline"})
    wait_until(lambda: "Zigbee" in plug(powered)["error"])
    home.hang_up()
    wait_until(lambda: plug(powered)["on"] is None)
    wait_until(lambda: plug(powered)["on"] is True)
    assert plug(powered)["error"] == ""
    # Toujours à l'écoute, y compris de ce qui se passe hors de l'appli.
    home.turn(False)
    wait_until(lambda: plug(powered)["on"] is False)
