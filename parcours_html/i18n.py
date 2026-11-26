"""Langue de l'application : français ou anglais.

Les textes sont écrits en français dans le code et servent de clé : ``t("Texte")`` renvoie la traduction
anglaise si la langue choisie est l'anglais, sinon le texte inchangé. Les valeurs variables passent en
arguments nommés, par exemple ``t("{n} fichier(s)", n=3)``.

La langue se choisit au lancement (premier écran). Les textes des constantes de niveau module ne doivent pas
être traduits à l'import : ils sont traduits au moment où le document ou l'écran est produit.
"""

from __future__ import annotations

from parcours_html.i18n_en import EN

LANGUAGES: tuple[tuple[str, str], ...] = (("fr", "Français"), ("en", "English"))
_current = "fr"


def set_language(code: str) -> None:
    global _current
    _current = code if code in {key for key, _label in LANGUAGES} else "fr"


def language() -> str:
    return _current


def t(text: str, **values: object) -> str:
    """Texte dans la langue choisie ; ``text`` est le texte français, utilisé comme clé."""

    value = EN.get(text, text) if _current == "en" else text
    return value.format(**values) if values else value
