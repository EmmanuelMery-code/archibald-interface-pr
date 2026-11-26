"""Assemblage du document HTML."""

from __future__ import annotations

import html
import re

from parcours_html.assemble import Page
from parcours_html.brief import AccessGroup, DocCard, Group, Interface, LegendItem
from parcours_html.model_page import _SCRIPT, _tools
from parcours_html.svg import render_svg
from parcours_html.cells import parse_apihub, parse_env, parse_links, parse_referent, parse_system, parse_tickets
from parcours_html.textutil import clip, fold, render_guide, render_inlines, render_rich

PAGE_CSS = """
:root {
  --bg: #f6f8fa; --surface: #ffffff; --fg: #17222e; --muted: #5b6b7b; --line: #c9d3dd; --wire: #3c4a58;
  --sf: #0b5cab; --sf-soft: #e6f0fb; --apim: #0f7a6e; --apim-soft: #e3f4f1;
  --adfs: #2f5fd0; --ciam: #b4630a; --future: #8a94a0; --ext-soft: #eef1f4; --ok: #1f7a3a; --warn: #a15c00; --na: #b5473a; --pend: #7b3fc4; --pend-soft: #f1eafb;
  --sans: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif; --mono: "IBM Plex Mono", Consolas, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #0f151b; --surface: #17202a; --fg: #e3e9ef; --muted: #93a3b3; --line: #34424f; --wire: #a9b7c4;
  --sf: #6aa8ec; --sf-soft: #15283d; --apim: #4cc2b2; --apim-soft: #10302c;
  --adfs: #85a5f5; --ciam: #f0a54a; --future: #7a8693; --ext-soft: #1d2732; --ok: #5ccf7d; --warn: #f0a54a; --na: #e48a7c; --pend: #b98cf2; --pend-soft: #2a2140; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #0f151b; --surface: #17202a; --fg: #e3e9ef; --muted: #93a3b3; --line: #34424f; --wire: #a9b7c4;
  --sf: #6aa8ec; --sf-soft: #15283d; --apim: #4cc2b2; --apim-soft: #10302c;
  --adfs: #85a5f5; --ciam: #f0a54a; --future: #7a8693; --ext-soft: #1d2732; --ok: #5ccf7d; --warn: #f0a54a; --na: #e48a7c; --pend: #b98cf2; --pend-soft: #2a2140; color-scheme: dark }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 15px; line-height: 1.5; }
.wrap { max-width: 1480px; margin: 0 auto; padding-block: 28px 56px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); display: grid; gap: 28px; }
header h1 { font-size: 26px; margin: 0; text-wrap: balance; letter-spacing: -0.01em; }
.eyebrow { font: 500 12px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--sf); }
header p { margin: 4px 0 0; color: var(--muted); overflow-wrap: anywhere; max-width: 110ch; }
.titlerow { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 20px; }
.schema { width: 1440px; display: grid; gap: 12px; }
.schema-tools { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.schema-tools button {
  font: 600 14px var(--sans); color: var(--fg); background: var(--surface);
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 12px; cursor: pointer;
}
.schema-tools button:focus-visible { outline: 2px solid var(--sf); outline-offset: 2px; }
.schema-tools button:disabled { color: var(--muted); cursor: default; }
.zoom-level { min-width: 4.5em; color: var(--muted); font: 600 14px var(--mono); }
.zoom-hint { margin: 0; color: var(--muted); }
.board { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; overflow: auto; }
.board svg { display: block; height: auto; user-select: none; }
.legend { display: flex; flex-wrap: wrap; gap: 10px 24px; font-size: 13px; color: var(--muted); align-items: center; }
.legend > span { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; max-width: 100%; min-width: 0; }
.legend-note { flex: 1 1 12em; min-width: 0; overflow-wrap: anywhere; }
.legend svg { flex: none; }
.docs { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
.docs a { display: grid; gap: 2px; min-width: 0; padding: 10px 14px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--fg); text-decoration: none; }
.docs a b, .docs a span { overflow-wrap: anywhere; }
.docs a:hover, .docs a:focus-visible { border-color: var(--sf); outline: none; }
.docs a b { font-weight: 600; font-size: 14px; }
.docs a span { font: 11.5px var(--mono); color: var(--muted); }
.grp a { font: 500 11.5px var(--mono); color: var(--sf); margin-left: 10px; text-decoration: none; }
.grp a:hover, .grp a:focus-visible { text-decoration: underline; }
h2 { font-size: 18px; margin: 0 0 10px; }
.tbl { overflow-x: auto; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); }
table { border-collapse: collapse; width: 100%; min-width: 1080px; font-size: 13.5px; table-layout: fixed; }
.codes { display: flex; flex-wrap: wrap; gap: 4px; }
.codes span { font: 500 11.5px var(--mono); white-space: nowrap; padding: 1px 6px; border-radius: 4px; background: var(--ext-soft); color: var(--fg); }
.codes a { color: var(--sf); text-decoration: none; }
.codes a:hover, .codes a:focus-visible { text-decoration: underline; }
.dir { font-size: 12px; color: var(--muted); }
td, td code { overflow-wrap: anywhere; }
th, td { text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font: 500 11.5px var(--mono); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); background: var(--ext-soft); }
tr:last-child td { border-bottom: 0; }
td code { font: 12px var(--mono); color: var(--muted); }
td.grp { background: var(--ext-soft); font-weight: 600; font-size: 12.5px; color: var(--sf); }
.pill { display: inline-block; font: 500 11px var(--mono); padding: 1px 7px; border-radius: 99px; border: 1px solid currentColor; white-space: nowrap; }
.p-ok { color: var(--ok); } .p-warn { color: var(--warn); } .p-fut { color: var(--future); }
.a-adfs { color: var(--adfs); } .a-ciam { color: var(--ciam); } .a-oth { color: var(--apim); }
.qs { display: grid; gap: 8px; margin: 0; padding-left: 20px; max-width: 90ch; }
.t { font-family: var(--sans); fill: var(--fg); }
.tt { font: 600 13.5px var(--sans); fill: var(--fg); }
.ts { font: 11px var(--mono); fill: var(--muted); }
.th { font: 700 15px var(--sans); }
.zone-sf { fill: var(--sf-soft); stroke: var(--sf); stroke-width: 1.5; }
.zone-apim { fill: var(--apim-soft); stroke: var(--apim); stroke-width: 1.5; }
.zone-id { fill: var(--surface); stroke: var(--adfs); stroke-width: 1.5; }
.zone-ciam { fill: var(--surface); stroke: var(--ciam); stroke-width: 1.5; }
.mod { fill: var(--surface); stroke: var(--line); }
.fw { fill: var(--surface); stroke: var(--sf); stroke-dasharray: 3 3; }
.ext { fill: var(--ext-soft); stroke: var(--wire); stroke-width: 1; }
.extd { fill: var(--surface); stroke: var(--future); stroke-dasharray: 4 3; }
.w { fill: none; stroke: var(--wire); stroke-width: 1.6; }
.w-redir { fill: none; stroke: var(--wire); stroke-width: 1.4; stroke-dasharray: 6 4; }
.w-fut { fill: none; stroke: var(--future); stroke-width: 1.4; stroke-dasharray: 2 4; }
.w-etl { fill: none; stroke: var(--wire); stroke-width: 3; }
.w-auth { fill: none; stroke: var(--adfs); stroke-width: 1.4; }
.w-authc { fill: none; stroke: var(--ciam); stroke-width: 1.4; }
.mk { fill: var(--wire); } .mk-f { fill: var(--future); } .mk-a { fill: var(--adfs); } .mk-c { fill: var(--ciam); }
.c-adfs rect { fill: var(--surface); stroke: var(--adfs); } .c-adfs text { fill: var(--adfs); }
.c-ciam rect { fill: var(--surface); stroke: var(--ciam); } .c-ciam text { fill: var(--ciam); }
.c-oth rect { fill: var(--surface); stroke: var(--muted); } .c-oth text { fill: var(--muted); }
.chip text { font: 600 10px var(--mono); }
.lbl { font: 11px var(--sans); fill: var(--muted); }
.lblb { font: 600 11px var(--sans); fill: var(--fg); }
.halo { paint-order: stroke; stroke: var(--surface); stroke-width: 4px; stroke-linejoin: round; }
.c-sf { fill: var(--sf); } .c-apim { fill: var(--apim); } .c-ad { fill: var(--adfs); } .c-ci { fill: var(--ciam); }
.wrap > * { min-width: 0; }
a.pm { display: grid; gap: 1px; padding: 6px 12px; border: 1px solid var(--sf); border-radius: 8px; background: var(--sf-soft); color: var(--sf); text-decoration: none; }
a.pm b { font-size: 14px; } a.pm span { font-size: 11.5px; color: var(--muted); }
a.pm:hover b, a.pm:focus-visible b { text-decoration: underline; }
details.sec { display: grid; gap: 10px; }
details.sec > summary { list-style: none; cursor: pointer; display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px solid var(--line); }
details.sec > summary::-webkit-details-marker { display: none; }
details.sec > summary::before { content: "▸"; color: var(--sf); font-size: 14px; transition: transform .15s; }
details.sec[open] > summary::before { transform: rotate(90deg); }
details.sec > summary h2 { margin: 0; }
details.sec > summary:hover h2, details.sec > summary:focus-visible h2 { color: var(--sf); }
.secbar { display: flex; gap: 8px; justify-content: flex-end; }
.secbar button { font: 500 12px var(--sans); color: var(--sf); background: var(--sf-soft); border: 1px solid var(--sf); border-radius: 6px; padding: 4px 10px; cursor: pointer; }
.guide { color: var(--fg); font-size: 14px; }
.guide p { margin: 0 0 8px; }
.guide dl { margin: 0; display: grid; grid-template-columns: 210px 1fr; gap: 8px 18px; }
.guide dt { font-weight: 600; color: var(--sf); }
.guide dd { margin: 0; color: var(--muted); }
.guide dd b { color: var(--fg); }
.guide ul { margin: 4px 0 0; padding-left: 18px; display: grid; gap: 2px; }
.legend-mark { font-weight: 700; color: var(--sf); }
.docs { grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); }
.docs .dcard { display: grid; align-content: start; gap: 6px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.docs .dcard .dhead { display: grid; gap: 2px; padding: 0; border: 0; background: none; color: var(--fg); text-decoration: none; }
.docs .dcard .dhead:hover b, .docs .dcard .dhead:focus-visible b { color: var(--sf); }
.docs .dcard ul { list-style: none; margin: 4px 0 0; padding: 6px 0 0; border-top: 1px solid var(--line); display: grid; gap: 4px; }
.docs .dcard li a { display: flex; gap: 6px; align-items: baseline; font-size: 12px; color: var(--sf); text-decoration: none; overflow-wrap: anywhere; padding: 0; border: 0; border-radius: 0; background: none; }
.docs .dcard li a:hover, .docs .dcard li a:focus-visible { text-decoration: underline; }
.docs .dcard .nodoc { font-size: 12px; color: var(--muted); font-style: italic; }
.docs .dcard.pend { background: var(--pend-soft); border: 1.4px dashed var(--pend); }
.docs .dcard.pend .dhead b, .docs .dcard.pend .nodoc { color: var(--pend); } .docs .dcard.pend ul { border-top-color: var(--pend); }
.dt { flex: none; font: 600 10px var(--mono); padding: 0 4px; border-radius: 3px; border: 1px solid currentColor; }
.dt-word { color: var(--adfs); } .dt-excel { color: var(--ok); } .dt-json { color: var(--warn); } .dt-zip { color: var(--muted); }
.p-miss { color: var(--warn); } .p-na { color: var(--na); }
.trig { margin-top: 4px; font-size: 12px; color: var(--muted); }
.codes a { font: 500 11.5px var(--mono); white-space: nowrap; padding: 1px 6px; border-radius: 4px; background: var(--ext-soft); color: var(--sf); text-decoration: none; }
.na { font-size: 12px; color: var(--muted); font-style: italic; }
a.doc { color: var(--sf); font-size: 12.5px; text-decoration: none; font-weight: 500; }
a.doc:hover, a.doc:focus-visible { text-decoration: underline; }
a.fold, a.swg { display: block; margin-top: 3px; font-size: 11px; color: var(--muted); text-decoration: none; }
a.fold:hover, a.swg:hover, a.swg:focus-visible { text-decoration: underline; color: var(--sf); }
code.api, a.api { font: 11.5px var(--mono); color: var(--apim); overflow-wrap: anywhere; }
a.api { text-decoration: none; } a.api:hover, a.api:focus-visible { text-decoration: underline; }
.ref { display: block; font-weight: 600; font-size: 12.5px; }
.mail { display: block; font: 11px var(--mono); color: var(--muted); overflow-wrap: anywhere; user-select: all; }
.sapis { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.sapi { font: 500 11px var(--mono); color: var(--sf); text-decoration: none; border: 1px solid var(--line); border-radius: 4px; padding: 1px 5px; white-space: nowrap; }
.sapi span { color: var(--muted); margin-left: 5px; font-family: var(--sans); }
.sapi:hover, .sapi:focus-visible { border-color: var(--sf); }
table.wide { min-width: 1450px; }
.envtbl { min-width: 900px; }
.acctbl { min-width: 860px; }
.acctbl code { overflow-wrap: anywhere; }
.envh { text-align: center; }
.envv { font: 500 12px var(--mono); text-transform: uppercase; }
.envnote { color: var(--muted); margin: -4px 0 10px; }
h3.squad { margin: 18px 0 8px; font-size: 15px; color: var(--sf); }
h3.squad:first-child { margin-top: 0; }
.lk { cursor: pointer; }
.lk:hover rect, .lk:focus-visible rect { stroke: var(--sf); stroke-width: 2.2; }
.lk:focus { outline: none; }
.go { font: 600 13px var(--sans); fill: var(--sf); }
a.envlk { font-size: 11px; color: var(--sf); text-decoration: none; } a.envlk:hover, a.envlk:focus-visible { text-decoration: underline; }
a.envlk.kib { color: var(--apim); font-weight: 600; }
.envlks { display: flex; flex-wrap: wrap; gap: 2px 8px; margin-top: 3px; }
.sysl { display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap; margin-bottom: 3px; }
.sysn { font-size: 11.5px; color: var(--muted); min-width: 52px; }
.sysname { font-weight: 600; }
@media (max-width: 760px) {
  header h1 { font-size: 21px; }
  .guide dl { grid-template-columns: 1fr; gap: 2px; } .guide dd { margin-bottom: 8px; }
  .docs { grid-template-columns: 1fr; }
  .tbl { overflow-x: visible; border: 0; background: none; }
  .tbl table, .tbl tbody, .tbl tr, .tbl td { display: block; width: auto !important; min-width: 0 !important; }
  .tbl colgroup, .tbl thead { display: none; }
  .tbl tr { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; margin-bottom: 10px; padding: 6px 0; }
  .tbl td { border: 0; padding: 5px 12px; }
  .tbl td[data-label]::before { content: attr(data-label); display: block; font: 500 10.5px var(--mono); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); margin-bottom: 2px; }
  .tbl td.grp { background: none; border: 0; padding: 14px 2px 4px; font-size: 13px; }
  .tbl tr:has(> td.grp) { background: none; border: 0; padding: 0; margin: 0; }
  .legend { gap: 8px 16px; }
}
"""


