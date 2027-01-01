"""Bobines montées et profil de tranchage qui va avec.

On choisit une bobine, jamais un type de filament : le profil est déduit de ce
que l'imprimante sait d'elle, ou de ce qui a été choisi une fois dans l'appli.
"""

from __future__ import annotations

from typing import Any

from . import conversion, filaments, flush
from .errors import AppError
from .presets import PresetStore
from .printer import DIRECT_TRAY, Printer
from .store import Store
from .words import tr

Tray = dict[str, Any]

# La bobine posée à côté, reliée à la tête sans passer par le CANVAS : c'est ainsi
# qu'on imprime le TPU. L'imprimante ne sait rien d'elle.
DIRECT: Tray = {
    "canvas_id": None, "tray_id": DIRECT_TRAY, "label": tr("Directe"), "loaded": True, "active": False,
    "material": "TPU", "name": "TPU", "brand": "", "colour": "#808080", "direct": True,
}


class Trays:
    def __init__(self, store: Store, presets: PresetStore, printer: Printer):
        self.store, self.presets, self.printer = store, presets, printer

    def current(self) -> tuple[bool, list[Tray]]:
        """Bobines en direct ou, imprimante éteinte, les dernières connues."""
        status = self.printer.status()
        live = bool(status["online"])
        trays = status["trays"] if live else self.store.last_trays()
        return live, [self._with_preset(tray) for tray in [*trays, DIRECT]]

    def _with_preset(self, tray: Tray) -> Tray:
        if not tray["loaded"]:
            return {**tray, "preset": None, "preset_chosen": False}
        chosen = self.store.chosen_preset(tray)
        valid = {p["name"] for p in self.presets.compatible("filament")}
        if chosen in valid:
            return {**tray, "preset": chosen, "preset_chosen": True}
        guess = self.presets.for_tray(tray["brand"], tray["material"], tray["name"])
        return {**tray, "preset": guess, "preset_chosen": False}

    def get(self, tray_id: int) -> Tray:
        _, trays = self.current()
        tray = next((t for t in trays if t["tray_id"] == tray_id), None)
        if tray is None:
            raise AppError(tr("La bobine {1} n'existe pas", tray_id + 1), 404)
        return tray

    def choose_preset(self, tray_id: int, preset: str | None) -> Tray:
        tray = self.get(tray_id)
        if preset:
            full = self.presets.require("filament", preset)
            material = (full.get("filament_type") or [""])[0]
            if material.upper() != tray["material"].upper():
                raise AppError(
                    tr("Ce profil est pour du {1}, mais {2} contient du {3}", material, tray["label"], tray["material"]))
        self.store.choose_preset(tray, preset)
        return self._with_preset(tray)

    def set_filament(self, tray_id: int, brand: str, name: str, colour: str) -> Tray:
        """Enregistre dans l'imprimante ce que contient une bobine ; son profil en est déduit."""
        material = filaments.BY_NAME.get(name)
        if material is None or (brand == "ELEGOO" and not material.elegoo):
            raise AppError(tr("L'imprimante ne connaît pas « {1} {2} »", brand, name))
        tray = self.printer.set_filament(tray_id, brand, material, colour)
        self.store.choose_preset(tray, None)
        return self._with_preset(tray)

    def catalogue(self) -> dict[str, Any]:
        """Ce qu'on peut déclarer, avec le profil de tranchage qui en découlera."""
        return {
            "brands": filaments.BRANDS, "colours": filaments.COLOURS,
            "materials": [{
                "name": m.name, "material": m.material, "elegoo": m.elegoo,
                "presets": {brand: self.presets.for_tray(brand, m.material, m.name) for brand in filaments.BRANDS},
            } for m in filaments.MATERIALS],
        }

    def select(self, tray_ids: list[int | None], materials: tuple[str, ...] = ()) -> list[Tray]:
        """Les bobines choisies, une par couleur du modèle.

        Une couleur déclarée mais inutilisée n'a pas de bobine : elle reçoit la
        première choisie, et `unused` interdit de l'imprimer. `materials` : les
        seules matières permises, pour une pièce convertie.
        """
        first = next((t for t in tray_ids if t is not None), None)
        if first is None:
            raise AppError(tr("Choisis une bobine"))
        picked = []
        for tray_id in tray_ids:
            unused = tray_id is None
            tray_id = first if tray_id is None else tray_id
            tray = self.get(tray_id)
            if not tray["loaded"]:
                raise AppError(tr("L'emplacement {1} est vide", tray["label"]), 409)
            if not tray["preset"]:
                raise AppError(tr("Choisis d'abord un profil pour la bobine {1} ({2})", tray["label"], tray["material"]), 409)
            if materials and tray["material"].upper() not in materials:
                raise AppError(
                    tr("Cette pièce est convertie en {1}, mais {2} contient du {3}", "/".join(materials), tray["label"], tray["material"]), 409)
            picked.append({
                **{k: tray[k] for k in ("tray_id", "label", "colour", "material", "name", "preset")}, "unused": unused})
        if len({t["tray_id"] == DIRECT_TRAY for t in picked}) > 1:
            raise AppError(tr("La bobine directe s'imprime seule, sans celles du CANVAS"), 409)
        return picked

    def planned(
        self, filaments: list[dict[str, Any]], used: list[int], materials: tuple[str, ...] = (), asked: str = "",
    ) -> list[Tray]:
        """Un filament par couleur, pour trancher sans choisir de bobine.

        La matière est celle du modèle, ou `asked` s'il ne la dit pas. Le profil est
        celui d'une bobine chargée de cette matière, sinon le profil Elegoo standard.
        """
        _, trays = self.current()
        loaded = [t for t in trays if t["loaded"] and t["preset"]]

        def plan(slot: int) -> Tray:
            model = filaments[slot] if filaments else {"material": "", "colour": ""}
            wanted = (model["material"] or asked).upper()
            # Une pièce convertie en ABS/ASA accepte les deux.
            allowed = materials if materials and wanted not in materials else (wanted,)
            if not allowed[0]:
                raise AppError(tr("Choisis une matière"))
            direct = conversion.family(allowed[0]) == "TPU"
            same = [t for t in loaded if t["material"].upper() in allowed and (t["tray_id"] == DIRECT_TRAY) == direct]
            closest = min(same, key=lambda t: flush.distance(t["colour"], model["colour"]), default=None)
            standard = ((m, self.presets.for_tray("ELEGOO", m, m)) for m in allowed)
            material, preset = (closest["material"], closest["preset"]) if closest else next((f for f in standard if f[1]), (allowed[0], None))
            if not preset:
                raise AppError(tr("Aucun profil connu pour cette matière : {1}. Convertis la pièce dans une autre.", material), 409)
            # Un projet garde ses couleurs : la purge en dépend. Un STL prend celle de la bobine.
            colour = closest["colour"] if closest and (direct or not filaments) else model["colour"]
            return {**(DIRECT if direct else {"tray_id": None}), "material": material, "colour": colour, "preset": preset, "unused": False}

        found = {slot: plan(slot) for slot in used}
        if len({t["tray_id"] for t in found.values()}) > 1:
            raise AppError(tr("La bobine directe s'imprime seule, sans celles du CANVAS"), 409)
        # Une couleur déclarée mais inutilisée prend le premier filament : le slicer en veut un par couleur.
        first = found[min(found)]
        return [found.get(slot) or {**first, "unused": True} for slot in range(len(filaments) or 1)]

    def suggest(self, filaments: list[dict[str, Any]], materials: tuple[str, ...] = ()) -> list[int | None]:
        """Pour chaque couleur du modèle, la bobine la plus ressemblante parmi celles de sa matière.

        `materials` : la matière d'une pièce convertie, à la place de celle du modèle.
        """
        _, trays = self.current()
        usable = [t for t in trays if t["loaded"] and t["preset"] and t["tray_id"] != DIRECT_TRAY]

        def fitting(allowed: tuple[str, ...]) -> list[Tray]:
            return [t for t in usable if not allowed or t["material"].upper() in allowed]

        def best(filament: dict[str, Any]) -> int | None:
            allowed = materials or conversion.compatible(filament["material"])
            if "TPU" in allowed:
                return DIRECT_TRAY
            closest = min(fitting(allowed), key=lambda t: flush.distance(t["colour"], filament["colour"]), default=None)
            return closest["tray_id"] if closest else None

        if filaments:
            return [best(f) for f in filaments]
        if "TPU" in materials:
            return [DIRECT_TRAY]
        return [next((t["tray_id"] for t in fitting(materials)), None)]  # STL : une seule bobine, la première prête

    def check(self, job: dict[str, Any]) -> list[str]:
        """Avertissements avant de lancer. Lève une erreur si le tranchage ne convient plus."""
        if job["nozzle"] != self.store.current.nozzle:
            raise AppError(
                tr("Tranché pour une buse de {1} mm, la tienne est réglée sur {2} mm. Il faut retrancher.", job["nozzle"], self.store.current.nozzle), 409)
        warnings = []
        used = [job["request"]["trays"][tool] for tool in job["tools"]]
        # La bobine directe imprime tout, de quelque couleur que soit la pièce dans le projet.
        if any(t["unused"] and t["tray_id"] != DIRECT_TRAY for t in used):
            raise AppError(tr("Cette pièce utilise une couleur sans bobine choisie. Il faut retrancher."), 409)
        for before in used:
            now = self.get(before["tray_id"])
            if not now["loaded"]:
                raise AppError(tr("L'emplacement {1} est vide", now["label"]), 409)
            if now["preset"] != before["preset"]:
                raise AppError(
                    tr("La bobine {1} a changé depuis le tranchage ({2} avant, {3} maintenant). Il faut retrancher.", now["label"], before["name"] or before["material"], now["name"] or now["material"]), 409)
            if flush.normalise(now["colour"]) != flush.normalise(before["colour"]):
                warnings.append(tr("La couleur de {1} a changé depuis le tranchage", now["label"]))
        if len({t["material"].upper() for t in used}) > 1:
            warnings.append(tr("Cette pièce mélange plusieurs matières : elles risquent de ne pas coller entre elles"))
        return warnings
