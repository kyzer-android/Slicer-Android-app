"""Les codes d'erreur de l'imprimante, en clair, avec quoi faire.

Les codes et leur sens viennent de la page de contrôle fournie avec ElegooSlicer
1.5.3.5. Il y a deux listes : le refus d'une commande, et la panne que la machine
signale d'elle-même (`exception_status`).
"""

from __future__ import annotations

from typing import Any

from .errors import AppError
from .words import tr

BUSY, NOT_PRINTING, NO_BED_MESH = 1009, 1010, 1026

_UPLOAD = tr("L'envoi du fichier a échoué. Réessaie.")
_DATA = tr("L'imprimante a un problème de données. Réessaie plus tard ou redémarre-la.")
_PICTURE = tr("L'aperçu de cette pièce est introuvable.")

REFUSALS = {
    109: tr("Aucun filament détecté. Charge une bobine avant d'imprimer."),
    1000: tr("Le code d'accès de l'imprimante est refusé. Vérifie-le dans les réglages."),
    1001: tr("L'imprimante ne connaît pas cette commande. Son firmware est peut-être trop ancien ou trop récent."),
    1002: tr("L'imprimante n'arrive pas à ouvrir le dossier. Redémarre-la, puis réessaie."),
    1003: tr("L'imprimante refuse un des réglages envoyés. Réessaie."),
    1004: tr("L'imprimante n'arrive pas à enregistrer le fichier. Redémarre-la, puis réessaie."),
    1005: tr("Le code d'accès n'a pas pu être mis à jour. Réessaie."),
    1007: tr("L'imprimante n'arrive pas à supprimer le fichier. Redémarre-la, puis réessaie."),
    1008: _DATA,
    BUSY: tr("L'imprimante est occupée. Attends qu'elle ait fini, puis réessaie."),
    NOT_PRINTING: tr("Aucune impression n'est en cours."),
    1011: tr("La copie du fichier a échoué. Réessaie plus tard ou redémarre l'imprimante."),
    1012: tr("Cette impression n'existe plus dans l'historique. Actualise la liste."),
    1013: _DATA,
    1014: tr("Ce G-code n'est pas valide pour l'imprimante. Tranche à nouveau la pièce."),
    1015: _PICTURE,
    1016: _PICTURE,
    1017: tr("Clé USB non détectée. Rebranche-la ou redémarre l'imprimante."),
    1018: tr("La clé USB a été retirée. Remets-la, puis réessaie."),
    1019: tr("La vidéo du timelapse n'a pas pu être créée. Réessaie plus tard ou redémarre l'imprimante."),
    1020: tr("La vidéo du timelapse est introuvable. Actualise la liste."),
    1021: tr("Le fichier à imprimer est introuvable sur l'imprimante. Actualise la liste."),
    NO_BED_MESH: tr("Le plateau n'a pas encore été nivelé."),
    1036: tr("Un module de l'imprimante n'est pas détecté. Regarde sur son écran si sa mise à jour est terminée."),
    9000: _UPLOAD, 9001: _UPLOAD, 9002: _UPLOAD, 9003: _UPLOAD,
    9004: tr("Le fichier a été abîmé pendant l'envoi. Réessaie."),
    9005: tr("Il n'y a rien à annuler."),
    9006: tr("L'annulation a échoué. Réessaie."),
    9007: _UPLOAD, 9008: _UPLOAD, 9009: _UPLOAD, 9010: _UPLOAD,
}

_EMPTY_SPOOL = tr("Bobine vide. Recharge-la dans le même emplacement, puis touche Reprendre.")
_SENSOR = tr("Éteins l'imprimante et vérifie son branchement. Si ça revient, contacte Elegoo.")
_RESTART = tr("Redémarre l'imprimante. Si ça revient, contacte Elegoo.")
_STUCK = tr("Le filament est resté coincé dans la tête. Retire-le à la main, buse froide et imprimante à l'arrêt.")
_NO_FLOW = tr("Le filament n'avance plus dans la tête. Vérifie qu'il n'est ni coincé ni emmêlé, et que la buse n'est pas bouchée.")
_COVER = tr("La façade de la tête est mal fixée. Remets-la bien en place.")
_CUTTER = tr("Le levier du coupe-filament est resté enfoncé. Libère-le.")