_SECTION_SCRIPT = """
document.querySelectorAll(".secbar button").forEach(function (button) {
  button.addEventListener("click", function () {
    document.querySelectorAll("details.sec").forEach(function (section) { section.open = button.dataset.sec === "open"; });
  });
});
"""

ENV_LABELS = ("Jira", "Interface", "Système final", "mhint · APIM", "mhint · env. système final", "rec · APIM", "rec · env. système final")


def render_page(page: Page) -> str:
    brief = page.brief
    title = html.escape(brief.title)
    parts = [
        "<!doctype html>",
        '<html lang="fr">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title}</title>",
        '<link rel="preconnect" href="https://fonts.googleapis.com">',
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap">',
        f"<style>{PAGE_CSS}</style>",
        "</head>",
        "<body>",
        '<div class="wrap">',
        "<header>",
        f'<div class="eyebrow">{html.escape(brief.eyebrow)}</div>',
        f'<div class="titlerow"><h1>{title}</h1>{"".join(_header_link(card) for card in brief.header_links)}</div>',
    ]
    if brief.intro.strip():
        parts.append(f"<p>{render_inlines(brief.intro, pills=False)}</p>")
    parts.extend(
        [
            "</header>",
            '<div class="secbar"><button type="button" data-sec="close">Tout replier</button>'
            '<button type="button" data-sec="open">Tout déplier</button></div>',
        ]
    )
    parts.append(_guide_section(brief))
    schema = [
        '<div class="schema">',
        _tools(brief.title),
        '<p class="zoom-hint">Double-clic sur le schéma pour agrandir, Ctrl + double-clic pour réduire.</p>',
        f'<div class="board" aria-label="{html.escape(brief.title)}">',
        render_svg(page.diagram),
        "</div>",
        "</div>",
        _legend(brief, page.diagram),
    ]
    parts.append(_section(brief.schema_heading, "\n".join(schema), "schema"))
    parts.append(_docs_section(brief))
    parts.append(_registry_section(brief))
    parts.append(_environment_section(brief))
    parts.append(_access_section(brief))
    if brief.open_points:
        items = "".join(f"<li>{render_inlines(point, pills=False)}</li>" for point in brief.open_points)
        parts.append(_section(brief.open_heading, f'<ol class="qs">{items}</ol>'))
    parts.extend(["</div>", f"<script>{_SCRIPT}{_SECTION_SCRIPT}</script>", "</body>", "</html>", ""])
    return "\n".join(part for part in parts if part)


