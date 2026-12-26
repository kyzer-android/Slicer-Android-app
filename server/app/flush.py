"""Volumes de purge entre deux couleurs.

Les bobines montées n'ont pas forcément les couleurs du projet : passer du noir
au blanc demande bien plus de purge que l'inverse. On refait donc le calcul
d'ElegooSlicer (src/libslic3r/FlushVolCalc.cpp) avec les vraies couleurs, y
compris sa table propre à la Carbon 2.
"""

from __future__ import annotations

import colorsys
import json
import math
import re
from pathlib import Path

# Filament resté dans la buse, ajouté par le slicer pour la Carbon 2.
NOZZLE_VOLUME = 107

Rgb = tuple[float, float, float]
Rules = dict[tuple[str, str], int]


def load_rules(system_profiles: Path, machine: str) -> Rules:
    try:
        data = json.loads((system_profiles / "Elegoo" / "flush" / "flush_volumes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        (source.upper(), target.upper()): int(volume)
        for rule in data.get("rules", []) if machine in rule.get("printer_name", [])
        for source, target, volume in rule.get("flush_volume_entries", [])
    }


def normalise(colour: str) -> str:
    """#RRGGBB en majuscules. Une couleur absente ou transparente compte comme blanche."""
    match = re.fullmatch(r"#?([0-9A-Fa-f]{6})([0-9A-Fa-f]{2})?", (colour or "").strip())
    if not match or match.group(2) == "00":
        return "#FFFFFF"
    return "#" + match.group(1).upper()


def _rgb(colour: str) -> Rgb:
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _chroma(rgb: Rgb) -> tuple[float, float, float]:
    hue, saturation, value = colorsys.rgb_to_hsv(*rgb)
    radius = saturation * value
    return math.cos(2 * math.pi * hue) * radius, math.sin(2 * math.pi * hue) * radius, value


def _luminance(rgb: Rgb) -> float:
    return rgb[0] * 0.3 + rgb[1] * 0.59 + rgb[2] * 0.11


def volume(source: str, target: str, rules: Rules) -> int:
    source, target = normalise(source), normalise(target)
    if (source, target) in rules:
        return rules[source, target]
    a, b = _rgb(source), _rgb(target)
    (ax, ay, av), (bx, by, bv) = _chroma(a), _chroma(b)
    hue = min(1.2, math.hypot(ax - bx, ay - by))
    before, after = _luminance(a), _luminance(b)
    if after >= before:
        light = (after - before) ** 0.7 * 560
    else:
        light = (before - after) * 80
        hue = min(0.67 * bv + 0.33 * av, hue)
    hue *= 230
    total = math.sqrt(hue * hue + light * light + hue * light)  # angle de 120°
    return int(max(total, 60) + NOZZLE_VOLUME)


def matrix(colours: list[str], rules: Rules) -> list[str]:
    return [
        "0" if i == j else str(volume(source, target, rules))
        for i, source in enumerate(colours) for j, target in enumerate(colours)
    ]


def distance(a: str, b: str) -> float:
    """Écart visuel entre deux couleurs, pour proposer la bobine la plus proche."""
    (r1, g1, b1), (r2, g2, b2) = _rgb(normalise(a)), _rgb(normalise(b))
    mean = (r1 + r2) / 2
    return math.sqrt((2 + mean) * (r1 - r2) ** 2 + 4 * (g1 - g2) ** 2 + (3 - mean) * (b1 - b2) ** 2)
