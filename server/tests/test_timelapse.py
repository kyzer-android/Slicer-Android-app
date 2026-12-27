"""La vidéo se crée toute seule à la fin d'une impression, avant l'extinction demandée."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from tests.conftest import wait_until
from tests.fake_home import FakeHome
from tests.fake_printer import FakePrinter
from tests.test_plug import cuts, fast, heat, home, plug, powered, work  # noqa: F401


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.timelapse.WATCH", 0.1)
    monkeypatch.setattr("app.alerts.TICK", 0.1)


def entry(result: int, video: int, begin: int = 10, name: str = "Cube.gcode") -> dict:
    return {"task_id": str(begin), "task_name": name, "begin_time": begin, "task_status": result,
            "time_lapse_video_status": video, "time_lapse_video_url": f"/video/{begin}.mp4"}


OLD = entry(1, 1, begin=3)  # une ancienne vidéo du même fichier, jamais créée


def print_all(client: TestClient, fake: FakePrinter, progress: int = 100) -> None:
    fake.history = [entry(4, 1), OLD]
    fake.status["print_status"] = {"filename": "Cube.gcode", "progress": 0, "current_layer": 1, "total_layer": 9}
    work(fake, 2, 2075)
    client.app.state.printer.fresh()
    time.sleep(0.2)
    fake.status["print_status"]["progress"] = progress
    client.app.state.printer.fresh()
    time.sleep(0.2)


def finish(client: TestClient, fake: FakePrinter, result: int = 1, video: int = 1) -> None:
    fake.status["print_status"] = {}
    work(fake, 1, 0)
    client.app.state.printer.fresh()
    time.sleep(0.3)
    fake.history = [entry(result, video), OLD]  # l'historique suit avec un peu de retard


def asked(fake: FakePrinter) -> list[str]:
    return [params["url"] for method, params in fake.commands if method == 1051]


def test_video_is_asked_once(linked: TestClient, fake: FakePrinter) -> None:
    print_all(linked, fake)
    assert not asked(fake)
    finish(linked, fake)
    wait_until(lambda: asked(fake))
    time.sleep(0.6)
    assert asked(fake) == ["/video/10.mp4"]


@pytest.mark.parametrize(("progress", "result", "video"), [(40, 2, 1), (100, 1, 0)])
def test_no_video_for_a_stopped_print_or_without_timelapse(
    linked: TestClient, fake: FakePrinter, monkeypatch, progress: int, result: int, video: int,
) -> None:
    monkeypatch.setattr("app.timelapse.PATIENCE", 0.5)
    print_all(linked, fake, progress)
    finish(linked, fake, result, video)
    time.sleep(1.2)
    assert not asked(fake) and not linked.app.state.plug.hold()


def test_another_print_comes_first(linked: TestClient, fake: FakePrinter) -> None:
    print_all(linked, fake)
    linked.app.state.printer._operation.acquire()  # l'appli envoie déjà la pièce suivante
    finish(linked, fake)
    work(fake, 2, 2901)
    linked.app.state.printer._operation.release()
    time.sleep(0.5)
    assert not asked(fake) and not linked.app.state.plug.hold()


def test_power_is_cut_after_the_video(powered: TestClient, home: FakeHome, fake: FakePrinter) -> None:  # noqa: F811
    fake.status["ztemperature_sensor"] = {"temperature": 25}
    print_all(powered, fake)
    powered.post("/api/printer/power", json={"on": False})
    heat(fake, powered, 30)  # tout est déjà froid : seule la vidéo retient la coupure
    finish(powered, fake)
    wait_until(lambda: asked(fake))
    time.sleep(0.4)
    assert plug(powered)["stopping"] and not cuts(home)  # demandée, pas encore annoncée
    work(fake, 12, 3020)
    powered.app.state.printer.fresh()
    time.sleep(0.5)
    assert plug(powered)["stopping"] and not cuts(home)
    work(fake, 1, 0)
    wait_until(lambda: plug(powered)["on"] is False)
    assert cuts(home) == 1


def test_refused_video_does_not_block_the_power(
    powered: TestClient, home: FakeHome, fake: FakePrinter, monkeypatch,  # noqa: F811
) -> None:
    monkeypatch.setattr("app.timelapse.PATIENCE", 0.6)
    fake.status["ztemperature_sensor"] = {"temperature": 25}
    print_all(powered, fake)
    powered.post("/api/printer/power", json={"on": False})
    heat(fake, powered, 30)
    finish(powered, fake)
    wait_until(lambda: plug(powered)["on"] is False)
    assert len(asked(fake)) == 1


def test_switching_off_while_the_video_is_made(powered: TestClient, home: FakeHome, fake: FakePrinter) -> None:  # noqa: F811
    """« Éteindre » touché juste après la fin, buse encore chaude."""
    heat(fake, powered, 120)
    powered.post("/api/printer/power", json={"on": False})
    work(fake, 12, 3020)
    time.sleep(0.4)
    assert plug(powered)["stopping"] and plug(powered)["notice"] == ""
    heat(fake, powered, 30)
    time.sleep(0.3)
    assert not cuts(home)
    work(fake, 1, 0)
    wait_until(lambda: plug(powered)["on"] is False)