def _section(heading: str, body: str, section_id: str = "") -> str:
    ident = f' id="{section_id}"' if section_id else ""
    return f'<details class="sec" open{ident}><summary><h2>{html.escape(heading)}</h2></summary>\n{body}\n</details>'


def _link(href: str, label_html: str, css: str = "") -> str:
    cls = f' class="{css}"' if css else ""
    return f'<a{cls} href="{html.escape(href, quote=True)}" target="_blank" rel="noopener">{label_html}</a>'


def _arrow(label: str) -> str:
    text = label.strip() or "lien"
    return html.escape(text if text.endswith("↗") else text + " ↗")


def _header_link(card: DocCard) -> str:
    subtitle = f"<span>{html.escape(card.subtitle)}</span>" if card.subtitle.strip() else ""
    return _link(card.href, f"<b>{html.escape(card.title)}</b>{subtitle}", "pm")


def _guide_section(brief) -> str:
    if not brief.guide and not brief.guide_intro.strip():
        return ""
    body = ['<div class="guide">']
    if brief.guide_intro.strip():
        body.append(f"<p>{render_rich(brief.guide_intro)}</p>")
    if brief.guide:
        body.append("<dl>")
        for term, text in brief.guide:
            body.append(f"<dt>{html.escape(term)}</dt><dd>{render_guide(text)}</dd>")
        body.append("</dl>")
    body.append("</div>")
    return _section(brief.guide_heading, "\n".join(body), "lecture")


