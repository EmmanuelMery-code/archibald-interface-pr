"""Graphiques SVG d'une pull request qui ne sont pas des graphes de nœuds : barres par dossier et chronologie.

Le style vient des classes CSS de la page. Les graphes de nœuds (vue d'ensemble, dépendances, logigrammes, flows)
sont dessinés par ``pr_bpmn`` pour pouvoir être déplacés à la souris.
"""

from __future__ import annotations

from parcours_html.i18n import t
from parcours_html.pr_analysis import Analysis
from parcours_html.pr_legend import _clip, _e, _svg, framed

CHAR = 6.7
MONO = 7.2


def _fit(value: str, width: float, char: float) -> str:
    return _clip(value, max(4, int(width / char)))


def _text(x: float, y: float, value: str, css: str) -> str:
    return f'<text x="{x:.0f}" y="{y:.0f}" class="{css}">{_e(value)}</text>'


def _stats(additions: int, deletions: int) -> str:
    return f"+{additions} −{deletions}"


def folders(analysis: Analysis, marker: str, limit: int = 24) -> str:
    rows = list(analysis.folders)
    if len(rows) > limit:
        rest = rows[limit - 1 :]
        rows = rows[: limit - 1] + [(f"({len(rest)} autres dossiers)", sum(r[1] for r in rest), sum(r[2] for r in rest))]
    biggest = max((a + d for _n, a, d in rows), default=1) or 1
    row_h = 26
    body: list[str] = []
    for index, (name, added, removed) in enumerate(rows):
        y = 16 + index * row_h
        label = name if len(name) <= 46 else "…" + name[-45:]
        body.append(_text(20, y + 14, label, "s-mono"))
        width_add = 520 * added / biggest
        width_del = 520 * removed / biggest
        if added:
            body.append(f'<rect x="380" y="{y}" width="{max(2, width_add):.0f}" height="16" class="s-add"/>')
        if removed:
            body.append(f'<rect x="{380 + width_add:.0f}" y="{y}" width="{max(2, width_del):.0f}" height="16" class="s-del"/>')
        body.append(_text(920, y + 13, _stats(added, removed), "s-m"))
    return framed(1040, 16 + len(rows) * row_h + 16, t("Lignes modifiées par dossier"), body, marker, "folders")


_KIND_CSS = {"open": "k-open", "commit": "k-commit", "review": "k-review", "comment": "k-comment", "merge": "k-merge", "close": "k-close"}


def timeline(analysis: Analysis, marker: str, limit: int = 60) -> str:
    events = list(analysis.events)
    hidden = 0
    if len(events) > limit:
        hidden = len(events) - limit
        events = events[:20] + events[-(limit - 20) :]
    row_h = 28
    body = [f'<path class="s-w" d="M178,10 L178,{len(events) * row_h + (row_h if hidden else 0) + 6}"/>']
    y = 14
    for index, event in enumerate(events):
        if hidden and index == 20:
            body.append(_text(196, y + 14, t("… {count} événement(s) intermédiaire(s) non représentés", count=hidden), "s-m"))
            y += row_h
        when = event.when.strftime("%d/%m/%Y %H:%M") if event.when else t("date inconnue")
        body.append(_text(20, y + 14, when, "s-mono"))
        body.append(f'<circle cx="178" cy="{y + 10}" r="5" class="{_KIND_CSS.get(event.kind, "k-comment")}"/>')
        who = f"{event.who} · " if event.who else ""
        body.append(_text(196, y + 14, _fit(who + event.text, 780, CHAR), "s-m" if event.kind == "comment" else "s-t2"))
        y += row_h
    return framed(1000, y + 10, t("Chronologie de la pull request"), body, marker, "timeline")
