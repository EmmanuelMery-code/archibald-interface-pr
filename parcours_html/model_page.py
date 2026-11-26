"""Page HTML du modèle de données : un onglet par diagramme."""

from __future__ import annotations

import html
import json
import re
import unicodedata

from parcours_html.model_graph import ALL_OBJECTS, ModelTab, OrgObject
from parcours_html.model_layout import Arrow, Box, Diagram, layout_tab

PAGE_CSS = """
:root {
  --bg: #f6f8fa; --surface: #ffffff; --fg: #17222e; --muted: #3c4a58; --line: #c9d3dd;
  --sf: #0b5cab; --sf-soft: #e6f0fb; --custom: #0f7a6e; --custom-soft: #e3f4f1;
  --setting: #8a5300; --setting-soft: #fff4d6; --metadata: #9a2f6a; --metadata-soft: #fbe7f2;
  --context: #5b6b7b; --context-soft: #f4f6f8; --ok: #1f7a3a;
  --sans: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
  --mono: "IBM Plex Mono", Consolas, monospace;
}
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 15px; line-height: 1.5; }
.wrap { max-width: 1480px; margin: 0 auto; padding: 28px 16px 56px; display: grid; gap: 18px; }
header h1 { font-size: 26px; margin: 0; letter-spacing: -0.01em; }
header p { margin: 4px 0 0; color: var(--muted); max-width: 78ch; }
.eyebrow { font: 500 12px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--sf); }
.tabs { display: flex; flex-wrap: wrap; gap: 8px; }
.tabs button {
  font: 600 14px var(--sans); color: var(--fg); background: var(--surface);
  border: 1px solid var(--line); border-radius: 999px; padding: 6px 12px; cursor: pointer;
}
.tabs button[aria-selected="true"] { background: var(--sf); color: #ffffff; border-color: var(--sf); }
.tabs button:focus-visible { outline: 2px solid var(--sf); outline-offset: 2px; }
.panel h2 { font-size: 18px; margin: 0; }
.meta { margin: 4px 0 0; color: var(--muted); font-size: 14px; }
.board { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; overflow: auto; }
.board svg { display: block; user-select: none; }
.definition { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px 16px; }
.definition h2 { font-size: 18px; margin: 0 0 6px; }
.definition p { margin: 0; max-width: 78ch; }
.hint { margin: 0; color: var(--muted); max-width: 78ch; }
.table { cursor: grab; touch-action: none; }
.table.dragging { cursor: grabbing; }
.table:focus { outline: 2px solid var(--sf); outline-offset: 3px; }
.table:focus .frame { stroke-width: 3; }
.schema-tools { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.schema-tools button {
  font: 600 14px var(--sans); color: var(--fg); background: var(--surface);
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 12px; cursor: pointer;
}
.schema-tools button:focus-visible { outline: 2px solid var(--sf); outline-offset: 2px; }
.schema-tools button:disabled { color: var(--muted); cursor: default; }
.zoom-level { min-width: 4.5em; color: var(--muted); font: 600 14px var(--mono); }
.objet-choix { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-weight: 600; }
.objet-choix select {
  font: 14px var(--sans); color: var(--fg); background: var(--surface);
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px; max-width: min(100%, 36rem);
}
.objet-choix select:focus-visible, .objet-choix button:focus-visible { outline: 2px solid var(--sf); outline-offset: 2px; }
.objet-choix button {
  font: 600 14px var(--sans); color: var(--fg); background: var(--surface);
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 12px; cursor: pointer;
}
.toggle-champs { cursor: pointer; fill: #0b5cab; text-decoration: underline; }
.toggle-champs:focus { outline: 2px solid var(--sf); }
.sr {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden;
  clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
}
.legend { display: flex; flex-wrap: wrap; gap: 10px 22px; margin: 0; padding: 0; list-style: none; color: var(--muted); font-size: 14px; }
.legend li { display: inline-flex; align-items: center; gap: 8px; }
.legend .mark { flex: none; }
.swatch { width: 18px; height: 14px; border: 1.5px solid var(--sf); background: var(--sf-soft); }
.swatch.custom { border-color: var(--custom); background: var(--custom-soft); }
.swatch.setting { border-color: var(--setting); background: var(--setting-soft); }
.swatch.metadata { border-color: var(--metadata); background: var(--metadata-soft); }
.swatch.context { border-color: var(--context); background: var(--surface); border-style: dashed; }
.wire { width: 28px; height: 0; border-top: 2px solid var(--muted); }
.wire.dashed { border-top-style: dashed; }
details { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 8px 14px; }
summary { cursor: pointer; font-weight: 600; }
table { border-collapse: collapse; width: 100%; font-size: 13.5px; margin-top: 8px; }
th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font: 500 12px var(--mono); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
caption { caption-side: bottom; text-align: left; color: var(--muted); font-size: 13px; padding-top: 8px; }
"""

_FILLS = {
    "standard": ("#e6f0fb", "#0b5cab", "#ffffff"),
    "custom": ("#e3f4f1", "#0f7a6e", "#ffffff"),
    "setting": ("#fff4d6", "#8a5300", "#ffffff"),
    "metadata": ("#fbe7f2", "#9a2f6a", "#ffffff"),
}

_KIND_LABEL = {
    "standard": "objet standard",
    "custom": "objet custom",
    "setting": "custom setting",
    "metadata": "custom metadata",
}


DOMAIN_DEFINITION = (
    "Un domaine est un groupe d'au moins deux objets que l'on peut joindre par une chaîne de relations, "
    "une fois mis à part les objets très référencés. Un objet est très référencé lorsqu'il participe "
    "à au moins six relations du schéma. Il ne sert pas à former le domaine : il est seulement redessiné, "
    "avec un contour pointillé, sur chaque domaine qui le cite. Le nom du domaine est celui de l'objet le plus lié du groupe."
)


