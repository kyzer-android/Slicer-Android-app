"""Configuration, lue une seule fois dans les variables d'environnement."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

MIN_TOKEN_LENGTH = 16
NOZZLES = ("0.2", "0.4", "0.6", "0.8")


def machine_name(nozzle: str) -> str:
    return f"Elegoo Centauri Carbon 2 {nozzle} nozzle"


@dataclass(frozen=True)
class Settings:
    api_token: str
    data_dir: Path
    slicer_bin: Path
    system_profiles: Path
    machine: str = "Elegoo Centauri Carbon 2 0.4 nozzle"
    printer_model: str = "Elegoo Centauri Carbon 2"
    printer_host: str = ""
    printer_serial: str = ""
    printer_access_code: str = "123456"
    firebase_credentials: str = field(default="", repr=False)
    mqtt_port: int = 1883
    http_port: int = 80
    camera_port: int = 8080
    max_upload_mb: int = 300
    slice_timeout_s: int = 1800
    keep_jobs: int = 20

    @property
    def nozzle(self) -> str:
        """Diamètre de buse, tiré du nom de la machine (« ... 0.4 nozzle »)."""
        return self.machine.split()[-2]

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        token = env.get("API_TOKEN", "").strip()
        if len(token) < MIN_TOKEN_LENGTH:
            raise SystemExit(
                f"API_TOKEN manquant ou trop court ({MIN_TOKEN_LENGTH} caractères minimum). "
                "Exemple pour en créer un : openssl rand -hex 24"
            )
        nozzle = env.get("PRINTER_NOZZLE", "").strip() or "0.4"
        if nozzle not in NOZZLES:
            raise SystemExit(f"PRINTER_NOZZLE doit être parmi : {', '.join(NOZZLES)}")
        slicer = Path(env.get("SLICER_DIR", "/opt/elegoo-slicer"))
        return cls(
            api_token=token,
            data_dir=Path(env.get("DATA_DIR", "/data")),
            slicer_bin=slicer / "AppRun",
            system_profiles=slicer / "resources" / "profiles",
            machine=machine_name(nozzle),
            printer_host=env.get("PRINTER_HOST", "").strip(),
            printer_serial=env.get("PRINTER_SERIAL", "").strip(),
            # Sans code défini sur l'écran, la machine attend « 123456 ».
            printer_access_code=env.get("PRINTER_ACCESS_CODE", "").strip() or "123456",
            firebase_credentials=env.get("FIREBASE_CREDENTIALS_BASE64", ""),
            max_upload_mb=int(env.get("MAX_UPLOAD_MB") or 300),
            slice_timeout_s=int(env.get("SLICE_TIMEOUT_S") or 1800),
            keep_jobs=int(env.get("KEEP_JOBS") or 20),
        )
