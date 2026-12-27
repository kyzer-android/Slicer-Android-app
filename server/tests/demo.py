"""Le vrai serveur et le vrai slicer, devant une imprimante simulée : pour essayer l'appli sans machine.

    python -m tests.demo            lance le serveur (imprimante : 127.0.0.1, code secret42, série CC2TEST0001)
    python -m tests.demo DOSSIER    y écrit deux modèles d'essai
"""

from __future__ import annotations

import io
import os
import struct
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import uvicorn
from PIL import Image, ImageDraw

from app.config import Settings
from app.main import create_app
from tests import fake_printer
from tests.bambu_project import bambu_project

TOKEN = "jeton-de-demonstration"


def picture() -> bytes:
    image = Image.new("RGB", (640, 360), "#26332f")
    draw = ImageDraw.Draw(image)
    draw.rectangle((90, 250, 550, 280), fill="#8a9994")
    draw.rectangle((270, 150, 370, 250), fill="#58c7ab")
    out = io.BytesIO()
    image.save(out, "JPEG")
    return out.getvalue()


def stl(size: float = 20) -> bytes:
    points = [(a, b, c) for a in (0, size) for b in (0, size) for c in (0, size)]
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return bytes(80) + struct.pack("<I", len(faces)) + b"".join(
        struct.pack("<12fH", 0, 0, 0, *points[a], *points[b], *points[c], 0) for a, b, c in faces)


def main() -> None:
    if len(sys.argv) > 1:
        folder = Path(sys.argv[1])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "bambu.3mf").write_bytes(bambu_project(
            paint=[1, 3, 3, 3, 3, 3], outer_wall_speed=["60"], inner_wall_speed=["300"], sparse_infill_speed=["100"],
            default_acceleration=["4000"], fan_min_speed=["60"] * 4, fan_max_speed=["100"] * 4,
            additional_cooling_fan_speed=["75"] * 4))
        (folder / "cube.stl").write_bytes(stl())
        return
    fake_printer.JPEG = picture()
    fake = fake_printer.FakePrinter()
    for tray, colour in zip(fake.trays, ("#F5F5F5", "#101010", "#FFFFFF", "#D02020"), strict=True):
        tray["filament_color"] = colour
    env = {**os.environ, "API_TOKEN": TOKEN, "DATA_DIR": tempfile.mkdtemp()}
    settings = replace(Settings.from_env(env), mqtt_port=fake.mqtt_port, http_port=fake.http_port, camera_port=fake.camera_port)
    uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