_FILE_KINDS = {"word": "dt-word", "excel": "dt-excel", "json": "dt-json"}


def _doc_card(card: DocCard) -> str:
    subtitle = f"<span>{html.escape(card.subtitle)}</span>" if card.subtitle.strip() else ""
    css = "dcard pend" if card.pending else "dcard"
    items = []
    for file in card.files:
        kind = file.kind.strip()
        tag = f'<span class="dt {_FILE_KINDS.get(fold(kind), "dt-zip")}">{html.escape(kind)}</span>' if kind else ""
        items.append(f"<li>{_link(file.href, tag + html.escape(file.title))}</li>")
    items.extend(f'<li class="nodoc">{html.escape(note)}</li>' for note in card.notes)
    listing = f"<ul>{''.join(items)}</ul>" if items else ""
    head = _link(card.href, f"<b>{html.escape(card.title)}</b>{subtitle}", "dhead")
    return f'<div class="{css}">{head}{listing}</div>'


def _docs_section(brief) -> str:
    cards = "\n".join(_doc_card(card) for card in brief.docs)
    return _section(brief.docs_heading, f'<div class="docs">\n{cards}\n</div>')


# ---------------------------------------------------------------------------
# Registre
# ---------------------------------------------------------------------------


def _registry_section(brief) -> str:
    squads = brief.squads()
    if not squads:
        body = []
        if brief.registry_note.strip():
            body.append(f'<p class="envnote">{render_rich(brief.registry_note)}</p>')
        body.append(_registry_table(brief, brief.groups))
        return _section(brief.registry_heading, "\n".join(body))
    body = []
    if brief.registry_note.strip():
        body.append(f'<p class="envnote">{render_rich(brief.registry_note)}</p>')
    for squad in squads:
        groups = [group for group in brief.groups if group.squad == squad]
        if not any(group.interfaces for group in groups):
            continue
        body.append(_squad_heading(squad))
        note = brief.squad_notes.get(squad, {}).get("registry_note", "")
        if note.strip():
            body.append(f'<p class="envnote">{render_rich(note)}</p>')
        body.append(_registry_table(brief, groups))
    return _section(brief.registry_heading, "\n".join(body))


