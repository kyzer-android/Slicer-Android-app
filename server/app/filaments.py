"""Ce que l'imprimante propose pour décrire une bobine.

Mêmes marques, matières, codes et couleurs que la page intégrée à la Carbon 2 :
elle n'accepte que ses propres noms.
"""

from __future__ import annotations

from dataclasses import dataclass

BRANDS = ("ELEGOO", "Generic")


@dataclass(frozen=True)
class Material:
    name: str
    material: str
    code: str
    min_temp: int
    max_temp: int
    elegoo: bool  # existe dans la marque ELEGOO ; toutes existent en « Generic »


MATERIALS = (
    Material("PLA", "PLA", "0x0000", 190, 230, elegoo=True),
    Material("PLA+", "PLA", "0x0001", 190, 230, elegoo=True),
    Material("PLA PRO", "PLA", "0x0002", 190, 230, elegoo=True),
    Material("PLA Silk", "PLA", "0x0003", 190, 230, elegoo=True),
    Material("PLA-CF", "PLA", "0x0004", 210, 240, elegoo=True),
    Material("PLA Carbon", "PLA", "0x0005", 190, 230, elegoo=False),
    Material("PLA Matte", "PLA", "0x0006", 190, 230, elegoo=True),
    Material("PLA Fluo", "PLA", "0x0007", 190, 230, elegoo=False),
    Material("PLA Wood", "PLA", "0x0008", 190, 230, elegoo=True),
    Material("PLA Basic", "PLA", "0x0009", 190, 230, elegoo=True),
    Material("RAPID PLA+", "PLA", "0x000A", 190, 230, elegoo=True),
    Material("PLA Marble", "PLA", "0x000B", 190, 230, elegoo=True),
    Material("PLA Galaxy", "PLA", "0x000C", 190, 230, elegoo=True),
    Material("PLA Red Copper", "PLA", "0x000D", 190, 230, elegoo=True),
    Material("PLA Sparkle", "PLA", "0x000E", 190, 230, elegoo=False),
    Material("PETG", "PETG", "0x0100", 230, 260, elegoo=True),
    Material("PETG-CF", "PETG", "0x0101", 240, 270, elegoo=True),
    Material("PETG-GF", "PETG", "0x0102", 240, 270, elegoo=True),
    Material("PETG PRO", "PETG", "0x0103", 230, 260, elegoo=True),
    Material("PETG Translucent", "PETG", "0x0104", 230, 260, elegoo=True),
    Material("RAPID PETG", "PETG", "0x0105", 230, 260, elegoo=True),
    Material("ABS", "ABS", "0x0200", 240, 280, elegoo=True),
    Material("ABS-GF", "ABS", "0x0201", 240, 280, elegoo=False),
    Material("TPU", "TPU", "0x0300", 220, 240, elegoo=False),
    Material("TPU 95A", "TPU", "0x0301", 220, 240, elegoo=True),
    Material("RAPID TPU 95A", "TPU", "0x0302", 220, 240, elegoo=True),
    Material("PA", "PA", "0x0400", 260, 290, elegoo=False),
    Material("PA-CF", "PA", "0x0401", 260, 300, elegoo=False),
    Material("PAHT-CF", "PA", "0x0402", 280, 320, elegoo=True),
    Material("PA6", "PA", "0x0403", 260, 290, elegoo=False),
    Material("PA6-CF", "PA", "0x0404", 270, 310, elegoo=False),
    Material("PA12", "PA", "0x0405", 240, 270, elegoo=False),
    Material("PA12-CF", "PA", "0x0406", 260, 290, elegoo=False),
    Material("CPE", "CPE", "0x0500", 220, 250, elegoo=False),
    Material("PC", "PC", "0x0600", 260, 290, elegoo=True),
    Material("PCTG", "PC", "0x0601", 260, 290, elegoo=False),
    Material("PC-FR", "PC", "0x0602", 260, 290, elegoo=True),
    Material("PVA", "PVA", "0x0700", 180, 210, elegoo=False),
    Material("ASA", "ASA", "0x0800", 240, 280, elegoo=True),
    Material("BVOH", "BVOH", "0x0900", 190, 210, elegoo=False),
    Material("EVA", "EVA", "0x0A00", 180, 220, elegoo=False),
    Material("HIPS", "HIPS", "0x0B00", 220, 250, elegoo=False),
    Material("PP", "PP", "0x0C00", 210, 250, elegoo=False),
    Material("PP-CF", "PP", "0x0C01", 220, 260, elegoo=False),
    Material("PP-GF", "PP", "0x0C02", 230, 250, elegoo=False),
    Material("PPA", "PPA", "0x0D00", 290, 310, elegoo=False),
    Material("PPA-CF", "PPA", "0x0D01", 300, 320, elegoo=False),
    Material("PPA-GF", "PPA", "0x0D02", 290, 310, elegoo=False),
    Material("PPS", "PPS", "0x0E00", 330, 340, elegoo=False),
    Material("PPS-CF", "PPS", "0x0E01", 340, 360, elegoo=False),
)
BY_NAME = {m.name: m for m in MATERIALS}

COLOURS = (
    "#FFFFFF", "#FFF242", "#DBF47A", "#09CC3A", "#077747", "#0B6283", "#0BE2A0", "#74D9F3",
    "#48A7FA", "#2850DF", "#433089", "#A03BF7", "#F32FF8", "#D4B1DD", "#F95D77", "#F72221",
    "#7C4C00", "#F88D36", "#FCEBD7", "#D2C5A3", "#AF7832", "#898989", "#BCBCBC", "#000000",
)
