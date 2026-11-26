"""Enveloppe SVG commune aux graphiques d'un rapport de pull request : légende intégrée et groupe de contenu.

La légende fait partie du SVG : elle est donc présente dans les exports SVG, PNG et PDF.
"""

from __future__ import annotations

import html

from parcours_html.i18n import t

from parcours_html.i18n import t

MIN_WIDTH = 560
CELL = 26
ROW = 24

LEGENDS: dict[str, list[tuple[str, str]]] = {
    "calls": [
        ("entry", "Point d'entrée : trigger"),
        ("entry-flow", "Point d'entrée : flow"),
        ("class-added", "Classe ajoutée par la PR"),
        ("class-modified", "Classe modifiée par la PR"),
        ("ext", "Classe appelée, non modifiée"),
        ("db", "Base de données (SOQL, DML)"),
        ("line", "Appel, avec la méthode appelée (⏱ : asynchrone)"),
    ],
    "types": [
        ("entry", "Pull request"),
        ("class", "Type de métadonnée (fichiers, lignes ajoutées et supprimées)"),
        ("line", "Contient"),
    ],
    "deps": [
        ("class-added", "Classe ajoutée"),
        ("class-modified", "Classe modifiée"),
        ("class-removed", "Classe supprimée"),
        ("class-test", "Classe de test (tirets)"),
        ("line", "Cite l'autre classe dans les lignes ajoutées"),
    ],
    "sequence": [
        ("actor", "Déclencheur"),
        ("p-entry", "Classe du point d'entrée"),
        ("p-class", "Classe de la PR"),
        ("p-ext", "Classe non modifiée"),
        ("p-db", "Base de données"),
        ("line", "Appel"),
        ("self", "Appel dans la même classe"),
        ("db-line", "Requête ou écriture"),
        ("dash", "Appel asynchrone"),
        ("frame", "Cadre : alt (sinon), si, boucle"),
    ],
    "logic": [
        ("start", "Début de la méthode"),
        ("task", "Appels, requêtes, écritures"),
        ("gate", "Condition ou boucle"),
        ("end", "Fin"),
        ("end-bad", "Exception"),
        ("line", "Chemin (oui, non)"),
        ("dash", "Retour de boucle"),
    ],
    "flow": [
        ("start", "Déclenchement du flow"),
        ("flow-action", "Action ou sous-flow"),
        ("flow-data", "Données : création, mise à jour, recherche"),
        ("task", "Autre élément"),
        ("gate", "Décision ou boucle"),
        ("end", "Fin"),
        ("fault", "Chemin d'erreur"),
    ],
    "folders": [("bar-add", "Lignes ajoutées"), ("bar-del", "Lignes supprimées")],
    "timeline": [
        ("dot-open", "Ouverture ou commit"),
        ("dot-review", "Revue"),
        ("dot-comment", "Commentaire"),
        ("dot-merge", "Fusion"),
        ("dot-close", "Fermeture"),
    ],
}


def _e(value: str) -> str:
    return html.escape(value, quote=True)


def _clip(value: str, limit: int) -> str:
    text = " ".join(value.split())
    return text if len(text) <= limit else text[: max(1, limit - 1)].rstrip() + "…"


def _svg(width: int, height: int, label: str, body: list[str], marker: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'data-base-width="{width}" data-base-height="{height}" role="img" aria-label="{_e(label)}">'
        f'<defs><marker id="{marker}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path class="s-mk" d="M0,0 L10,5 L0,10 z"/></marker></defs>' + "".join(body) + "</svg>"
    )