def _squad_heading(squad: str) -> str:
    return f'<h3 class="squad">Squad {html.escape(squad)}</h3>' if squad else ""


def _registry_table(brief, groups: list[Group]) -> str:
    interfaces = [interface for group in groups for interface in group.interfaces]
    has_docs = any(item.docs.strip() for item in interfaces)
    has_api = any(item.apihub.strip() or item.swagger.strip() or item.tickets.strip() for item in interfaces)
    has_referent = any(item.referent.strip() for item in interfaces)
    links = [href for item in interfaces for href in item.code_links.values() if href]
    first = "Jira" if links and all("/browse/" in href for href in links) else "Code"
    columns = [(first, "130px" if has_docs or has_api or has_referent else "150px")]
    columns.append(("Interface", "14%" if has_docs or has_api or has_referent else "20%"))
    columns.append(("Type", "76px" if has_docs or has_api or has_referent else "96px"))
    columns.append(("Canal et authentification", ""))
    columns.append(("Composants Salesforce", "13%" if has_docs or has_api or has_referent else "22%"))
    if has_docs:
        columns.append(("Doc SharePoint", "190px"))
    if has_api:
        columns.append(("APIHub · tickets APIM", "220px"))
    if has_referent:
        columns.append(("Référent", "180px"))
    wide = has_docs or has_api or has_referent
    labels = tuple(name for name, _width in columns)
    pill_labels = tuple(item.label for item in brief.legend if item.kind == "pill" and item.label.strip())
    body = []
    cols = "".join(f'<col style="width:{width}">' if width else "<col>" for _name, width in columns)
    head = "".join(f"<th>{html.escape(name)}</th>" for name in labels)
    body.append('<div class="tbl"><table class="wide">' if wide else '<div class="tbl"><table>')
    body.append(f"<colgroup>{cols}</colgroup>")
    body.append(f"<thead><tr>{head}</tr></thead>")
    body.append("<tbody>")
    for group in groups:
        body.append(_group_row(group, len(columns)))
        for interface in group.interfaces:
            body.append(_interface_row(interface, labels, pill_labels, has_docs, has_api, has_referent))
    body.append("</tbody></table></div>")
    return "\n".join(body)


