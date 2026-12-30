"""Les infos de tranchage gardées à côté de chaque G-code."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.slicings import Slicings, describe
from tests.conftest import wait_until
from tests.fake_printer import FakePrinter
from tests.test_mesh import add, box, sliced

CONFIG = {
    "filament_settings_id": '"Elegoo PLA @ECC2";"Elegoo PETG @ECC2";"Elegoo PLA @ECC2"', "print_settings_id": "0.20mm Standard @Elegoo CC2 0.4 nozzle",
    "layer_height": "0.2", "wall_loops": "2", "sparse_infill_density": "15%", "enable_support": "0",
    "nozzle_temperature": "210,240,210", "textured_plate_temp": "60,70,60", "hot_plate_temp": "55,65,55",
}


def test_only_what_is_printed_is_told() -> None:
    assert describe(CONFIG, [0, 2], "textured") == {
        "filament": "Elegoo PLA", "profile": "0.20mm Standard", "layer": "0.2", "walls": "2", "infill": "15%", "supports": "no",
        "nozzle": "210", "bed": "60"}
    both = describe(CONFIG, [0, 1], "smooth")
    assert (both["filament"], both["nozzle"], both["bed"]) == ("Elegoo PLA, Elegoo PETG", "210, 240", "55, 65")
    assert describe({}, [0], "textured") == {}


def test_one_text_file_for_each_piece(tmp_path) -> None:
    kept = Slicings(tmp_path)
    kept.keep("a_PLA.gcode", {"filament": "Mon\nPLA = 1"}, 1_798_700_000)
    assert (tmp_path / "slicings" / "a_PLA.gcode.txt").read_text() == "date = 2026-12-31T06:53:20+00:00\nfilament = Mon PLA = 1\n"
    assert kept.get("a_PLA.gcode") == {"date": 1_798_700_000, "filament": "Mon PLA = 1"}
    kept.keep("a_PLA.gcode", None, 5)  # remplacé par un tranchage sans infos
    assert kept.get("a_PLA.gcode") is None
    for name in ("../a.gcode", "x/../../a.gcode", "圣诞.gcode"):
        kept.keep(name, {"filament": "PLA"}, 5)
        assert kept.get(name) is None
    assert [p.name for p in tmp_path.rglob("*")] == ["slicings"]


def test_kept_after_the_print_and_gone_with_the_file(linked: TestClient, fake: FakePrinter) -> None:
    jobs = linked.app.state.jobs
    job = sliced(linked, add(linked, box(20, 20, 20), "b.stl"), "a")
    jobs._update(job, details={"filament": "Elegoo PLA"})
    linked.post(f"/api/jobs/{job}/upload")
    jobs.finished("piece1.gcode")
    assert not list(jobs.jobs.iterdir())
    fake.files["ailleurs.gcode"] = {"filename": "ailleurs.gcode", "size": 1, "type": "file"}
    fake.files["piece1.gcode"] = {"filename": "piece1.gcode", "size": 1, "type": "file"}
    told = {f["filename"]: f["slicing"] for f in linked.get("/api/printer/files").json()}
    assert told == {"ailleurs.gcode": None, "piece1.gcode": {"date": 1, "filament": "Elegoo PLA"}}
    assert linked.delete("/api/printer/files/piece1.gcode").status_code == 204
    assert linked.app.state.slicings.get("piece1.gcode") is None


def test_a_stop_waits_for_the_leveling(linked: TestClient, fake: FakePrinter) -> None:
    def shown(state: int, step: int) -> tuple[str, str]:
        fake.move(state, step)
        wait_until(lambda: linked.app.state.printer._journal_step == (state, step))
        status = linked.get("/api/printer/status").json()
        return status["step"], status["stopping"]

    assert shown(2, 2901) == ("Nivellement", "")
    fake.busy = True
    assert linked.post("/api/printer/stop", json={"confirm": True}).status_code == 204
    assert shown(2, 2902) == ("Arrêt demandé", "L'imprimante s'arrêtera à la fin du nivellement.")
    assert shown(2, 1405) == ("Arrêt demandé", "L'imprimante s'arrêtera après l'étape en cours.")
    assert shown(2, 2503) == ("Arrêt en cours", "")
    assert shown(1, 0)[1] == ""
    assert shown(2, 2901) == ("Nivellement", "")  # l'impression suivante n'est pas concernée