def render_model_page(title: str, objects: dict[str, OrgObject], tabs: list[ModelTab]) -> str:
    panels = []
    buttons = []
    for index, tab in enumerate(tabs):
        selected = index == 0
        slug = f"diagramme-{index}"
        buttons.append(
            "<button"
            f' id="onglet-{index}" role="tab" type="button"'
            f' aria-selected="{"true" if selected else "false"}"'
            f' aria-controls="{slug}" tabindex="{"0" if selected else "-1"}">'
            f"{html.escape(tab.label)}"
            f" ({len(tab.object_names)})</button>"
        )
        panels.append(_panel(index, slug, tab, objects, hidden=not selected))
    if buttons:
        navigation = (
            '<div class="tabs" role="tablist" aria-label="Diagrammes du modèle de données">'
            + "".join(buttons)
            + "</div>"
        )
        hint = (
            '<p id="deplacement" class="hint">Faites glisser une table pour la déplacer : '
            "les relations qui y sont attachées suivent le mouvement. Au clavier, sélectionnez "
            "la table puis utilisez les flèches. Échap annule un glisser en cours. "
            "Double-clic sur le schéma pour agrandir, Ctrl + double-clic pour réduire. "
            "La mention « + N champs » déplie ou replie le reste des champs.</p>"
        )
        body = "".join(panels)
    else:
        navigation = ""
        hint = ""
        body = "<p class=\"meta\">Aucun objet n'a été retenu : le schéma ne contient aucune table.</p>"
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{PAGE_CSS}</style>
</head>
<body>
<main class="wrap">
<header>
<p class="eyebrow">Modèle de données</p>
<h1>{html.escape(title)}</h1>
<p>Objets nommés par le brief et les mappings, et objets qu'ils référencent dans l'org.</p>
</header>
<section class="definition" aria-labelledby="titre-domaine">
<h2 id="titre-domaine">Domaine</h2>
<p>{html.escape(DOMAIN_DEFINITION)} Les onglets dont le titre commence par « Domaine » appliquent cette définition. La vue d'ensemble réunit tous les objets liés, les satellites sont les objets restés seuls après ce découpage, et les objets sans relation n'ont aucun lien dans le périmètre retenu.{_catalogue_note(tabs)}</p>
</section>
{hint}
{navigation}
{body}
</main>
<script>{_SCRIPT}</script>
</body>
</html>
"""


def _catalogue_note(tabs: list[ModelTab]) -> str:
    if not any(tab.kind == ALL_OBJECTS for tab in tabs):
        return ""
    return (
        " L'onglet Tous les objets reprend les objets du fichier JSON. "
        "La liste déroulante affiche ou masque chaque objet, le bouton affiche ou masque tous les objets en un clic, "
        "et le bouton Optimiser le placement rapproche les tables du coin supérieur gauche. "
        "Le nom de la squad est écrit sous le nom de l'objet."
    )


def _panel(index: int, slug: str, tab: ModelTab, objects: dict[str, OrgObject], hidden: bool) -> str:
    diagram = layout_tab(tab, objects)
    hidden_attr = " hidden" if hidden else ""
    relations = _relation_rows(tab)
    return f"""<section class="panel" role="tabpanel" id="{slug}" aria-labelledby="onglet-{index}"{hidden_attr}>