def _cell(label: str, content: str) -> str:
    return f'<td data-label="{html.escape(label, quote=True)}">{content}</td>'


def _docs_cell(text: str) -> str:
    out = []
    for index, (label, href) in enumerate(parse_links(text)):
        out.append(_link(href, _arrow(label or "document"), "doc" if index == 0 else "fold"))
    return "".join(out)


def _na(text: str) -> str:
    folded = fold(text)
    if folded in {"non concerne", "na", "n/a"}:
        return f'<span class="na">{html.escape(text)}</span>'
    if folded in {"a definir", "a completer"}:
        return f'<span class="pill p-miss">{html.escape(text)}</span>'
    return f'<code class="api">{html.escape(text)}</code>'


def _api_cell(interface: Interface) -> str:
    out = []
    api = parse_apihub(interface.apihub)
    if api.href:
        out.append(_link(api.href, html.escape(api.path or "APIHub"), "api"))
    elif api.text:
        out.append(_na(api.text))
    swagger = interface.swagger.strip()
    if swagger.casefold().startswith(("http://", "https://")):
        out.append(_link(swagger, "swagger SharePoint ↗", "swg"))
    tickets = parse_tickets(interface.tickets)
    if tickets:
        chips = []
        for ticket in tickets:
            note = f"<span>{html.escape(ticket.note)}</span>" if ticket.note else ""
            chips.append(_link(ticket.href, html.escape(ticket.code) + note, "sapi"))
        out.append(f'<div class="sapis">{"".join(chips)}</div>')
    return "".join(out)


def _referent_cell(text: str) -> str:
    names, mails = parse_referent(text)
    return "".join(f'<span class="ref">{html.escape(name)}</span>' for name in names) + "".join(
        f'<span class="mail">{html.escape(mail)}</span>' for mail in mails
    )


def _group_row(group: Group, span: int = 5) -> str:
    links = "".join(_link(href, html.escape(label)) for label, href in group.links)
    return f'<tr><td class="grp" colspan="{span}">{html.escape(group.title)}{links}</td></tr>'


def _interface_row(
    interface: Interface,
    labels: tuple[str, ...],
    pill_labels: tuple[str, ...] = (),
    has_docs: bool = False,
    has_api: bool = False,
    has_referent: bool = False,
) -> str:
    codes = "".join(_code_chip(code, interface.code_links.get(code, "")) for code in interface.codes)
    kind = html.escape(interface.kind)
    if interface.direction:
        kind += f'<br><span class="dir">{html.escape(interface.direction)}</span>'
    components = "—" if interface.components.strip() in {"—", "-", ""} else render_inlines(interface.components, pills=False)
    name = render_inlines(interface.name, pills=False)
    status = interface.status.strip()
    if status and fold(status) != "en place":
        name += f'<div class="trig"><span class="pill {_status_class(status)}">{html.escape(status)}</span></div>'
    channel_first, *channel_more = interface.channel.split("\n")
    channel = render_inlines(channel_first, labels=pill_labels)
    channel += "".join(f'<div class="trig">{render_rich(line)}</div>' for line in channel_more if line.strip())
    if interface.trigger.strip():
        channel += f'<div class="trig">Déclencheur : {render_inlines(interface.trigger, pills=False)}</div>'
    cells = [
        _cell(labels[0], f'<div class="codes">{codes}</div>'),
        _cell("Interface", name),
        _cell("Type", kind),
        _cell("Canal et authentification", channel),
        _cell("Composants Salesforce", components),
    ]
    if has_docs:
        cells.append(_cell("Doc SharePoint", _docs_cell(interface.docs)))
    if has_api:
        cells.append(_cell("APIHub · tickets APIM", _api_cell(interface)))
    if has_referent:
        cells.append(_cell("Référent", _referent_cell(interface.referent)))
    return "<tr>" + "".join(cells) + "</tr>"


