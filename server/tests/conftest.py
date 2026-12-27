from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_printer import CODE, SERIAL, FakePrinter

TOKEN = "jeton-de-test-0123456789"
MACHINE = "Elegoo Centauri Carbon 2 0.4 nozzle"


def wait_until(check: Callable[[], object], timeout: float = 10) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "délai dépassé"
        time.sleep(0.05)


@pytest.fixture
def profiles(tmp_path: Path) -> Path:
    """Quelques profils minimaux, pour tester sans ElegooSlicer."""
    root = tmp_path / "profiles"
    entries = [
        ("machine", {"name": MACHINE, "printable_area": ["0x0", "256x0", "256x256", "0x256"]}),
        ("process", {"name": "commun", "instantiation": "false", "wall_loops": "2", "layer_height": "0.2",
                     "outer_wall_speed": ["160"], "inner_wall_speed": ["200"], "sparse_infill_speed": ["200"],
                     "default_acceleration": ["10000"]}),
        ("process", {"name": "0.20mm Standard", "inherits": "commun", "compatible_printers": [MACHINE]}),
        ("process", {"name": "Autre machine", "inherits": "commun", "compatible_printers": ["Neptune 4"]}),
        ("filament", {"name": "Elegoo PLA @ECC2", "filament_type": ["PLA"], "nozzle_temperature": ["210"],
                      "filament_colour": ["#000000"], "compatible_printers": [MACHINE]}),
        ("filament", {"name": "Elegoo PETG @ECC2", "filament_type": ["PETG"], "nozzle_temperature": ["240"],
                      "compatible_printers": [MACHINE]}),
        ("filament", {"name": "Elegoo ASA @ECC2", "filament_type": ["ASA"], "compatible_printers": [MACHINE]}),
        ("filament", {"name": "Elegoo TPU 95A @ECC2", "filament_type": ["TPU"], "compatible_printers": [MACHINE]}),
        ("filament", {"name": "Elegoo PLA Silk @ECC2", "inherits": "Elegoo PLA @ECC2"}),
        ("filament", {"name": "Generic PLA @Elegoo Centauri", "inherits": "Elegoo PLA @ECC2"}),
        ("machine", {"name": MACHINE.replace("0.4", "0.6")}),
        ("process", {"name": "0.30mm Standard", "inherits": "commun", "layer_height": "0.3",
                     "compatible_printers": [MACHINE.replace("0.4", "0.6")]}),
    ]
    for i, (kind, data) in enumerate(entries):
        folder = root / "Elegoo" / kind
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{i}.json").write_text(json.dumps({"type": kind, "instantiation": "true", **data}))
    return root


@pytest.fixture
def settings(tmp_path: Path, profiles: Path) -> Settings:
    return Settings(api_token=TOKEN, data_dir=tmp_path / "data", slicer_bin=Path("/bin/false"), system_profiles=profiles)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as test_client:
        yield test_client


@pytest.fixture
def fake() -> Iterator[FakePrinter]:
    printer = FakePrinter()
    yield printer
    printer.close()


@pytest.fixture
def linked(settings: Settings, fake: FakePrinter) -> Iterator[TestClient]:
    """Un serveur connecté à l'imprimante simulée."""
    app = create_app(replace(
        settings, printer_host="127.0.0.1", printer_serial=SERIAL, printer_access_code=CODE,
        mqtt_port=fake.mqtt_port, http_port=fake.http_port, camera_port=fake.camera_port))
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as test_client:
        wait_until(lambda: app.state.printer.status()["online"])
        yield test_client


@pytest.fixture
def slicer_dir() -> Path:
    path = os.environ.get("SLICER_DIR")
    if not path:
        pytest.skip("SLICER_DIR absent : ElegooSlicer n'est pas installé")
    return Path(path)