def _symbol(kind: str, x: float, cy: float, marker: str) -> str:
    top = cy - 7

    def rect(css: str, radius: int = 3) -> str:
        return f'<rect class="{css}" x="{x:.0f}" y="{top:.0f}" width="{CELL}" height="14" rx="{radius}"/>'

    def line(css: str) -> str:
        return f'<path class="{css}" d="M{x:.0f},{cy:.0f} L{x + CELL:.0f},{cy:.0f}" marker-end="url(#{marker})"/>'

    rects = {
        "task": ("b-task", 3),
        "start": ("b-start", 7),
        "end": ("b-end", 7),
        "end-bad": ("b-end bad", 7),
        "entry": ("b-entry", 5),
        "entry-flow": ("b-entry e-flow", 5),
        "class": ("b-class", 3),
        "class-added": ("b-class n-added", 3),
        "class-modified": ("b-class n-modified", 3),
        "class-removed": ("b-class n-removed", 3),
        "class-test": ("b-class n-modified n-test", 3),
        "ext": ("b-class ext", 3),
        "db": ("b-db", 5),
        "flow-data": ("b-task f-update", 3),
        "flow-action": ("b-task f-action", 3),
        "bar-add": ("s-add", 2),
        "bar-del": ("s-del", 2),
        "actor": ("b-part p-actor", 4),
        "p-entry": ("b-part p-entry", 4),
        "p-class": ("b-part", 4),
        "p-ext": ("b-part p-ext", 4),
        "p-db": ("b-part p-db", 4),
    }
    if kind in rects:
        css, radius = rects[kind]
        return rect(css, radius)
    lines = {"line": "s-w", "dash": "s-w s-wd", "fault": "s-w s-wd b-fault", "db-line": "s-w b-db-line"}
    if kind in lines:
        return line(lines[kind])
    if kind == "gate":
        return (
            f'<polygon class="b-gate" points="{x + CELL / 2:.0f},{top - 1:.0f} {x + CELL:.0f},{cy:.0f} '
            f'{x + CELL / 2:.0f},{top + 15:.0f} {x:.0f},{cy:.0f}"/>'
        )
    if kind.startswith("dot-"):
        return f'<circle class="k-{kind[4:]}" cx="{x + CELL / 2:.0f}" cy="{cy:.0f}" r="5"/>'
    if kind == "self":
        return f'<path class="s-w" d="M{x:.0f},{top:.0f} h16 v14 h-16" marker-end="url(#{marker})"/>'
    if kind == "frame":
        return (
            f'<rect class="b-frame" x="{x:.0f}" y="{top - 1:.0f}" width="{CELL}" height="16" rx="2"/>'
            f'<rect class="b-tag" x="{x:.0f}" y="{top - 1:.0f}" width="12" height="7" rx="1"/>'
        )
    return ""


def legend_block(items: list[tuple[str, str]], width: float, marker: str) -> tuple[str, float]:
    """Retourne le SVG de la légende et sa hauteur."""

    x0, y = 20.0, 46.0
    x = x0
    pieces: list[str] = []
    rows = 1
    for kind, key in items:
        text = t(key)
        item_w = CELL + 8 + len(text) * 6.4 + 26
        if x > x0 and x + item_w > width - 20:
            x = x0
            y += ROW
            rows += 1
        pieces.append(_symbol(kind, x, y, marker))
        pieces.append(f'<text x="{x + CELL + 8:.0f}" y="{y + 4:.0f}" class="b-l">{_e(text)}</text>')
        x += item_w
    height = 36 + rows * ROW + 6
    panel = (
        f'<g class="legend"><rect class="b-legend" x="6" y="4" width="{width - 12:.0f}" height="{height - 8:.0f}" rx="6"/>'
        f'<text x="20" y="25" class="b-ltitle">{t("Légende")}</text>' + "".join(pieces) + "</g>"
    )
    return panel, height


def framed(width: int, height: int, label: str, body: list[str], marker: str, legend: str, extra: str = "") -> str:
    """SVG complet : légende en haut, puis le contenu dans un groupe décalé (``extra`` : attributs du groupe)."""

    width = max(width, MIN_WIDTH)
    block, legend_height = legend_block(LEGENDS.get(legend, []), width, marker) if legend in LEGENDS else ("", 0)
    content = f'<g class="content" data-lh="{legend_height:.0f}" transform="translate(0,{legend_height:.0f})"{extra}>' + "".join(body) + "</g>"
    return _svg(width, int(height + legend_height), label, [block, content], marker)