def _code_chip(code: str, href: str) -> str:
    label = html.escape(code)
    if not href:
        return f"<span>{label}</span>"
    target = html.escape(href, quote=True)
    return f'<span><a href="{target}" target="_blank" rel="noopener">{label}</a></span>'


def _status_class(status: str) -> str:
    folded = status.casefold()
    if folded == "en place":
        return "p-ok"
    if folded.startswith("à venir"):
        return "p-fut"
    return "p-warn"


# ---------------------------------------------------------------------------
# Environnements et accès
# ---------------------------------------------------------------------------


def _env_value(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    folded = fold(text)
    if folded == "na":
        return '<span class="pill p-na">NA</span>'
    if folded in {"a completer", "a definir"}:
        return f'<span class="pill p-miss">{html.escape(text)}</span>'
    return f'<span class="envv">{html.escape(text)}</span>'


def _env_links(links: list[tuple[str, str]]) -> str:
    return "".join(_link(href, _arrow(label), "envlk") for label, href in links)


def _env_cell(text: str) -> str:
    env = parse_env(text)
    out = [_env_value(env.value)]
    ordinary = [(label, href) for label, href in env.links if "kibana" not in fold(label)]
    logs = [(label, href) for label, href in env.links if "kibana" in fold(label)]
    if ordinary:
        out.append(f'<div class="envlks">{_env_links(ordinary)}</div>')
    for label, href in logs:
        out.append(f'<div class="envlks">{_link(href, _arrow(label), "envlk kib")}</div>')
    for system in env.systems:
        link = _link(system.href, _arrow(system.label), "envlk") if system.href else ""
        out.append(
            f'<div class="sysl"><span class="sysn">{html.escape(system.name)}</span>{_env_value(system.value)}{link}</div>'
        )
    return "".join(out)


def _system_cell(text: str) -> str:
    name, extra = parse_system(text)
    if not name:
        return ""
    more = f'<div class="trig">{html.escape(extra)}</div>' if extra else ""
    return f'<span class="sysname">{html.escape(name)}</span>{more}'


def _environment_section(brief) -> str:
    groups = [(group, [item for item in group.interfaces if item.has_environments()]) for group in brief.groups]
    groups = [(group, items) for group, items in groups if items]
    if not groups:
        return ""
    body = []
    if brief.env_note.strip():
        body.append(f'<p class="envnote">{render_rich(brief.env_note)}</p>')
    squads = [squad for squad in brief.squads() if any(group.squad == squad for group, _items in groups)]
    if not squads:
        body.append(_environment_table(groups))
    for squad in squads:
        body.append(_squad_heading(squad))
        note = brief.squad_notes.get(squad, {}).get("env_note", "")
        if note.strip():
            body.append(f'<p class="envnote">{render_rich(note)}</p>')
        body.append(_environment_table([(group, items) for group, items in groups if group.squad == squad]))
    return _section(brief.env_heading, "\n".join(body), "environnements")


def _environment_table(groups: list[tuple[Group, list[Interface]]]) -> str:
    body = []
    body.append('<div class="tbl"><table class="envtbl">')
    body.append(
        '<colgroup><col style="width:170px"><col><col style="width:170px"><col style="width:130px">'
        '<col style="width:150px"><col style="width:130px"><col style="width:150px"></colgroup>'
    )
    body.append(
        '<thead><tr><th rowspan="2">Jira</th><th rowspan="2">Interface</th><th rowspan="2">Système final</th>'
        '<th colspan="2" class="envh">Salesforce mhint</th><th colspan="2" class="envh">Salesforce rec</th></tr>'
        "<tr><th>APIM</th><th>Env. système final</th><th>APIM</th><th>Env. système final</th></tr></thead>"
    )
    body.append("<tbody>")
    for group, items in groups:
        body.append(f'<tr><td class="grp" colspan="7">{html.escape(group.title)}</td></tr>')
        for item in items:
            values = (
                f"<code>{html.escape(', '.join(item.codes))}</code>" if item.codes else "",
                render_inlines(item.name, pills=False),
                _system_cell(item.system),
                _env_value(parse_env(item.mhint_apim).value),
                _env_cell(item.mhint_env),
                _env_value(parse_env(item.rec_apim).value),
                _env_cell(item.rec_env),
            )
            body.append("<tr>" + "".join(_cell(label, value) for label, value in zip(ENV_LABELS, values)) + "</tr>")
    body.append("</tbody></table></div>")
    return "\n".join(body)


def _access_section(brief) -> str:
    groups = [group for group in brief.access if group.rights]
    if not groups:
        return ""
    body = []
    if brief.access_note.strip():
        body.append(f'<p class="envnote">{render_rich(brief.access_note)}</p>')
    squads = list(dict.fromkeys(group.squad for group in groups))
    if not any(squads):
        body.append(_access_table(groups))
    else:
        for squad in squads:
            body.append(_squad_heading(squad))
            note = brief.squad_notes.get(squad, {}).get("access_note", "")
            if note.strip():
                body.append(f'<p class="envnote">{render_rich(note)}</p>')
            body.append(_access_table([group for group in groups if group.squad == squad]))
    return _section(brief.access_heading, "\n".join(body), "acces")


def _access_table(groups: list[AccessGroup]) -> str:
    body = []
    body.append('<div class="tbl"><table class="acctbl">')
    body.append('<colgroup><col style="width:44%"><col style="width:28%"><col></colgroup>')
    body.append("<thead><tr><th>Droit MyAccess</th><th>Usage</th><th>Interfaces concernées</th></tr></thead><tbody>")
    for group in groups:
        if group.title.strip():
            body.append(f'<tr><td class="grp" colspan="3">{html.escape(group.title)}</td></tr>')
        for right in group.rights:
            body.append(
                "<tr>"
                + _cell("Droit MyAccess", f"<code>{html.escape(right.name)}</code>")
                + _cell("Usage", html.escape(right.usage))
                + _cell("Interfaces concernées", html.escape(right.scope))
                + "</tr>"
            )
    body.append("</tbody></table></div>")
    return "\n".join(body)


_CHIP_NOTES = (
    ("Bearer token", ("bearer token", "bearer")),
)


def _legend(brief, diagram) -> str:
    items = list(brief.legend)
    known = {item.label.casefold() for item in items if item.kind == "pill"}
    used: list[str] = []
    for module in diagram.modules:
        for chip in module.chips:
            if chip not in used and any(chip == label for label, _keys in _CHIP_NOTES):
                used.append(chip)
    for label, _keys in _CHIP_NOTES:
        if label in used and label.casefold() not in known:
            items.append(LegendItem("pill", "a-oth", label, _chip_note(brief, label)))
    chunks = ['<div class="legend">']
    for item in items:
        if item.kind == "line":
            chunks.append(
                f'<span><svg width="40" height="10"><line x1="0" y1="5" x2="40" y2="5" class="{item.css}"/></svg>'
                f"{html.escape(item.label)}</span>"
            )
        elif item.kind == "mark":
            chunks.append(
                f'<span><b class="legend-mark">{html.escape(item.label)}</b>'
                f'<span class="legend-note">{html.escape(item.note)}</span></span>'
            )
        else:
            note = html.escape(item.note)
            chunks.append(
                f'<span><span class="pill {item.css}">{html.escape(item.label)}</span>'
                f'<span class="legend-note">{note}</span></span>'
            )
    chunks.append("</div>")
    return "\n".join(chunks)


def _chip_note(brief, label: str) -> str:
    for item in brief.legend:
        if item.kind == "pill" and item.label.casefold() == label.casefold() and item.note.strip():
            return item.note.strip()
    keys = next(notes for name, notes in _CHIP_NOTES if name == label)
    for key in keys:
        for sentence in _sentences(brief):
            folded = sentence.casefold()
            if not re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", folded) or folded.strip(" .") == key:
                continue
            return _around(sentence, key)
    return "à completer"


def _sentences(brief) -> list[str]:
    chunks = [brief.intro, *brief.open_points]
    for group in brief.groups:
        for interface in group.interfaces:
            chunks.extend((interface.channel, interface.trigger, interface.name))
    found: list[str] = []
    for chunk in chunks:
        if not chunk:
            continue
        found.extend(part.strip() for part in re.split(r"(?<=[.!?])\s+", chunk) if part.strip())
    return found


def _around(sentence: str, key: str) -> str:
    folded = sentence.casefold()
    index = folded.find(key)
    start = max(0, index - 70)
    end = min(len(sentence), index + len(key) + 90)
    fragment = " ".join(sentence[start:end].split()).strip(" ,;·")
    if start > 0:
        fragment = "…" + fragment
    if end < len(sentence):
        fragment += "…"
    if fragment.casefold().strip(" .…") == key:
        return "à completer"
    return clip(fragment, 160)