<h2>{html.escape(tab.label)}</h2>
<p class="meta">{_meta(tab)}</p>
{_chooser(tab)}
{_tools(tab.label)}
<div class="board">{_svg(diagram, tab.label, index)}</div>
<ul class="legend">
<li><span class="swatch" aria-hidden="true"></span> Objet standard</li>
<li><span class="swatch custom" aria-hidden="true"></span> Objet custom</li>
<li><span class="swatch setting" aria-hidden="true"></span> Custom setting</li>
<li><span class="swatch metadata" aria-hidden="true"></span> Custom metadata</li>
<li><span class="swatch context" aria-hidden="true"></span> Objet partagé, repris sur cet onglet</li>
<li><span class="wire" aria-hidden="true"></span> Lookup ou master-detail</li>
<li><span class="wire dashed" aria-hidden="true"></span> Autre relation</li>
<li><svg class="mark" width="12" height="10" viewBox="0 0 11 10" aria-hidden="true"><path d="M5.5,0.6 L10,9.4 L1,9.4 Z" fill="#d32f2f"/><text x="5.5" y="8.2" text-anchor="middle" font-size="7" font-weight="700" fill="#ffffff">!</text></svg> Champ obligatoire</li>
</ul>
<details>
<summary>Liste des relations</summary>
<table>
<caption>Relations dessinées sur l'onglet {html.escape(tab.label)}.</caption>
<thead><tr><th>Source</th><th>Champ</th><th>Cible</th><th>Type</th><th>Cardinalité</th></tr></thead>
<tbody>
{relations}
</tbody>
</table>
</details>
</section>
"""


def _meta(tab: ModelTab) -> str:
    text = f"{len(tab.object_names)} objets, {len(tab.links)} relations."
    absent = len(tab.missing)
    if absent == 1:
        text += " 1 objet du fichier est absent de l'org."
    elif absent > 1:
        text += f" {absent} objets du fichier sont absents de l'org."
    return text


def _chooser(tab: ModelTab) -> str:
    if tab.kind != ALL_OBJECTS:
        return ""
    options = ['<option value="">Choisir un objet</option>']
    for name in tab.object_names:
        label = _object_label(name, tab.squads.get(name, ""))
        options.append(
            f'<option value="{html.escape(name, quote=True)}" data-state="on" '
            f'data-label="{html.escape(label, quote=True)}">{html.escape(label)} — affiché</option>'
        )
    for name in tab.missing:
        label = _object_label(name, tab.squads.get(name, ""))
        options.append(
            f'<option value="{html.escape(name, quote=True)}" disabled>'
            f"{html.escape(label)} — absent de l'org</option>"
        )
    return (
        '<div class="objet-choix"><label>Afficher ou masquer un objet '
        f'<select class="choix-objet">{"".join(options)}</select></label>'
        '<button type="button" class="basculer-objets" data-mode="hide">Masquer tous les objets</button>'
        '<button type="button" class="optimiser-placement">Optimiser le placement</button></div>'
        '<p class="sr" aria-live="polite"></p>'
    )


def _object_label(name: str, squad: str) -> str:
    if squad:
        return f"{name} — {squad}"
    return name


def _relation_rows(tab: ModelTab) -> str:
    if not tab.links:
        return '<tr><td colspan="5">Aucune relation dans cet onglet.</td></tr>'
    rows = []
    for link in tab.links:
        card = "1" if link.is_master_detail or link.required else "0..1"
        rows.append(
            "<tr>"
            f"<td>{html.escape(link.source)}</td>"
            f"<td>{html.escape(link.field_name)}</td>"
            f"<td>{html.escape(link.target)}</td>"
            f"<td>{html.escape(link.relationship_type)}</td>"
            f"<td>0..* — {card}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _tools(label: str) -> str:
    stem = html.escape(_file_stem(label), quote=True)
    caption = html.escape(label)
    return (
        f'<div class="schema-tools" role="toolbar" aria-label="Affichage du schéma {caption}" data-file="{stem}">'
        '<button type="button" data-zoom="in">Zoom avant</button>'
        '<button type="button" data-zoom="out">Zoom arrière</button>'
        '<span class="zoom-level" aria-live="polite">100 %</span>'
        '<button type="button" data-export="svg">Télécharger SVG</button>'
        '<button type="button" data-export="png">Télécharger PNG</button>'
        '<button type="button" data-export="pdf">Télécharger PDF</button>'
        "</div>"
    )


def _file_stem(label: str) -> str:
    folded = unicodedata.normalize("NFKD", label)
    plain = "".join(char for char in folded if not unicodedata.combining(char))
    stem = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")
    return stem or "schema"


def _svg(diagram: Diagram, label: str, index: int) -> str:
    width = max(320, int(diagram.width))
    height = max(180, int(diagram.height))
    marker = f"fleche-{index}"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" data-zoom="1" data-base-width="{width}" data-base-height="{height}" aria-label="{html.escape(label)}">',
        f"<title>{html.escape(label)}</title>",
        f'<defs><marker id="{marker}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        '<path d="M0,0 L8,4 L0,8 Z" fill="#3c4a58"/></marker></defs>',
    ]
    for arrow in diagram.arrows:
        parts.append(_arrow(arrow, marker))
    for box in diagram.boxes:
        parts.append(_box(box))
    parts.append("</svg>")
    return "".join(parts)


def _box(box: Box) -> str:
    fill, stroke, header = _FILLS[box.kind]
    dash = ' stroke-dasharray="4 3"' if box.shared else ""
    name = html.escape(box.name)
    squad = html.escape(box.squad)
    nature = _KIND_LABEL[box.kind]
    caption = f"{name}, {nature}"
    title = f"{name}. {nature[:1].upper()}{nature[1:]}."
    if box.squad:
        caption += f", squad {squad}"
        title += f" Squad {squad}."
    if box.shared:
        caption += ", objet partagé"
        title += " Objet partagé, repris sur cet onglet."
    title += " Table déplaçable."
    line_y = int(box.header) + 18
    extra = ""
    if box.extra:
        payload = html.escape(
            json.dumps(
                [{"text": line.text, "required": line.required} for line in box.extra],
                ensure_ascii=False,
            ),
            quote=True,
        )
        extra = f' data-extra="{payload}" data-collapsed-h="{box.h:.1f}" data-line-y="{line_y}" data-shown="{len(box.lines)}" data-open="false"'
    lines = [
        f'<g class="table" tabindex="0" data-name="{name}" data-x="{box.x:.1f}" data-y="{box.y:.1f}" data-w="{box.w:.1f}" data-h="{box.h:.1f}"{extra} transform="translate({box.x:.1f},{box.y:.1f})" aria-label="Table {caption}" aria-describedby="deplacement">',
        f"<title>{title}</title>",
        f'<rect class="frame" x="0" y="0" width="{box.w:.1f}" height="{box.h:.1f}" rx="2" fill="{fill}" stroke="{stroke}"{dash}/>',
        f'<rect x="0" y="0" width="{box.w:.1f}" height="{box.header:.0f}" fill="{stroke}"/>',
        f'<text x="{box.w / 2:.1f}" y="{16 if box.subtitle else 18}" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="12" font-weight="700" fill="{header}">{name}</text>',
    ]
    if box.subtitle:
        lines.append(
            f'<text x="{box.w / 2:.1f}" y="34" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="10" font-weight="500" fill="{header}">{html.escape(box.subtitle)}</text>'
        )
    for index, line in enumerate(box.lines):
        y = line_y + index * 16
        if box.extra and index == len(box.lines) - 1:
            lines.append(
                f'<text class="toggle-champs initial" x="8" y="{y}" tabindex="0" role="button" focusable="true" aria-expanded="false" font-family="Consolas, monospace" font-size="11">{html.escape(line.text)}</text>'
            )
        else:
            lines.append(_field_text(line, y))
    lines.append("</g>")
    return "".join(lines)


def _field_text(line, y: int) -> str:
    text = (
        f'<text class="champ" x="8" y="{y}" font-family="Consolas, monospace" font-size="11" fill="#17222e">'
        f"{html.escape(line.text)}</text>"
    )
    if not line.required:
        return text
    return text + _required_mark(8 + len(line.text) * 6.0 + 4, y)


def _required_mark(x: float, baseline: float) -> str:
    return (
        f'<g class="obligatoire" transform="translate({x:.1f},{baseline - 9:.1f})">'
        f"<title>Champ obligatoire</title>"
        f'<path d="M5.5,0.6 L10,9.4 L1,9.4 Z" fill="#d32f2f"/>'
        f'<text x="5.5" y="8.2" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="7" font-weight="700" fill="#ffffff">!</text>'
        f"</g>"
    )


def _arrow(arrow: Arrow, marker: str) -> str:
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in arrow.points)
    dash = ' stroke-dasharray="5 4"' if arrow.dashed else ""
    label = html.escape(arrow.label)
    detail = html.escape(arrow.detail)
    source = html.escape(arrow.source)
    target = html.escape(arrow.target)
    start = arrow.points[0]
    end = arrow.points[-1]
    return (
        f'<g class="lien" data-source="{source}" data-target="{target}">'
        f"<title>{source} → {target} : {detail}</title>"
        f'<polyline points="{points}" fill="none" stroke="#3c4a58" stroke-width="1.4"{dash} marker-end="url(#{marker})"/>'
        f'<g class="etiquette" transform="translate({arrow.label_x:.1f},{arrow.label_y:.1f})">'
        f'<rect x="{-arrow.label_w / 2:.1f}" y="-11" width="{arrow.label_w:.1f}" height="14" fill="#ffffff"/>'
        f'<text y="0" text-anchor="middle" font-family="Consolas, monospace" font-size="11" fill="#17222e">{label}</text>'
        "</g>"
        f'<g class="card-source" transform="translate({start[0] + 6:.1f},{start[1] + 2:.1f})">'
        f'<rect width="28" height="12" fill="#ffffff"/>'
        f'<text x="2" y="10" font-family="Consolas, monospace" font-size="10" fill="#3c4a58">{arrow.source_card}</text>'
        "</g>"
        f'<g class="card-target" transform="translate({end[0] + 6:.1f},{end[1] - 14:.1f})">'
        f'<rect width="28" height="12" fill="#ffffff"/>'
        f'<text x="2" y="10" font-family="Consolas, monospace" font-size="10" fill="#3c4a58">{arrow.target_card}</text>'
        "</g></g>"
    )


_SCRIPT = """
(function () {
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  function select(tab) {
    tabs.forEach(function (item) {
      var on = item === tab;
      item.setAttribute("aria-selected", on ? "true" : "false");
      item.tabIndex = on ? 0 : -1;
      var panel = document.getElementById(item.getAttribute("aria-controls"));
      if (panel) panel.hidden = !on;
    });
    syncTables();
    tab.focus();
  }
  function syncTables() {
    document.querySelectorAll(".panel").forEach(function (panel) {
      var enabled = !panel.hidden;
      panel.querySelectorAll(".table").forEach(function (table) {
        var visible = enabled && table.getAttribute("display") !== "none";
        table.tabIndex = visible ? 0 : -1;
      });
    });
  }
  tabs.forEach(function (tab, index) {
    tab.addEventListener("click", function () { select(tab); });
    tab.addEventListener("keydown", function (event) {
      var next = null;
      if (event.key === "ArrowRight") next = tabs[(index + 1) % tabs.length];
      if (event.key === "ArrowLeft") next = tabs[(index - 1 + tabs.length) % tabs.length];
      if (event.key === "Home") next = tabs[0];
      if (event.key === "End") next = tabs[tabs.length - 1];
      if (!next) return;
      event.preventDefault();
      select(next);
    });
  });
  syncTables();

  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }
  function boxOf(table) {
    return {
      name: table.getAttribute("data-name"),
      x: parseFloat(table.getAttribute("data-x")),
      y: parseFloat(table.getAttribute("data-y")),
      w: parseFloat(table.getAttribute("data-w")),
      h: parseFloat(table.getAttribute("data-h"))
    };
  }
  function moveBox(table, x, y) {
    var px = x.toFixed(1);
    var py = y.toFixed(1);
    table.setAttribute("data-x", px);
    table.setAttribute("data-y", py);
    table.setAttribute("transform", "translate(" + px + "," + py + ")");
  }
  function cursor(svg, event) {
    var matrix = svg.getScreenCTM();
    if (!matrix || !svg.createSVGPoint) return {x: event.clientX, y: event.clientY};
    var point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    var local = point.matrixTransform(matrix.inverse());
    return {x: local.x, y: local.y};
  }
  function along(box, center, horizontal) {
    if (horizontal) {
      var pad = Math.min(12, box.w / 3);
      return clamp(center, box.x + pad, box.x + box.w - pad);
    }
    var padY = Math.min(12, box.h / 3);
    return clamp(center, box.y + padY, box.y + box.h - padY);
  }
  function route(a, b, index, count) {
    var shift = (index - (count - 1) / 2) * 18;
    var aCx = a.x + a.w / 2 + shift;
    var aCy = a.y + a.h / 2 + shift;
    var bCx = b.x + b.w / 2 + shift;
    var bCy = b.y + b.h / 2 + shift;
    var gapBelow = b.y - (a.y + a.h);
    var gapAbove = a.y - (b.y + b.h);
    if (gapBelow > 12 || gapAbove > 12) {
      var top = gapBelow > 12 ? a : b;
      var bottom = gapBelow > 12 ? b : a;
      var xTop = along(top, top === a ? aCx : bCx, true);
      var xBottom = along(bottom, bottom === a ? aCx : bCx, true);
      var points = [
        {x: xTop, y: top.y + top.h},
        {x: xTop, y: (top.y + top.h + bottom.y) / 2},
        {x: xBottom, y: (top.y + top.h + bottom.y) / 2},
        {x: xBottom, y: bottom.y}
      ];
      if (top !== a) points.reverse();
      return points;
    }
    var gapRight = b.x - (a.x + a.w);
    var gapLeft = a.x - (b.x + b.w);
    if (gapRight > 12 || gapLeft > 12) {
      var left = gapRight > 12 ? a : b;
      var right = gapRight > 12 ? b : a;
      var yLeft = along(left, left === a ? aCy : bCy, false);
      var yRight = along(right, right === a ? aCy : bCy, false);
      var across = [
        {x: left.x + left.w, y: yLeft},
        {x: (left.x + left.w + right.x) / 2, y: yLeft},
        {x: (left.x + left.w + right.x) / 2, y: yRight},
        {x: right.x, y: yRight}
      ];
      if (left !== a) across.reverse();
      return across;
    }
    var yA = along(a, aCy, false);
    var yB = along(b, bCy, false);
    var rail = Math.max(a.x + a.w, b.x + b.w) + 28 + Math.abs(shift);
    return [
      {x: a.x + a.w, y: yA},
      {x: rail, y: yA},
      {x: rail, y: yB},
      {x: b.x + b.w, y: yB}
    ];
  }
  function pointsAttr(points) {
    return points.map(function (point) {
      return point.x.toFixed(1) + "," + point.y.toFixed(1);
    }).join(" ");
  }
  function placeLabel(group, points) {
    var best = 0;
    var bestLen = -1;
    for (var i = 0; i < points.length - 1; i += 1) {
      var len = Math.abs(points[i + 1].x - points[i].x) + Math.abs(points[i + 1].y - points[i].y);
      if (len > bestLen) {
        bestLen = len;
        best = i;
      }
    }
    var midX = (points[best].x + points[best + 1].x) / 2;
    var midY = (points[best].y + points[best + 1].y) / 2;
    var label = group.querySelector(".etiquette");
    if (label) label.setAttribute("transform", "translate(" + midX.toFixed(1) + "," + midY.toFixed(1) + ")");
  }
  function placeCard(group, className, point, dx, dy) {
    var card = group.querySelector("." + className);
    if (!card) return;
    card.setAttribute("transform", "translate(" + (point.x + dx).toFixed(1) + "," + (point.y + dy).toFixed(1) + ")");
  }
  function grow(svg) {
    var maxX = 0;
    var maxY = 0;
    svg.querySelectorAll(".table").forEach(function (table) {
      if (table.getAttribute("display") === "none") return;
      var box = boxOf(table);
      maxX = Math.max(maxX, box.x + box.w);
      maxY = Math.max(maxY, box.y + box.h);
    });
    svg.querySelectorAll(".lien").forEach(function (lien) {
      if (lien.getAttribute("display") === "none") return;
      var line = lien.querySelector("polyline");
      if (!line) return;
      line.getAttribute("points").trim().split(/\\s+/).forEach(function (part) {
        var xy = part.split(",");
        maxX = Math.max(maxX, parseFloat(xy[0]));
        maxY = Math.max(maxY, parseFloat(xy[1]));
      });
    });
    var width = Math.max(parseFloat(svg.getAttribute("data-base-width")) || 0, Math.ceil(maxX + 36));
    var height = Math.max(parseFloat(svg.getAttribute("data-base-height")) || 0, Math.ceil(maxY + 36));
    svg.setAttribute("data-base-width", String(width));
    svg.setAttribute("data-base-height", String(height));
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    applyZoom(svg);
  }
  function applyZoom(svg) {
    var zoom = parseFloat(svg.getAttribute("data-zoom") || "1");
    var width = parseFloat(svg.getAttribute("data-base-width"));
    var height = parseFloat(svg.getAttribute("data-base-height"));
    svg.setAttribute("width", String(Math.ceil(width * zoom)));
    svg.setAttribute("height", String(Math.ceil(height * zoom)));
  }
  var zoomSteps = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4];
  function zoomIndex(svg) {
    var zoom = parseFloat(svg.getAttribute("data-zoom") || "1");
    var best = 0;
    var gap = Math.abs(zoomSteps[0] - zoom);
    zoomSteps.forEach(function (step, index) {
      var delta = Math.abs(step - zoom);
      if (delta < gap) {
        gap = delta;
        best = index;
      }
    });
    return best;
  }
  function scopeOf(node) {
    return node.closest(".panel") || node.closest(".wrap") || document.body;
  }
  function showZoom(svg) {
    var scope = scopeOf(svg);
    var zoom = parseFloat(svg.getAttribute("data-zoom") || "1");
    var level = scope.querySelector(".zoom-level");
    if (level) level.textContent = Math.round(zoom * 100) + " %";
    var index = zoomIndex(svg);
    var zoomIn = scope.querySelector('[data-zoom="in"]');
    var zoomOut = scope.querySelector('[data-zoom="out"]');
    if (zoomIn) zoomIn.disabled = index >= zoomSteps.length - 1;
    if (zoomOut) zoomOut.disabled = index <= 0;
  }
  function stepZoom(svg, direction) {
    var index = Math.max(0, Math.min(zoomSteps.length - 1, zoomIndex(svg) + direction));
    svg.setAttribute("data-zoom", String(zoomSteps[index]));
    applyZoom(svg);
    showZoom(svg);
  }
  function saveBlob(blob, name) {
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  function svgDocument(svg) {
    var clone = svg.cloneNode(true);
    var width = svg.getAttribute("data-base-width");
    var height = svg.getAttribute("data-base-height");
    clone.setAttribute("width", width);
    clone.setAttribute("height", height);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    var shapes = {rect: 1, path: 1, line: 1, text: 1, polyline: 1, polygon: 1, ellipse: 1, circle: 1};
    var liveNodes = svg.querySelectorAll("*");
    var copyNodes = clone.querySelectorAll("*");
    for (var i = 0; i < liveNodes.length && i < copyNodes.length; i += 1) {
      if (!shapes[liveNodes[i].localName]) continue;
      var computed = window.getComputedStyle(liveNodes[i]);
      if (computed.fill) copyNodes[i].setAttribute("fill", computed.fill);
      if (computed.stroke) copyNodes[i].setAttribute("stroke", computed.stroke);
      if (computed.strokeWidth) copyNodes[i].setAttribute("stroke-width", computed.strokeWidth);
      if (computed.strokeDasharray && computed.strokeDasharray !== "none") {
        copyNodes[i].setAttribute("stroke-dasharray", computed.strokeDasharray);
      }
      if (liveNodes[i].localName === "text") {
        copyNodes[i].setAttribute("font-family", computed.fontFamily);
        copyNodes[i].setAttribute("font-size", computed.fontSize);
        copyNodes[i].setAttribute("font-weight", computed.fontWeight);
      }
    }
    var background = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    background.setAttribute("x", "0");
    background.setAttribute("y", "0");
    background.setAttribute("width", width);
    background.setAttribute("height", height);
    background.setAttribute("fill", "#ffffff");
    var defs = clone.querySelector("defs");
    clone.insertBefore(background, defs ? defs.nextSibling : clone.firstChild);
    return new XMLSerializer().serializeToString(clone);
  }
  function exportPng(svg, name) {
    var markup = svgDocument(svg);
    var blob = new Blob([markup], {type: "image/svg+xml;charset=utf-8"});
    var url = URL.createObjectURL(blob);
    var image = new Image();
    image.onload = function () {
      var scale = 2;
      var canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      var context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      canvas.toBlob(function (png) {
        if (png) saveBlob(png, name);
      }, "image/png");
    };
    image.onerror = function () { URL.revokeObjectURL(url); };
    image.src = url;
  }
  function exportPdf(svg, name) {
    var markup = svgDocument(svg);
    var blob = new Blob([markup], {type: "image/svg+xml;charset=utf-8"});
    var url = URL.createObjectURL(blob);
    var image = new Image();
    image.onload = function () {
      var scale = 2;
      var width = Math.max(1, Math.round(image.width * scale));
      var height = Math.max(1, Math.round(image.height * scale));
      var canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      var context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, width, height);
      context.drawImage(image, 0, 0, width, height);
      URL.revokeObjectURL(url);
      canvas.toBlob(function (jpeg) {
        if (!jpeg) return;
        jpeg.arrayBuffer().then(function (buffer) {
          var pageW = Math.max(1, Math.round(parseFloat(svg.getAttribute("data-base-width")) || image.width));
          var pageH = Math.max(1, Math.round(parseFloat(svg.getAttribute("data-base-height")) || image.height));
          var pdf = pdfFromJpeg(new Uint8Array(buffer), width, height, pageW, pageH);
          saveBlob(new Blob([pdf], {type: "application/pdf"}), name);
        });
      }, "image/jpeg", 0.92);
    };
    image.onerror = function () { URL.revokeObjectURL(url); };
    image.src = url;
  }
  function pdfFromJpeg(bytes, pixelW, pixelH, pageW, pageH) {
    function latin1(text) {
      var out = new Uint8Array(text.length);
      for (var i = 0; i < text.length; i += 1) out[i] = text.charCodeAt(i) & 255;
      return out;
    }
    var objects = [
      latin1("1 0 obj\\n<< /Type /Catalog /Pages 2 0 R >>\\nendobj\\n"),
      latin1("2 0 obj\\n<< /Type /Pages /Count 1 /Kids [3 0 R] >>\\nendobj\\n"),
      latin1("3 0 obj\\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + pageW + " " + pageH + "] /Contents 4 0 R /Resources << /XObject << /Im 5 0 R >> >> >>\\nendobj\\n")
    ];
    var content = "q\\n" + pageW + " 0 0 " + pageH + " 0 0 cm\\n/Im Do\\nQ\\n";
    objects.push(latin1("4 0 obj\\n<< /Length " + content.length + " >>\\nstream\\n" + content + "endstream\\nendobj\\n"));
    var head = latin1("5 0 obj\\n<< /Type /XObject /Subtype /Image /Width " + pixelW + " /Height " + pixelH + " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + bytes.length + " >>\\nstream\\n");
    var tail = latin1("\\nendstream\\nendobj\\n");
    var imageObj = new Uint8Array(head.length + bytes.length + tail.length);
    imageObj.set(head, 0);
    imageObj.set(bytes, head.length);
    imageObj.set(tail, head.length + bytes.length);
    objects.push(imageObj);
    var header = latin1("%PDF-1.4\\n");
    var chunks = [header];
    var offsets = [0];
    var cursor = header.length;
    objects.forEach(function (part) {
      offsets.push(cursor);
      chunks.push(part);
      cursor += part.length;
    });
    var xref = "xref\\n0 " + (objects.length + 1) + "\\n0000000000 65535 f \\n";
    for (var index = 1; index < offsets.length; index += 1) {
      var offset = String(offsets[index]);
      xref += "0000000000".slice(offset.length) + offset + " 00000 n \\n";
    }
    xref += "trailer\\n<< /Size " + (objects.length + 1) + " /Root 1 0 R >>\\nstartxref\\n" + cursor + "\\n%%EOF";
    chunks.push(latin1(xref));
    var total = 0;
    chunks.forEach(function (part) { total += part.length; });
    var pdf = new Uint8Array(total);
    var at = 0;
    chunks.forEach(function (part) {
      pdf.set(part, at);
      at += part.length;
    });
    return pdf;
  }
  function refreshLinks(svg, name) {
    var boxes = {};
    svg.querySelectorAll(".table").forEach(function (table) {
      var box = boxOf(table);
      boxes[box.name] = box;
    });
    var groups = {};
    svg.querySelectorAll(".lien").forEach(function (lien) {
      var source = lien.getAttribute("data-source");
      var target = lien.getAttribute("data-target");
      if (source !== name && target !== name) return;
      var key = source + "\\n" + target;
      if (!groups[key]) groups[key] = [];
      groups[key].push(lien);
    });
    Object.keys(groups).forEach(function (key) {
      var list = groups[key];
      list.forEach(function (lien, index) {
        var source = boxes[lien.getAttribute("data-source")];
        var target = boxes[lien.getAttribute("data-target")];
        if (!source || !target || source.name === target.name) return;
        var points = route(source, target, index, list.length);
        var line = lien.querySelector("polyline");
        if (line) line.setAttribute("points", pointsAttr(points));
        placeLabel(lien, points);
        placeCard(lien, "card-source", points[0], 6, 2);
        placeCard(lien, "card-target", points[points.length - 1], 6, -14);
      });
    });
    grow(svg);
  }
  function isToggle(target) {
    return target && target.classList && target.classList.contains("toggle-champs");
  }
  function requiredMark(x, baseline) {
    var svgNs = "http://www.w3.org/2000/svg";
    var mark = document.createElementNS(svgNs, "g");
    mark.setAttribute("class", "obligatoire extra");
    mark.setAttribute("transform", "translate(" + x.toFixed(1) + "," + (baseline - 9).toFixed(1) + ")");
    var title = document.createElementNS(svgNs, "title");
    title.textContent = "Champ obligatoire";
    var path = document.createElementNS(svgNs, "path");
    path.setAttribute("d", "M5.5,0.6 L10,9.4 L1,9.4 Z");
    path.setAttribute("fill", "#d32f2f");
    var bang = document.createElementNS(svgNs, "text");
    bang.setAttribute("x", "5.5");
    bang.setAttribute("y", "8.2");
    bang.setAttribute("text-anchor", "middle");
    bang.setAttribute("font-family", "Segoe UI, sans-serif");
    bang.setAttribute("font-size", "7");
    bang.setAttribute("font-weight", "700");
    bang.setAttribute("fill", "#ffffff");
    bang.textContent = "!";
    mark.appendChild(title);
    mark.appendChild(path);
    mark.appendChild(bang);
    return mark;
  }
  function toggleFields(table) {
    var extra = JSON.parse(table.getAttribute("data-extra") || "[]");
    if (!extra.length) return;
    var open = table.getAttribute("data-open") === "true";
    var frame = table.querySelector(".frame");
    var base = parseFloat(table.getAttribute("data-collapsed-h"));
    var lineY = parseFloat(table.getAttribute("data-line-y"));
    var shown = parseInt(table.getAttribute("data-shown"), 10);
    var toggle = table.querySelector("text.toggle-champs.initial");
    var svgNs = "http://www.w3.org/2000/svg";
    var height = base;
    if (open) {
      table.querySelectorAll("text.champ-extra, text.reduire, .obligatoire.extra").forEach(function (node) { node.remove(); });
      toggle.removeAttribute("display");
      toggle.setAttribute("tabindex", "0");
      toggle.removeAttribute("aria-hidden");
      toggle.setAttribute("aria-expanded", "false");
      table.setAttribute("data-open", "false");
      toggle.focus();
    } else {
      toggle.setAttribute("display", "none");
      toggle.setAttribute("tabindex", "-1");
      toggle.setAttribute("aria-hidden", "true");
      toggle.setAttribute("aria-expanded", "true");
      extra.forEach(function (line, index) {
        var label = line && line.text ? line.text : String(line);
        var y = lineY + (shown - 1 + index) * 16;
        var text = document.createElementNS(svgNs, "text");
        text.setAttribute("class", "champ champ-extra");
        text.setAttribute("x", "8");
        text.setAttribute("y", String(y));
        text.setAttribute("font-family", "Consolas, monospace");
        text.setAttribute("font-size", "11");
        text.setAttribute("fill", "#17222e");
        text.textContent = label;
        table.appendChild(text);
        if (line && line.required) table.appendChild(requiredMark(8 + label.length * 6.0 + 4, y));
      });
      var reduce = document.createElementNS(svgNs, "text");
      reduce.setAttribute("class", "toggle-champs reduire");
      reduce.setAttribute("x", "8");
      reduce.setAttribute("y", String(lineY + (shown - 1 + extra.length) * 16));
      reduce.setAttribute("font-family", "Consolas, monospace");
      reduce.setAttribute("font-size", "11");
      reduce.setAttribute("tabindex", "0");
      reduce.setAttribute("role", "button");
      reduce.setAttribute("focusable", "true");
      reduce.setAttribute("aria-expanded", "true");
      reduce.textContent = "Réduire";
      table.appendChild(reduce);
      height = base + extra.length * 16;
      table.setAttribute("data-open", "true");
      table.ownerSVGElement.appendChild(table);
      reduce.focus();
    }
    frame.setAttribute("height", height.toFixed(1));
    table.setAttribute("data-h", height.toFixed(1));
    refreshLinks(table.ownerSVGElement, table.getAttribute("data-name"));
  }
  document.querySelectorAll(".table").forEach(function (table) {
    table.addEventListener("pointerdown", function (event) {
      if (isToggle(event.target)) {
        event.stopPropagation();
        return;
      }
      if (event.button !== undefined && event.button !== 0) return;
      event.preventDefault();
      var svg = table.ownerSVGElement;
      var start = cursor(svg, event);
      var originX = parseFloat(table.getAttribute("data-x"));
      var originY = parseFloat(table.getAttribute("data-y"));
      table.classList.add("dragging");
      try { table.setPointerCapture(event.pointerId); } catch (error) { /* le pointeur reste suivi par la fenêtre */ }
      function move(ev) {
        if (ev.pointerId !== undefined && event.pointerId !== undefined && ev.pointerId !== event.pointerId) return;
        var now = cursor(svg, ev);
        moveBox(table, Math.max(8, originX + now.x - start.x), Math.max(8, originY + now.y - start.y));
        refreshLinks(svg, table.getAttribute("data-name"));
      }
      function stop(ev) {
        if (ev && ev.type !== "keydown" && ev.pointerId !== undefined && event.pointerId !== undefined && ev.pointerId !== event.pointerId) return;
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", stop);
        window.removeEventListener("pointercancel", cancel);
        window.removeEventListener("keydown", onKey);
        table.classList.remove("dragging");
      }
      function cancel() {
        moveBox(table, originX, originY);
        refreshLinks(svg, table.getAttribute("data-name"));
        stop();
      }
      function onKey(ev) {
        if (ev.key !== "Escape") return;
        ev.preventDefault();
        cancel();
      }
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", stop);
      window.addEventListener("pointercancel", cancel);
      window.addEventListener("keydown", onKey);
    });
    table.addEventListener("click", function (event) {
      if (!isToggle(event.target) || event.detail > 1) return;
      event.preventDefault();
      event.stopPropagation();
      toggleFields(table);
    });
    table.addEventListener("dblclick", function (event) {
      if (!isToggle(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
    });
    table.addEventListener("keydown", function (event) {
      if (isToggle(event.target) && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        event.stopPropagation();
        toggleFields(table);
        return;
      }
      var x = parseFloat(table.getAttribute("data-x"));
      var y = parseFloat(table.getAttribute("data-y"));
      var step = event.shiftKey ? 24 : 12;
      if (event.key === "ArrowRight") x += step;
      else if (event.key === "ArrowLeft") x -= step;
      else if (event.key === "ArrowDown") y += step;
      else if (event.key === "ArrowUp") y -= step;
      else return;
      event.preventDefault();
      moveBox(table, Math.max(8, x), Math.max(8, y));
      refreshLinks(table.ownerSVGElement, table.getAttribute("data-name"));
    });
  });
  document.querySelectorAll(".schema-tools").forEach(function (tools) {
    var scope = scopeOf(tools);
    var svg = scope.querySelector("svg");
    if (!svg) return;
    var stem = tools.getAttribute("data-file") || "schema";
    tools.querySelector('[data-zoom="in"]').addEventListener("click", function () {
      stepZoom(svg, 1);
    });
    tools.querySelector('[data-zoom="out"]').addEventListener("click", function () {
      stepZoom(svg, -1);
    });
    tools.querySelector('[data-export="svg"]').addEventListener("click", function () {
      saveBlob(new Blob([svgDocument(svg)], {type: "image/svg+xml;charset=utf-8"}), stem + ".svg");
    });
    tools.querySelector('[data-export="png"]').addEventListener("click", function () {
      exportPng(svg, stem + ".png");
    });
    tools.querySelector('[data-export="pdf"]').addEventListener("click", function () {
      exportPdf(svg, stem + ".pdf");
    });
  });
  function tableNamed(panel, name) {
    var found = null;
    panel.querySelectorAll(".table").forEach(function (item) {
      if (item.getAttribute("data-name") === name) found = item;
    });
    return found;
  }
  function paintOption(option, show) {
    option.setAttribute("data-state", show ? "on" : "off");
    option.textContent = option.getAttribute("data-label") + (show ? " — affiché" : " — masqué");
  }
  function paintLinks(svg) {
    svg.querySelectorAll(".lien").forEach(function (lien) {
      var source = tableNamed(svg, lien.getAttribute("data-source"));
      var target = tableNamed(svg, lien.getAttribute("data-target"));
      var hidden = (source && source.getAttribute("display") === "none") || (target && target.getAttribute("display") === "none");
      if (hidden) lien.setAttribute("display", "none");
      else lien.removeAttribute("display");
    });
  }
  function setVisible(panel, name, show) {
    var table = tableNamed(panel, name);
    if (!table) return;
    if (show) table.removeAttribute("display");
    else table.setAttribute("display", "none");
    var select = panel.querySelector(".choix-objet");
    if (select) {
      Array.prototype.forEach.call(select.options, function (option) {
        if (option.value === name && option.getAttribute("data-label")) paintOption(option, show);
      });
    }
    paintLinks(table.ownerSVGElement);
    if (show) grow(table.ownerSVGElement);
  }
  document.querySelectorAll(".choix-objet").forEach(function (select) {
    select.addEventListener("change", function () {
      var name = select.value;
      select.value = "";
      if (!name) return;
      var panel = select.closest(".panel");
      var option = null;
      Array.prototype.forEach.call(select.options, function (item) {
        if (item.value === name) option = item;
      });
      var show = option && option.getAttribute("data-state") !== "on";
      setVisible(panel, name, show);
      syncTables();
      var live = panel.querySelector("[aria-live]");
      if (live) live.textContent = name + (show ? " affiché" : " masqué");
    });
  });
  function squadOf(table) {
    var label = table.getAttribute("aria-label") || "";
    var mark = ", squad ";
    var at = label.indexOf(mark);
    return at < 0 ? "" : label.slice(at + mark.length);
  }
  function linkedRanks(names, edges) {
    var parents = {};
    names.forEach(function (name) { parents[name] = []; });
    edges.forEach(function (edge) {
      if (parents[edge.source] && parents[edge.target]) parents[edge.source].push(edge.target);
    });
    var removed = {};
    var color = {};
    function visit(name) {
      color[name] = 1;
      parents[name].forEach(function (parent) {
        var state = color[parent] || 0;
        if (state === 1) removed[name + "\\n" + parent] = true;
        else if (state === 0) visit(parent);
      });
      color[name] = 2;
    }
    names.forEach(function (name) { if (!color[name]) visit(name); });
    var memo = {};
    function rank(name, stack) {
      if (memo[name] !== undefined) return memo[name];
      if (stack[name]) return 0;
      stack[name] = true;
      var above = parents[name].filter(function (parent) { return !removed[name + "\\n" + parent]; });
      var value = 0;
      above.forEach(function (parent) { value = Math.max(value, 1 + rank(parent, stack)); });
      delete stack[name];
      memo[name] = value;
      return value;
    }
    var ranks = {};
    names.forEach(function (name) { ranks[name] = rank(name, {}); });
    return {parents: parents, ranks: ranks};
  }
  function placeCluster(names, parents, ranks, sizeOf) {
    var levels = {};
    names.forEach(function (name) {
      var key = String(ranks[name]);
      if (!levels[key]) levels[key] = [];
      levels[key].push(name);
    });
    var ordered = Object.keys(levels).sort(function (a, b) { return Number(a) - Number(b); });
    var positions = {};
    var y = 0;
    var gapX = 48;
    var gapY = 64;
    ordered.forEach(function (key, index) {
      var row = levels[key].slice().sort(function (a, b) {
        function center(name) {
          var known = parents[name].filter(function (parent) { return positions[parent]; });
          if (!known.length) return 0;
          var sum = 0;
          known.forEach(function (parent) { sum += positions[parent].x + sizeOf(parent).w / 2; });
          return sum / known.length;
        }
        var delta = center(a) - center(b);
        if (delta) return delta;
        return a < b ? -1 : a > b ? 1 : 0;
      });
      var cursor = 0;
      var rowH = 0;
      row.forEach(function (name) {
        var size = sizeOf(name);
        var ideal = 0;
        var known = parents[name].filter(function (parent) { return positions[parent]; });
        if (known.length) {
          var sum = 0;
          known.forEach(function (parent) { sum += positions[parent].x + sizeOf(parent).w / 2; });
          ideal = sum / known.length - size.w / 2;
        }
        var x = Math.max(cursor, ideal);
        positions[name] = {x: x, y: y};
        cursor = x + size.w + gapX;
        rowH = Math.max(rowH, size.h);
      });
      y += rowH + (index === ordered.length - 1 ? 0 : gapY);
    });
    var minX = Infinity;
    var maxX = 0;
    var maxY = 0;
    names.forEach(function (name) {
      minX = Math.min(minX, positions[name].x);
      maxX = Math.max(maxX, positions[name].x + sizeOf(name).w);
      maxY = Math.max(maxY, positions[name].y + sizeOf(name).h);
    });
    names.forEach(function (name) { positions[name].x -= minX; });
    return {positions: positions, width: maxX - minX, height: maxY};
  }
  function railPoints(source, target, gutter, sourceMeta, targetMeta) {
    var upward = source.y >= target.y;
    var sx = clamp(source.x + source.w / 2, source.x + 16, source.x + source.w - 16);
    var tx = clamp(target.x + target.w / 2, target.x + 16, target.x + target.w - 16);
    var exitY = upward ? sourceMeta.rowTop - 18 : sourceMeta.rowBottom + 18;
    var entryY = upward ? targetMeta.rowBottom + 18 : targetMeta.rowTop - 18;
    return [
      {x: sx, y: upward ? source.y : source.y + source.h},
      {x: sx, y: exitY},
      {x: gutter, y: exitY},
      {x: gutter, y: entryY},
      {x: tx, y: entryY},
      {x: tx, y: upward ? target.y + target.h : target.y}
    ];
  }
  function drawLink(lien, points) {
    var line = lien.querySelector("polyline");
    if (line) line.setAttribute("points", pointsAttr(points));
    placeLabel(lien, points);
    placeCard(lien, "card-source", points[0], 6, 2);
    placeCard(lien, "card-target", points[points.length - 1], 6, -14);
  }
  function fitDiagram(svg) {
    var maxX = 0;
    var maxY = 0;
    svg.querySelectorAll(".table").forEach(function (table) {
      if (table.getAttribute("display") === "none") return;
      var box = boxOf(table);
      maxX = Math.max(maxX, box.x + box.w);
      maxY = Math.max(maxY, box.y + box.h);
    });
    svg.querySelectorAll(".lien").forEach(function (lien) {
      if (lien.getAttribute("display") === "none") return;
      var line = lien.querySelector("polyline");
      if (!line) return;
      line.getAttribute("points").trim().split(/\\s+/).forEach(function (part) {
        var xy = part.split(",");
        maxX = Math.max(maxX, parseFloat(xy[0]));
        maxY = Math.max(maxY, parseFloat(xy[1]));
      });
    });
    var width = Math.max(320, Math.ceil(maxX + 36));
    var height = Math.max(180, Math.ceil(maxY + 36));
    svg.setAttribute("data-base-width", String(width));
    svg.setAttribute("data-base-height", String(height));
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    applyZoom(svg);
  }
  function optimizePlacement(panel) {
    var svg = panel.querySelector("svg");
    if (!svg) return 0;
    var tables = [];
    svg.querySelectorAll(".table").forEach(function (table) {
      if (table.getAttribute("display") !== "none") tables.push(table);
    });
    if (!tables.length) return 0;
    var sizeOf = {};
    var byName = {};
    tables.forEach(function (table) {
      var name = table.getAttribute("data-name");
      byName[name] = table;
      sizeOf[name] = {w: parseFloat(table.getAttribute("data-w")), h: parseFloat(table.getAttribute("data-h"))};
    });
    var edges = [];
    svg.querySelectorAll(".lien").forEach(function (lien) {
      var source = lien.getAttribute("data-source");
      var target = lien.getAttribute("data-target");
      if (byName[source] && byName[target] && source !== target) edges.push({source: source, target: target, lien: lien});
    });
    var neighbours = {};
    tables.forEach(function (table) { neighbours[table.getAttribute("data-name")] = []; });
    edges.forEach(function (edge) {
      neighbours[edge.source].push(edge.target);
      neighbours[edge.target].push(edge.source);
    });
    var seen = {};
    var clusters = [];
    var alone = [];
    tables.forEach(function (table) {
      var start = table.getAttribute("data-name");
      if (seen[start]) return;
      var stack = [start];
      var group = [];
      seen[start] = true;
      while (stack.length) {
        var current = stack.pop();
        group.push(current);
        neighbours[current].forEach(function (other) {
          if (!seen[other]) {
            seen[other] = true;
            stack.push(other);
          }
        });
      }
      if (group.length > 1) clusters.push(group);
      else alone.push(byName[group[0]]);
    });
    clusters.sort(function (a, b) { return b.length - a.length; });
    var margin = 36;
    var cursorY = margin;
    var usedWidth = 0;
    var meta = {};
    clusters.forEach(function (names, index) {
      var info = linkedRanks(names, edges);
      var laid = placeCluster(names, info.parents, info.ranks, function (name) { return sizeOf[name]; });
      var longEdges = edges.filter(function (edge) {
        return info.ranks[edge.source] !== undefined && info.ranks[edge.target] !== undefined
          && Math.abs(info.ranks[edge.source] - info.ranks[edge.target]) > 1;
      });
      var gutter = margin + laid.width + 28;
      var rowTop = {};
      var rowBottom = {};
      names.forEach(function (name) {
        var top = cursorY + laid.positions[name].y;
        var bottom = top + sizeOf[name].h;
        var rank = info.ranks[name];
        if (rowTop[rank] === undefined) rowTop[rank] = top;
        rowBottom[rank] = Math.max(rowBottom[rank] || 0, bottom);
        moveBox(byName[name], margin + laid.positions[name].x, top);
      });
      names.forEach(function (name) {
        var rank = info.ranks[name];
        meta[name] = {component: index, rank: rank, gutter: gutter, rowTop: rowTop[rank], rowBottom: rowBottom[rank]};
      });
      var slot = 0;
      longEdges.forEach(function (edge) { meta[edge.source + "\\n" + edge.target] = gutter + slot++ * 16; });
      var blockWidth = laid.width + (slot ? 28 + slot * 16 : 0);
      usedWidth = Math.max(usedWidth, blockWidth);
      cursorY += laid.height + 80;
    });
    alone.sort(function (a, b) {
      var squad = squadOf(a).localeCompare(squadOf(b));
      if (squad) return squad;
      return a.getAttribute("data-name") < b.getAttribute("data-name") ? -1 : 1;
    });
    var wrap = Math.max(usedWidth, 1400);
    var x = margin;
    var rowH = 0;
    var previous = null;
    alone.forEach(function (table) {
      var squad = squadOf(table);
      var size = sizeOf[table.getAttribute("data-name")];
      if (previous !== null && squad !== previous && x > margin) {
        cursorY += rowH + 36;
        x = margin;
        rowH = 0;
      }
      if (x > margin && x + size.w > margin + wrap) {
        cursorY += rowH + 28;
        x = margin;
        rowH = 0;
      }
      moveBox(table, x, cursorY);
      x += size.w + 40;
      rowH = Math.max(rowH, size.h);
      previous = squad;
    });
    var boxes = {};
    tables.forEach(function (table) {
      var box = boxOf(table);
      boxes[box.name] = box;
    });
    var groups = {};
    edges.forEach(function (edge) {
      var key = edge.source + "\\n" + edge.target;
      if (!groups[key]) groups[key] = [];
      groups[key].push(edge.lien);
    });
    Object.keys(groups).forEach(function (key) {
      var list = groups[key];
      list.forEach(function (lien, index) {
        var source = boxes[lien.getAttribute("data-source")];
        var target = boxes[lien.getAttribute("data-target")];
        if (!source || !target) return;
        var sourceMeta = meta[source.name];
        var targetMeta = meta[target.name];
        var span = sourceMeta && targetMeta && sourceMeta.component === targetMeta.component
          ? Math.abs(sourceMeta.rank - targetMeta.rank) : 0;
        var points = span > 1
          ? railPoints(source, target, meta[source.name + "\\n" + target.name] || sourceMeta.gutter, sourceMeta, targetMeta)
          : route(source, target, index, list.length);
        drawLink(lien, points);
      });
    });
    fitDiagram(svg);
    var board = panel.querySelector(".board");
    if (board) {
      board.scrollTop = 0;
      board.scrollLeft = 0;
    }
    return tables.length;
  }
  document.querySelectorAll(".basculer-objets").forEach(function (button) {
    button.addEventListener("click", function () {
      var panel = button.closest(".panel");
      var show = button.getAttribute("data-mode") === "show";
      var select = panel.querySelector(".choix-objet");
      var names = [];
      if (select) {
        Array.prototype.forEach.call(select.options, function (option) {
          if (option.getAttribute("data-label")) names.push(option.value);
        });
      }
      names.forEach(function (name) { setVisible(panel, name, show); });
      button.setAttribute("data-mode", show ? "hide" : "show");
      button.textContent = show ? "Masquer tous les objets" : "Afficher tous les objets";
      syncTables();
      var live = panel.querySelector("[aria-live]");
      if (live) live.textContent = show ? "Tous les objets sont affichés" : "Tous les objets sont masqués";
    });
  });
  document.querySelectorAll(".optimiser-placement").forEach(function (button) {
    button.addEventListener("click", function () {
      var panel = button.closest(".panel");
      var count = optimizePlacement(panel);
      var live = panel.querySelector("[aria-live]");
      if (live) {
        live.textContent = count
          ? "Les " + count + " tables affichées sont regroupées en haut à gauche."
          : "Aucune table à placer.";
      }
    });
  });
  document.querySelectorAll(".board").forEach(function (board) {
    board.addEventListener("dblclick", function (event) {
      var svg = board.querySelector("svg");
      if (!svg || !svg.hasAttribute("data-zoom")) return;
      event.preventDefault();
      stepZoom(svg, event.ctrlKey ? -1 : 1);
    });
  });
})();
"""

