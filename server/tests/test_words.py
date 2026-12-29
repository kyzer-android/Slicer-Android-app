"""Le français et l'anglais : tout est traduit, et chaque téléphone reçoit sa langue."""

from __future__ import annotations

import ast
import json
import re
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app import codes, conversion, words
from app.bambu import Bed
from app.english import ENGLISH
from app.errors import AppError
from app.main import create_app
from app.printer import _step
from app.push import Push
from app.store import Store
from app.words import Both, Text, freeze, joined, say, thaw, tr
from tests.conftest import TOKEN
from tests.fake_printer import FakePrinter

APP = Path(__file__).parent.parent / "app"
ACCENTS = re.compile(r"[éèêàçùîôûœÉÈÀ«»]")
EN = {"Accept-Language": "en"}
# Lus au démarrage du serveur, dans son journal : jamais par l'appli.
JOURNAL = {"config.py"}


def _strings(tree: ast.AST) -> tuple[list[str], list[str]]:
    """Les modèles donnés à tr(…), et les autres textes hors commentaires et journal."""
    marked, ignored = {}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func
            if isinstance(name, ast.Name) and name.id == "tr" and isinstance(node.args[0], ast.Constant):
                marked[id(node.args[0])] = node.args[0].value
            if isinstance(name, ast.Name) and name.id == "SystemExit" or (
                    isinstance(name, ast.Attribute) and (name.attr == "_note" or getattr(name.value, "id", "") == "LOG")):
                ignored |= {id(child) for child in ast.walk(node)}
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            ignored.add(id(node.value))
    others = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
              and id(n) not in marked and id(n) not in ignored]
    return list(marked.values()), others


def test_every_text_has_its_english() -> None:
    used = set()
    for path in APP.glob("*.py"):
        if path.name in ("english.py", "words.py") or path.name in JOURNAL:
            continue
        marked, others = _strings(ast.parse(path.read_text(encoding="utf-8")))
        used |= set(marked)
        assert [t for t in others if ACCENTS.search(t)] == [], path.name
    assert used - set(ENGLISH) == set()
    assert set(ENGLISH) - used == set()  # plus utilisés
    for french, english in ENGLISH.items():
        assert sorted(set(words.SLOT.findall(french))) == sorted(set(words.SLOT.findall(english))), french
        assert english.strip() and not ACCENTS.search(english), english


def test_a_text_is_french_until_it_is_said() -> None:
    text = tr("La bobine {1} n'existe pas", 3)
    assert text == "La bobine 3 n'existe pas" and say(text, "en") == "Spool 3 doesn't exist"
    assert say(codes.refusal(1009), "en") == "The printer is busy. Wait until it finishes, then try again. (code 1009)"
    # Un texte dans un autre, et une phrase au milieu d'une autre.
    assert say(codes.faults([101])[0]["message"], "en").endswith("Restart the printer. If it happens again, contact Elegoo.")
    assert say(_step(2, 1156, 12), "en") == "Color change: purging"
    assert say(joined([tr("Prête"), tr("Bobine vide")]), "en") == "Ready Empty spool"
    # Un nom choisi par l'utilisateur n'est jamais traduit, même s'il ressemble à un de nos textes.
    assert say({"name": "Prête", "text": tr("« {1} » est prête.", "Impression {1}")}, "en") == {
        "name": "Prête", "text": "“Impression {1}” is ready."}


def test_a_text_kept_on_disk_can_still_be_translated() -> None:
    kept = {"error": tr("Le slicer a échoué : {1}", tr("raison inconnue")), "warnings": [Both("0,3 mm", "0.3 mm")], "n": 1}
    back = thaw(json.loads(json.dumps(freeze(kept))))
    assert back == kept and isinstance(back["error"], Text)
    assert say(back, "en") == {"error": "The slicer failed: unknown reason", "warnings": ["0.3 mm"], "n": 1}


def test_conversion_in_english() -> None:
    project = {"wall_loops": "2", "sparse_infill_density": "15%", "sparse_infill_pattern": "grid", "enable_support": "1",
               "support_top_z_distance": "0.2", "support_bottom_z_distance": "0"}
    found = conversion.plan("PETG", "normal", project, None, Bed(256, 256, (128, 128)))
    assert {"label": "Support gap", "before": "0.2 mm", "after": "0.3 mm"} in say(found.changes, "en")
    assert {"label": "Infill pattern", "before": "grid", "after": "gyroid"} in say(found.changes, "en")


def test_each_phone_is_answered_in_its_language(linked: TestClient, fake: FakePrinter) -> None:
    fake.push(1, {"machine_status": {"status": 1, "exception_status": [1211]}})
    deadline = time.monotonic() + 5
    while not linked.get("/api/printer/status").json()["faults"]:
        assert time.monotonic() < deadline
    french, english = (linked.get("/api/printer/status", headers=h).json() for h in ({}, EN))
    assert (french["state"], english["state"]) == ("Prête", "Ready")
    assert english["faults"][0]["message"] == "Empty spool. Reload it in the same slot, then tap Resume."
    assert linked.get("/api/trays", headers=EN).json()["trays"][-1]["label"] == "Direct"
    [task] = linked.get("/api/printer/history", headers=EN).json()
    assert (task["result"], task["outcome"]) == ("Completed", "done")
    # Les erreurs aussi, même celles d'avant la lecture du jeton, et une langue inconnue reste en français.
    assert linked.get("/api/jobs/000000000000", headers=EN).json() == {"error": "Slicing not found"}
    assert linked.get("/api/jobs/000000000000", headers={"Accept-Language": "de"}).json() == {"error": "Tranchage introuvable"}
    assert linked.post("/api/devices", json={}, headers={**EN, "Authorization": "Bearer non"}).json() == {
        "error": "Missing or wrong token"}


def test_a_failed_slicing_is_told_in_both_languages(settings) -> None:
    folder = settings.data_dir / "jobs" / "0123456789ab"
    folder.mkdir(parents=True)
    (folder / "job.json").write_text(json.dumps({"id": "0123456789ab", "state": "running", "created": 1}))
    # Interrompu par un redémarrage : l'erreur est écrite sur le disque, puis relue.
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {TOKEN}"}) as again:
        texts = [again.get("/api/jobs/0123456789ab", headers=h).json()["error"] for h in ({}, EN)]
    assert texts == ["Serveur redémarré pendant le tranchage", "Server restarted during slicing"]


def test_notifications_follow_each_phone(settings, monkeypatch) -> None:
    store = Store(settings)
    store.remember_device("ancien")
    store.remember_device("telephone")
    store.remember_device("telephone", "en")
    assert store.devices == ["ancien", "telephone"]  # le changement de langue ne crée pas de doublon
    push = Push(Store(settings), "")
    sent = []
    monkeypatch.setattr(Push, "enabled", True)
    monkeypatch.setattr(push, "_send_one", lambda token, data: sent.append((token, data["title"], data["text"])))
    push.send(tr("Impression terminée"), tr("« {1} » est prête.", "Vase"))
    assert sent == [("ancien", "Impression terminée", "« Vase » est prête."), ("telephone", "Print finished", "“Vase” is ready.")]
    store.forget_device("telephone")
    assert store.device_language("telephone") == "fr"


def test_an_error_keeps_its_message() -> None:
    assert words.said(AppError(tr("Prête"))).say("en") == "Ready"
    assert words.said(OSError("coupé")) == "coupé"