FAULTS = {
    101: tr("Le plateau ne chauffe pas comme prévu. {1}", _RESTART),
    102: tr("La sonde de température du plateau est débranchée. {1}", _SENSOR),
    103: tr("La buse ne chauffe pas comme prévu. {1}", _RESTART),
    104: tr("La sonde de température de la buse est débranchée. {1}", _SENSOR),
    105: tr("La sonde de température de la buse est en court-circuit. {1}", _SENSOR),
    106: tr("La sonde de température du plateau est en court-circuit. {1}", _SENSOR),
    107: tr("La tête a trop chauffé et s'est mise en sécurité. Éteins l'imprimante et laisse-la refroidir."),
    108: tr("Le plateau a trop chauffé et s'est mis en sécurité. Éteins l'imprimante et laisse-la refroidir."),
    109: _EMPTY_SPOOL,
    205: tr("La sonde de température du caisson est débranchée. {1}", _SENSOR),
    206: tr("La sonde de température du caisson est en court-circuit. {1}", _SENSOR),
    304: tr("La mise à zéro de la hauteur a échoué. Vérifie que le plateau est bien posé et que rien ne gêne la tête."),
    401: tr("Le capteur de vibrations ne répond pas. {1}", _RESTART),
    605: tr("Le capteur de pression donne des mesures anormales. {1}", _RESTART),
    701: tr("Le ventilateur de la carte mère ne tourne pas normalement. Vérifie que rien ne le bloque."),
    702: tr("Le ventilateur de refroidissement de la tête ne tourne pas normalement. Vérifie que rien ne le bloque."),
    703: tr("Le ventilateur de la pièce ne tourne pas normalement. Vérifie que rien ne le bloque."),
    704: tr("Le nivellement a échoué. Vérifie que le plateau est propre et bien posé, et que la buse est propre, puis réessaie."),
    705: tr("Le ventilateur auxiliaire ne tourne pas normalement. Vérifie que rien ne le bloque."),
    706: tr("Le ventilateur du caisson ne tourne pas normalement. Vérifie que rien ne le bloque."),
    707: _COVER,
    801: tr("La carte mère ne communique plus avec la tête. {1}", _RESTART),
    802: tr("Le capteur de nivellement ne communique plus. {1}", _RESTART),
    803: tr("Erreur système de l'imprimante. Si une bobine est vide, recharge-la ; sinon, redémarre l'imprimante."),
    901: tr("Il fait trop chaud dans le caisson. Ouvre la porte ou retire le capot."),
    902: tr("Le caisson a trop chauffé et s'est mis en sécurité. Éteins l'imprimante et laisse-la refroidir."),
    903: tr("L'électronique des moteurs a trop chauffé. Éteins l'imprimante et laisse-la refroidir."),
    904: tr("La clé USB est pleine. Fais de la place ou change-la."),
    905: tr("La clé USB est illisible. Rebranche-la ou change-la."),
    906: tr("La mise à jour de l'imprimante a échoué. Redémarre-la, puis réessaie."),
    1101: tr("La grille d'aération ne s'ouvre pas. Vérifie que rien ne la bloque."),
    1102: tr("La grille d'aération ne se ferme pas. Vérifie que rien ne la bloque."),
    1103: tr("Le moteur de l'axe X est en défaut. {1}", _RESTART),
    1104: tr("Le moteur de l'axe Y est en défaut. {1}", _RESTART),
    1105: tr("Le moteur de l'axe Z est en défaut. {1}", _RESTART),
    1106: tr("Le moteur qui pousse le filament est en défaut. {1}", _RESTART),
    1210: tr("Le CANVAS ne communique plus. Vérifie son câble, puis redémarre l'imprimante."),
    1211: _EMPTY_SPOOL,
    1220: tr("Le moteur qui pousse le filament a un problème. Vérifie que le filament n'est pas coincé."),
    1231: tr("Le filament n'a pas été coupé. Vérifie le coupe-filament."),
    1232: _CUTTER,
    1241: tr("Le filament n'a pas pu être chargé. Vérifie qu'il n'est pas emmêlé et que son bout est bien coupé."),
    1242: _STUCK,
    1243: _NO_FLOW,
    1244: _NO_FLOW,
    1251: _NO_FLOW,
    1252: _STUCK,
    1261: _COVER,
    1262: _CUTTER,
    1263: _NO_FLOW,
    1264: _NO_FLOW,
    1265: _NO_FLOW,
    1266: tr("La tête détecte mal le filament. Retire celui qui reste dans la tête et dans le tube, puis reprends."),
    1267: tr("Aucun filament dans la tête. Il est peut-être cassé dans le tube : vérifie avant de reprendre."),
    1300: tr("Le fichier en cours d'impression n'est plus lisible. Relance l'impression."),
}


class Refused(AppError):
    """Une commande refusée par l'imprimante."""

    def __init__(self, code: int):
        super().__init__(refusal(code), 409 if code in (BUSY, NOT_PRINTING, NO_BED_MESH) else 502)
        self.code = code


class LevelingNeeded(AppError):
    """L'appli propose alors de niveler puis d'imprimer."""

    extra = {"leveling_needed": True}

    def __init__(self, plate: str):
        side = {"textured": tr("texturée"), "smooth": tr("lisse")}[plate]
        super().__init__(tr("La face {1} du plateau n'a pas encore été nivelée. (code {2})", side, NO_BED_MESH), 409)


def refusal(code: int) -> str:
    text = REFUSALS.get(code) or FAULTS.get(code) or tr("L'imprimante a refusé, sans raison connue. Regarde son écran.")
    return tr("{1} (code {2})", text, code)


def faults(status: Any) -> list[dict[str, Any]]:
    """Les pannes en cours, chacune une fois."""
    found = [code for code in status if isinstance(code, int) and code] if isinstance(status, list) else []
    return [
        {"code": code,
         "message": FAULTS.get(code) or REFUSALS.get(code) or tr("L'imprimante signale un problème. Regarde son écran.")}
        for code in dict.fromkeys(found)
    ]
