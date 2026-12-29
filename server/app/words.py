"""Les textes affichés par l'appli, en français et en anglais.

Ils sont écrits en français dans le code, avec `tr("Bobine {1} vide", numéro)`. Le
résultat est une chaîne française ordinaire, qui retient son modèle : beaucoup de
textes naissent bien avant d'être lus, et par des téléphones de langues
différentes. La traduction se fait donc au dernier moment, dans la réponse à
chaque téléphone (`say`). Les textes anglais sont dans english.py.

Ce qui vient de l'utilisateur (noms de fichiers, de dossiers, de bobines) n'est
jamais traduit : ce sont des chaînes simples.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Any

from .english import ENGLISH

FRENCH, ENGLISH_CODE = "fr", "en"
# La langue du téléphone qui fait la demande en cours.
LANGUAGE: ContextVar[str] = ContextVar("language", default=FRENCH)
SLOT = re.compile(r"\{(\d)\}")


class Text(str):
    """Un texte traduisible. Sa valeur est le texte français."""

    template: str
    args: tuple[Any, ...]

    def __new__(cls, template: str, *args: Any) -> Text:
        made = super().__new__(cls, _fill(template, args))
        made.template, made.args = template, args
        return made

    def say(self, language: str) -> str:
        if language != ENGLISH_CODE:
            return str(self)
        return _fill(ENGLISH.get(self.template, self.template), tuple(say(a, language) for a in self.args))

    def __copy__(self) -> Text:
        return self

    def __deepcopy__(self, _memo: Any) -> Text:
        return self


class Both(Text):
    """Un texte dont on connaît déjà les deux versions, comme un nombre à virgule."""

    def __new__(cls, french: str, english: str) -> Both:
        made = str.__new__(cls, french)
        made.template, made.args = french, (english,)
        return made

    def say(self, language: str) -> str:
        return self.args[0] if language == ENGLISH_CODE else str(self)


def _fill(template: str, args: tuple[Any, ...]) -> str:
    return SLOT.sub(lambda slot: str(args[int(slot[1]) - 1]), template) if args else template


def tr(template: str, *args: Any) -> Text:
    return Text(template, *args)


def lowered(text: str) -> str:
    """Le même texte sans majuscule au début, pour le mettre dans une phrase."""
    french, english = text[:1].lower() + text[1:], say(text, ENGLISH_CODE)
    return Both(french, english[:1].lower() + english[1:])


def joined(texts: list[str]) -> Text:
    return Text(" ".join(f"{{{i}}}" for i in range(1, len(texts) + 1)), *texts)


def decimal(number: str) -> Both:
    """« 0,3 » en français, « 0.3 » en anglais."""
    return Both(number.replace(".", ","), number)


def said(err: BaseException) -> str:
    """Le message d'une erreur, encore traduisible si c'est une des nôtres."""
    return getattr(err, "message", None) or str(err)


def say(value: Any, language: str | None = None) -> Any:
    """La même réponse, dans la langue de celui qui la demande."""
    language = language or LANGUAGE.get()
    if isinstance(value, Text):
        return value.say(language)
    if isinstance(value, dict):
        return {key: say(item, language) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [say(item, language) for item in value]
    return value


def spoken_by(header: str) -> str:
    """La langue annoncée par l'appli. Sans annonce connue, le français."""
    return ENGLISH_CODE if header.strip().lower().startswith(ENGLISH_CODE) else FRENCH


# ── Sur le disque ───────────────────────────────────────────────────────────

_MARK = "§"


def freeze(value: Any) -> Any:
    """Pour garder dans un fichier JSON un texte encore traduisible."""
    if isinstance(value, Both):
        return {_MARK: 2, "fr": str(value), "en": value.args[0]}
    if isinstance(value, Text):
        return {_MARK: 1, "text": value.template, "args": [freeze(a) for a in value.args]}
    if isinstance(value, dict):
        return {key: freeze(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [freeze(item) for item in value]
    return value


def thaw(value: Any) -> Any:
    if isinstance(value, dict):
        if value.get(_MARK) == 1:
            return Text(value["text"], *(thaw(a) for a in value["args"]))
        if value.get(_MARK) == 2:
            return Both(value["fr"], value["en"])
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, list):
        return [thaw(item) for item in value]
    return value
