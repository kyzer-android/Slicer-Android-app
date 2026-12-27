"""De petits projets fabriqués pour les tests, avec les pièges des vrais."""

from __future__ import annotations

import io
import json
import zipfile

BED = (330, 320)  # plateau d'une H2C, plus grand que celui de la Carbon 2
PAINT = {1: "4", 2: "8", 3: "0C", 4: "1C"}


def mesh(size: float, paint: list[int]) -> str:
    """Un cube posé à z=0. `paint` donne le filament des faces, deux triangles chacune."""
    h = size / 2
    points = [(a, b, c) for a in (-h, h) for b in (-h, h) for c in (0, size)]
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    vertices = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in points)
    triangles = "".join(
        f'<triangle v1="{a}" v2="{b}" v3="{c}"'
        + (f' paint_color="{PAINT[paint[i // 2]]}"' if paint and paint[i // 2] else "") + "/>"
        for i, (a, b, c) in enumerate(faces))
    return f"<mesh><vertices>{vertices}</vertices><triangles>{triangles}</triangles></mesh>"


def bambu_project(
    *, size: float = 16, plates: int = 1, paint: list[int] | None = None, layer_gcode: str = "",
    object_settings: dict[str, str] | None = None, bed: tuple[int, int] = BED, zero: tuple[int, int] = (0, 0),
    application: str = "BambuStudio-02.05.03.61", **changes: object,
) -> bytes:
    config = {
        "printer_model": "Bambu Lab H2C", "printer_settings_id": "Bambu Lab H2C 0.4 nozzle",
        "nozzle_diameter": ["0.4", "0.4"], "print_settings_id": "0.16mm High Quality @BBL H2C",
        "printable_area": ["0x0", f"{BED[0]}x0", f"{BED[0]}x{BED[1]}", f"0x{BED[1]}"],
        "machine_start_gcode": "M1002 gcode_claim_action : 2\nM620 M", "machine_max_speed_x": ["1000"],
        "layer_height": "0.16", "wall_loops": "3", "sparse_infill_density": "22%", "sparse_infill_pattern": "gyroid",
        "top_surface_pattern": "globalmonotonicline", "top_one_wall_type": "all top", "enable_support": "0",
        "enable_prime_tower": "1", "prime_tower_width": "60", "wipe_tower_x": ["165"], "wipe_tower_y": ["250"],
        # Les pièges vus sur une vraie H2C : une valeur par buse, -1 et noms inconnus.
        "outer_wall_speed": ["500", "500", "500", "500"], "tree_support_wall_count": "-1",
        "raft_first_layer_expansion": "-1", "ensure_vertical_shell_thickness": "enabled",
        "curr_bed_type": "Textured PEI Plate",
        "filament_colour": ["#FFFFFF", "#C12E1F", "#000000", "#A0A0A0"], "filament_type": ["PLA"] * 4,
        "filament_settings_id": ["Bambu PLA Basic @BBL H2C"] * 4, "nozzle_temperature": ["220"] * 8, **changes,
    }
    items, objects, plate_xml = "", "", ""
    for i in range(plates):
        row, column = divmod(i, 2 if plates > 1 else 1)
        x, y = column * bed[0] * 1.2 + bed[0] / 2 - zero[0], -row * bed[1] * 1.2 + bed[1] / 2 - zero[1]
        items += f'<item objectid="{i + 1}" transform="1 0 0 0 1 0 0 0 1 {x} {y} 0" printable="1"/>'
        extra = "".join(f'<metadata key="{k}" value="{v}"/>' for k, v in (object_settings or {}).items())
        objects += f'<object id="{i + 1}"><metadata key="name" value="Cube {i + 1}"/><metadata key="extruder" value="1"/>{extra}</object>'
        plate_xml += (
            f'<plate><metadata key="plater_id" value="{i + 1}"/><metadata key="filament_maps" value="1 2 1 1"/>'
            f'<model_instance><metadata key="object_id" value="{i + 1}"/><metadata key="instance_id" value="0"/></model_instance></plate>')
    resources = "".join(f'<object id="{i + 1}" type="model">{mesh(size, paint or [])}</object>' for i in range(plates))
    model = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">'
        f'<metadata name="Application">{application}</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
        f'<metadata name="Title">Cube de test</metadata><resources>{resources}</resources><build>{items}</build></model>')
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        "3D/3dmodel.model": model,
        "Metadata/project_settings.config": json.dumps(config),
        "Metadata/model_settings.config": f'<?xml version="1.0" encoding="UTF-8"?><config>{objects}{plate_xml}</config>',
        "Metadata/machine_settings_1.config": '{"machine_start_gcode": "M620 M"}',
        "Metadata/plate_1.gcode": "M620 S255",
    }
    if layer_gcode:
        files["Metadata/custom_gcode_per_layer.xml"] = layer_gcode
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


def family_project(
    printer: str, bed: tuple[int, int] = (256, 256), zero: tuple[int, int] = (0, 0), *,
    application: str = "ElegooSlicer-1.3.2.9", **changes: object,
) -> bytes:
    """Un projet ElegooSlicer ou OrcaSlicer fait pour une autre machine. `zero` : distance du coin au zéro."""
    left, front, right, back = -zero[0], -zero[1], bed[0] - zero[0], bed[1] - zero[1]
    return bambu_project(bed=bed, zero=zero, application=application, **{
        "printer_model": printer, "printer_settings_id": f"{printer} 0.4 nozzle", "nozzle_diameter": ["0.4"],
        "print_settings_id": "0.20mm Strength", "layer_height": "0.2",
        "printable_area": [f"{left}x{front}", f"{right}x{front}", f"{right}x{back}", f"{left}x{back}"],
        "machine_start_gcode": "START_AUTRE_MACHINE", "change_filament_gcode": "M600 AUTRE",
        "only_one_wall_top": "0", "infill_anchor": "300%", "gap_fill_target": "topbottom", "top_surface_pattern": "monotonic",
        "print_flow_ratio": "1.2", "travel_speed": ["900"], "outer_wall_filament_id": "0", "wall_filament": "1",
        "filament_settings_id": ["Elegoo PLA @EC"] * 4, "nozzle_temperature": ["233"] * 4,
        "wipe_tower_x": ["100"], "wipe_tower_y": ["200"], "prime_tower_width": "35", "top_one_wall_type": "", **changes})
