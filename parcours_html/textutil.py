"""Texte, échappement HTML et comparaison sans accent."""

from __future__ import annotations

import html
import re
import unicodedata

CODE_RE = re.compile(r"`([^`]+)`")
PILL_CSS = {"adfs": "a-adfs", "ciam": "a-ciam"}


def fold(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    stripped = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return stripped.casefold()


def xml_escape(value: str) -> str:
    return html.escape(value, quote=True)


def render_prose(value: str, pills: bool = True, labels: tuple[str, ...] | None = None) -> str:
    escaped = html.escape(value, quote=False)
    if not pills:
        return escaped
    words = ("ADFS", "CIAM") if labels is None else tuple(word for word in labels if word.strip())
    if not words:
        return escaped
    pattern = re.compile(r"\b(" + "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True)) + r")\b")

    def pill(match: re.Match[str]) -> str:
        word = match.group(1)
        css = PILL_CSS.get(word.casefold(), "a-oth")
        return f'<span class="pill {css}">{word}</span>'

    return pattern.sub(pill, escaped)


def render_inlines(value: str, pills: bool = True, labels: tuple[str, ...] | None = None) -> str:
    pieces: list[str] = []
    cursor = 0
    for match in CODE_RE.finditer(value):
        pieces.append(render_prose(value[cursor : match.start()], pills=pills, labels=labels))
        pieces.append(f"<code>{html.escape(match.group(1), quote=False)}</code>")
        cursor = match.end()
    pieces.append(render_prose(value[cursor:], pills=pills, labels=labels))
    return "".join(pieces)


RICH_RE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[\[(.+?)\]\]|\[([^\]]+)\]\((https?://[^)\s]+)\)")
MARK_CSS = {"na": "p-na", "a completer": "p-miss", "a definir": "p-miss"}


def render_rich(value: str, pills: bool = True) -> str:
    """Texte avec un balisage léger : `code`, **gras**, [libellé](adresse) et [[pastille]].

    Une pastille « NA » prend la couleur du refus, « à compléter » ou « à définir » celle de l'attente.
    Les mots ADFS et CIAM deviennent des pastilles comme dans le reste de la page.
    """

    pieces: list[str] = []
    cursor = 0
    for match in RICH_RE.finditer(value):
        pieces.append(render_prose(value[cursor : match.start()], pills=pills))
        code, bold, mark, label, href = match.groups()
        if code is not None:
            pieces.append(f"<code>{html.escape(code, quote=False)}</code>")
        elif bold is not None:
            pieces.append(f"<b>{render_prose(bold, pills=pills)}</b>")
        elif mark is not None:
            css = MARK_CSS.get(fold(mark), "p-warn")
            pieces.append(f'<span class="pill {css}">{html.escape(mark, quote=False)}</span>')
        else:
            pieces.append(
                f'<a class="doc" href="{html.escape(href, quote=True)}" target="_blank" rel="noopener">'
                f"{html.escape(label, quote=False)}</a>"
            )
        cursor = match.end()
    pieces.append(render_prose(value[cursor:], pills=pills))
    return "".join(pieces)


def render_guide(value: str) -> str:
    """Description d'une rubrique du guide : des lignes de texte et des listes (lignes commençant par « - »)."""

    chunks: list[str] = []
    items: list[str] = []
    texts: list[str] = []

    def flush_items() -> None:
        if items:
            chunks.append("<ul>" + "".join(f"<li>{render_rich(item)}</li>" for item in items) + "</ul>")
            items.clear()

    def flush_text() -> None:
        if texts:
            chunks.append(render_rich(" ".join(texts)))
            texts.clear()

    for raw in value.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith(("- ", "• ")):
            flush_text()
            items.append(line[2:].strip())
        else:
            flush_items()
            texts.append(line)
    flush_text()
    flush_items()
    return "".join(chunks)


def clip(value: str, limit: int) -> str:
    compact = re.sub(r"\s+", " ", value).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip(" ,;·") + "…"
