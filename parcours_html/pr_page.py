"""Page HTML d'une pull request : rapport factuel et graphiques zoomables, sans dépendance externe."""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from datetime import datetime

from parcours_html.i18n import language, t
from parcours_html import pr_bpmn, pr_diagrams, pr_graphs, pr_mermaid
from parcours_html.github_pr import PullRequest
from parcours_html.pr_analysis import Analysis, CATEGORY_LABELS, analyze
from parcours_html.pr_script import SCRIPT_TEMPLATE

BASE_CSS = """
:root{--bg:#f6f7f9;--fg:#1c2330;--muted:#5d6878;--line:#d9dee6;--card:#ffffff;--soft:#eef2f7;--accent:#0b5cab;--add:#1f7a3a;--bad:#b3261e;--warn:#9a6200;color-scheme:light dark;--font:Inter,"Segoe UI",system-ui,-apple-system,sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#12161d;--fg:#e4e8ef;--muted:#9aa5b5;--line:#2c3441;--card:#1a202a;--soft:#222a36;--accent:#6aa8ec;--add:#5ccf7d;--bad:#ff8a80;--warn:#ffc266}}
body{background:var(--bg);color:var(--fg);font-family:var(--font);font-size:15px;line-height:1.6;margin:0;padding:28px 16px 56px}
main{max-width:1120px;margin:0 auto;display:flex;flex-direction:column;gap:28px}
h1,h2,h3{margin:0}h1{font-size:28px}h2{font-size:21px;padding-top:8px;border-top:1px solid var(--line)}h3{font-size:16px}
p{margin:0}.muted{color:var(--muted)}a{color:var(--accent)}
section{display:flex;flex-direction:column;gap:14px;min-width:0}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:14px;display:flex;flex-direction:column;gap:10px;min-width:0}
figcaption{color:var(--muted);font-size:13px}
.tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.tools button{font:600 13px var(--font);color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:6px;padding:4px 10px;cursor:pointer}
.tools button:hover{border-color:var(--accent)}.tools button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.zl{min-width:4.2em;color:var(--muted);font:600 13px ui-monospace,Consolas,monospace}
.hint{color:var(--muted);font-size:12.5px}
.board{overflow:auto;max-height:78vh;border:1px solid var(--line);border-radius:4px;cursor:grab;background:var(--bg)}
.board.drag{cursor:grabbing;user-select:none}
.board svg{display:block}
.finding{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--warn);padding:12px 14px;border-radius:4px;display:flex;flex-direction:column;gap:4px}
.finding.hi{border-left-color:var(--bad)}.finding.lo,.finding.info{border-left-color:var(--muted)}.finding.ok{border-left-color:var(--add)}
.tag{font-size:11px;letter-spacing:.06em;text-transform:uppercase;font-weight:600}
.hi .tag{color:var(--bad)}.mid .tag{color:var(--warn)}.lo .tag,.info .tag{color:var(--muted)}.ok .tag{color:var(--add)}
code{font-size:13px;background:var(--card);border:1px solid var(--line);padding:0 4px;border-radius:3px;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
td.n,th.n{text-align:right;white-space:nowrap}td.f{overflow-wrap:anywhere;font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
.tw{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:6px}
.add{color:var(--add)}.del{color:var(--bad)}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:1px 9px;border-radius:99px;border:1px solid currentColor}
.meta{display:flex;flex-wrap:wrap;gap:6px 18px}
.comment{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:10px 14px;display:flex;flex-direction:column;gap:4px}
.comment .who{font-size:12.5px;color:var(--muted)}
.body p+p,.body ul{margin-top:8px}.body ul{padding-left:22px;margin-bottom:0}.body h4{margin:10px 0 0;font-size:15px}
"""

SVG_CSS = """
.s-box{fill:var(--card);stroke:var(--line);stroke-width:1.2}.s-soft{fill:var(--soft)}.s-pr{fill:var(--soft);stroke:var(--accent);stroke-width:1.6}
.s-add{fill:var(--add)}.s-del{fill:var(--bad)}
.s-t{font:600 13px var(--font);fill:var(--fg)}.s-t2{font:13px var(--font);fill:var(--fg)}.s-m{font:12px var(--font);fill:var(--muted)}
.s-mono{font:12px ui-monospace,Consolas,monospace;fill:var(--muted)}
.s-w{fill:none;stroke:var(--muted);stroke-width:1.4}.s-wd{stroke-dasharray:5 4}.s-mk{fill:var(--muted)}
.n-added{stroke:var(--add);stroke-width:2}.n-modified{stroke:var(--accent);stroke-width:2}.n-removed{stroke:var(--bad);stroke-width:2}.n-test{stroke-dasharray:5 3}
.b-task{fill:var(--card);stroke:var(--muted);stroke-width:1.2}
.f-create,.f-update,.f-delete,.f-lookup{stroke:var(--accent);stroke-width:1.6}.f-action,.f-subflow{stroke:var(--warn);stroke-width:1.6}.f-error{stroke:var(--bad);stroke-width:1.6}
.b-gate{fill:var(--soft);stroke:var(--warn);stroke-width:1.4}
.b-start{fill:var(--card);stroke:var(--add);stroke-width:2}
.b-end{fill:var(--card);stroke:var(--muted);stroke-width:2.4}.b-end.bad{stroke:var(--bad)}
.b-entry{fill:var(--soft);stroke:var(--accent);stroke-width:1.8}.b-entry.e-flow{stroke:var(--warn)}
.b-class{fill:var(--card);stroke:var(--line);stroke-width:1.2}.b-class.n-added{stroke:var(--add);stroke-width:2}.b-class.n-modified{stroke:var(--accent);stroke-width:2}.b-class.n-removed{stroke:var(--bad);stroke-width:2}.b-class.ext{fill:var(--soft);stroke-dasharray:5 3}
.b-db{fill:var(--soft);stroke:var(--accent);stroke-width:1.4}
.b-t{font:600 12.5px var(--font);fill:var(--fg);text-anchor:middle}.b-m{font:11.5px var(--font);fill:var(--muted);text-anchor:middle}
.b-c{font:11.5px ui-monospace,Consolas,monospace;fill:var(--fg);text-anchor:middle}.b-g{font:11.5px var(--font);fill:var(--fg);text-anchor:middle}
.b-lbl{font:11.5px var(--font);fill:var(--fg);paint-order:stroke;stroke:var(--bg);stroke-width:4px;stroke-linejoin:round}
.b-fault{stroke:var(--bad)}.b-db-line{stroke:var(--accent)}
.b-life{fill:none;stroke:var(--line);stroke-width:1.2;stroke-dasharray:4 4}
.b-part{fill:var(--card);stroke:var(--muted);stroke-width:1.4}.b-part.p-entry{fill:var(--soft);stroke:var(--accent);stroke-width:1.8}.b-part.p-db{fill:var(--soft);stroke:var(--accent)}.b-part.p-actor{stroke:var(--add)}.b-part.p-ext{stroke-dasharray:5 3}
.b-frame{fill:none;stroke:var(--muted);stroke-width:1.1}.b-tag{fill:var(--soft);stroke:var(--muted);stroke-width:1.1}.b-tagt{font:600 11px var(--font);fill:var(--fg)}
.k-open,.k-commit{fill:var(--accent)}.k-review{fill:var(--warn)}.k-comment{fill:var(--muted)}.k-merge{fill:var(--add)}.k-close{fill:var(--bad)}
.b-legend{fill:var(--soft);stroke:var(--line);stroke-width:1}.b-ltitle{font:600 12px var(--font);fill:var(--fg)}.b-l{font:12px var(--font);fill:var(--fg)}
.node{cursor:move}.node.dragging{opacity:.85}svg{user-select:none}
"""

APP_CSS = """
.tools .grp{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-left:6px;padding-left:12px;border-left:1px solid var(--line)}
.tools .grp span{font-size:12.5px;color:var(--muted)}
.orient{display:flex;flex-direction:column;gap:6px;min-width:0}
.orient-bar{margin-bottom:2px}
.view[hidden]{display:none}
@page wide{size:A4 landscape;margin:12mm}
@media print{.tools,.orient-bar{display:none !important}[data-view="h"]{page:wide;break-after:page}
.view figure{break-inside:avoid}.board{overflow:visible;max-height:none;border:0}.board svg{width:100% !important;height:auto !important}}
"""

CSS = BASE_CSS + SVG_CSS + APP_CSS

# Les exports sont toujours en thème clair : les variables sont posées sur l'élément svg exporté.
EXPORT_VARS = (
    "svg{--bg:#ffffff;--fg:#1c2330;--muted:#5d6878;--line:#d9dee6;--card:#ffffff;--soft:#eef2f7;--accent:#0b5cab;"
    "--add:#1f7a3a;--bad:#b3261e;--warn:#9a6200;--font:'Segoe UI',Arial,sans-serif}\n"
)
EXPORT_CSS = EXPORT_VARS + SVG_CSS


def _script() -> str:
    """Script de la page, dans la langue choisie (les messages du script sont fixés au moment de la création)."""

    return SCRIPT_TEMPLATE.replace("__EXPORT_CSS__", json.dumps(EXPORT_CSS)).replace(
        "__EXPORT_ERROR__",
        json.dumps(t("L'export a échoué : le navigateur n'a pas pu dessiner ce graphique."), ensure_ascii=False),
    )

_STATE = {"open": "Ouverte", "closed": "Fermée"}
_LEVELS = {"hi": "Important", "mid": "Moyen", "lo": "Mineur", "info": "Information", "ok": "Point positif"}
_FILE_STATUS = {"added": "ajouté", "modified": "modifié", "removed": "supprimé", "renamed": "renommé", "copied": "copié", "changed": "modifié"}


def file_name(pr: PullRequest) -> str:
    folded = unicodedata.normalize("NFKD", pr.title).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", folded).strip("_")[:60].strip("_")
    return f"PR_{pr.ref.number}_{slug}.html" if slug else f"PR_{pr.ref.number}.html"


def _e(value: str) -> str:
    return html.escape(value, quote=True)


def _when(value: str) -> str:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return value or "?"


def _inline(value: str) -> str:
    text = html.escape(value, quote=False)
    text = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", text)
    return re.sub(
        r"(?<![\"'>=])(https?://[^\s<)]+)",
        lambda match: f'<a href="{match.group(1)}" target="_blank" rel="noopener">{match.group(1)}</a>',
        text,
    )


def _prose(value: str, limit: int = 4000) -> str:
    """Texte Markdown simple (paragraphes, listes, titres, code en ligne), tout échappé."""

    value = re.sub(r"<!--.*?-->", "", value, flags=re.DOTALL)
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", value)
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", value)
    if len(value) > limit:
        value = value[:limit].rstrip() + "…"
    parts: list[str] = []
    items: list[str] = []

    def flush() -> None:
        if items:
            parts.append("<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>")
            items.clear()

    paragraph: list[str] = []

    def close_paragraph() -> None:
        if paragraph:
            parts.append("<p>" + "<br>".join(paragraph) + "</p>")
            paragraph.clear()

    for raw in value.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            flush()
            close_paragraph()
        elif re.match(r"^[-*]\s+", line):
            close_paragraph()
            items.append(_inline(re.sub(r"^[-*]\s+(\[[ xX]\]\s*)?", lambda m: ("☑ " if m.group(1) and "x" in m.group(1).casefold() else "☐ ") if m.group(1) else "", line)))
        elif line.startswith("#"):
            flush()
            close_paragraph()
            parts.append(f"<h4>{_inline(line.lstrip('# ').strip())}</h4>")
        else:
            flush()
            paragraph.append(_inline(line))
    flush()
    close_paragraph()
    return "".join(parts)


def _figure(svg: str, caption: str, name: str, mermaid: str = "", draggable: bool = False) -> str:
    """Figure zoomable : zoom, déplacement des éléments (graphes de nœuds), exports SVG, PNG, PDF et texte Mermaid."""

    hint = t("Ctrl + molette ou double-clic pour zoomer, glisser le fond pour se déplacer")
    hint += t(", glisser un élément pour le déplacer.") if draggable else "."
    layout = f'<button type="button" data-x="layout">{t("Replacer les éléments")}</button>' if draggable else ""
    mmd = (
        f'<button type="button" data-x="mmd" title="{t("Texte Mermaid du graphique, à coller dans mermaid.live ou un fichier Markdown")}">Mermaid</button>'
        if mermaid
        else ""
    )
    source = f'<textarea class="mmd" hidden>{html.escape(mermaid, quote=False)}</textarea>' if mermaid else ""
    return (
        f'<figure data-zoomable data-name="{_e(name)}"{" data-drag" if draggable else ""}><div class="tools">'
        f'<button type="button" data-z="in">{t("Zoom avant")}</button>'
        f'<button type="button" data-z="out">{t("Zoom arrière")}</button>'
        f'<button type="button" data-z="fit">{t("Ajuster")}</button>'
        '<button type="button" data-z="reset">100 %</button>'
        '<span class="zl" aria-live="polite">100 %</span>'
        f"{layout}"
        f'<span class="grp"><span>{t("Exporter")}</span>'
        '<button type="button" data-x="svg">SVG</button>'
        '<button type="button" data-x="png">PNG</button>'
        '<button type="button" data-x="pdf">PDF</button>'
        f"{mmd}</span>"
        f'<span class="hint">{hint}</span>'
        f'</div><div class="board">{svg}</div><figcaption>{caption}</figcaption>{source}</figure>'
    )


def _e_caption(value: str) -> str:
    return html.escape(value, quote=False)


def _anchor(pr: PullRequest, path: str) -> str:
    return f"{pr.ref.url}/files#diff-{hashlib.sha256(path.encode('utf-8')).hexdigest()}"


def render_pr_page(pr: PullRequest, analysis: Analysis | None = None) -> str:
    analysis = analysis or analyze(pr)
    state = t("Fusionnée") if pr.merged else t("Brouillon") if pr.draft and pr.state == "open" else t(_STATE.get(pr.state, pr.state))
    additions = pr.additions or sum(item.file.additions for item in analysis.files)
    deletions = pr.deletions or sum(item.file.deletions for item in analysis.files)
    commits = len(pr.commits) or pr.commit_count
    title = f"PR {pr.ref.number} : {pr.title}"
    parts = [
        f'<!doctype html><html lang="{language()}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>{_e(title)}</title><style>{CSS}</style></head><body><main>",
        f"<section><h1>{_e(title)}</h1>",
        f'<p class="muted">{_e(pr.ref.owner)}/{_e(pr.ref.repo)}, branche <code>{_e(pr.head)}</code> vers <code>{_e(pr.base)}</code>, '
        f'{commits} commit(s), {len(analysis.files)} fichier(s) (<span class="add">+{additions}</span> <span class="del">−{deletions}</span>). '
        f'<a href="{_e(pr.ref.url)}" target="_blank" rel="noopener">{t("Ouvrir sur GitHub")}</a></p>',
        '<div class="meta muted">'
        f'<span><span class="badge">{_e(state)}</span></span>'
        f"<span>{t('Auteur : ')}{_e(pr.author or '?')}</span>"
        f"<span>{t('Ouverte le ')}{_e(_when(pr.created))}</span>"
        + (f"<span>{t('Fusionnée le ')}{_e(_when(pr.merged_at))}</span>" if pr.merged_at else "")
        + (f"<span>{t('Étiquettes : ')}{_e(', '.join(pr.labels))}</span>" if pr.labels else "")
        + (f"<span>{t('Relecteurs demandés : ')}{_e(', '.join(pr.reviewers))}</span>" if pr.reviewers else "")
        + "</div>",
        '<p class="muted">'
        + t(
            "Rapport produit automatiquement, sans IA, à partir des données GitHub : description, commits, fichiers, revues et commentaires. "
            "Les signaux sont des heuristiques sur les lignes ajoutées. Rien n'a été exécuté ni déployé."
        )
        + "</p></section>",
    ]
    if pr.body.strip():
        parts.append(f'<section><h2>{t("Description")}</h2><div class="body">{_prose(pr.body)}</div></section>')

    number = 1
    marker = 0

    def next_marker() -> str:
        nonlocal marker
        marker += 1
        return f"mk{marker}"

    def export_name(title: str) -> str:
        folded = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
        slug = re.sub(r"[^A-Za-z0-9]+", "_", folded).strip("_")[:50].strip("_") or "graphique"
        return f"PR_{pr.ref.number}_{slug}"

    def graph_figure(graph, legend: str) -> str:
        return _figure(
            pr_bpmn.graph_svg(graph, next_marker(), legend),
            _e_caption(graph.caption),
            export_name(graph.title),
            pr_mermaid.graph_text(graph),
            True,
        )

    def logigram_figure(graph) -> str:
        """Logigramme en deux vues : horizontale (par défaut, tient sur une page A4 paysage) ou verticale."""

        horizontal = _figure(
            pr_bpmn.graph_svg(graph, next_marker(), "logic"),
            _e_caption(graph.caption),
            export_name(graph.title),
            pr_mermaid.graph_text(graph, "LR"),
            True,
        )
        vertical = _figure(
            pr_bpmn.graph_svg(graph, next_marker(), "logic", vertical=True),
            _e_caption(graph.caption),
            export_name(graph.title) + "_vertical",
            pr_mermaid.graph_text(graph, "TD"),
            True,
        )
        return (
            '<div class="orient">'
            '<div class="tools orient-bar"><button type="button" data-orient="toggle" '
            f'data-to-vertical="{t("Passer en vue verticale")}" data-to-horizontal="{t("Passer en vue horizontale")}">'
            f'{t("Passer en vue verticale")}</button>'
            f'<span class="hint">{t("Vue horizontale : tient sur une page A4 en paysage à l\'impression.")}</span></div>'
            f'<div class="view" data-view="h">{horizontal}</div>'
            f'<div class="view" data-view="v" hidden>{vertical}</div>'
            "</div>"
        )

    def sequence_figure(sequence) -> str:
        return _figure(
            pr_bpmn.sequence_svg(sequence, next_marker()),
            _e_caption(sequence.caption),
            export_name(sequence.title),
            pr_mermaid.sequence_text(sequence),
        )

    behavior = analysis.behavior
    has_code = any(info.category in {"apex", "trigger", "flow"} for info in analysis.files)
    if behavior and behavior.overview:
        parts.append(f"<section><h2>{number}. {t("Vue d'ensemble des appels")}</h2>" + graph_figure(behavior.overview, "calls") + "</section>")
        number += 1
    elif has_code:
        if analysis.behavior_error:
            reason = t("L'analyse du code a échoué ({error}).", error=analysis.behavior_error)
        elif behavior is None:
            reason = t("Le contenu des classes et des flows n'a pas pu être lu depuis GitHub (droits ou fichiers trop gros).")
        else:
            reason = t("Aucun appel entre classes ou flows n'a été repéré dans les fichiers lus.")
        parts.append(
            f'<section><h2>{number}. {t("Vue d\'ensemble des appels")}</h2><p class="muted">{t("Non disponible : ")}{_e(reason)}</p></section>'
        )
        number += 1
    parts.append(
        f"<section><h2>{number}. {t("Répartition par type")}</h2>" + graph_figure(pr_graphs.types_graph(pr, analysis), "types") + "</section>"
    )
    number += 1
    if behavior and behavior.sequences:
        parts.append(f"<section><h2>{number}. {t("Séquencement des appels")}</h2>")
        for sequence in behavior.sequences:
            parts.append(f"<h3>{_e(sequence.title)}</h3>" + sequence_figure(sequence))
        parts.append("</section>")
        number += 1
    if behavior and behavior.logigrams:
        parts.append(f"<section><h2>{number}. {t("Logigrammes des méthodes principales")}</h2>")
        for graph in behavior.logigrams:
            parts.append(f"<h3>{_e(graph.title)}</h3>" + logigram_figure(graph))
        parts.append("</section>")
        number += 1
    if behavior and behavior.flows:
        parts.append(f"<section><h2>{number}. {t("BPMN des flows")}</h2>")
        for graph in behavior.flows:
            parts.append(f"<h3>{_e(graph.title)}</h3>" + graph_figure(graph, "flow"))
        parts.append("</section>")
        number += 1
    if behavior:
        notes = t(
            "Ces graphiques sont reconstruits depuis la structure du code (appels, conditions, boucles, requêtes, écritures), sans exécution ni IA : "
        )
        notes += t(
            "les libellés sont techniques, les appels dynamiques ou par interface ne sont pas suivis, et seule une sélection des méthodes est tracée."
        )
        if pr.content_failures:
            notes += " " + t("{count} fichier(s) n'ont pas pu être lus.", count=pr.content_failures)
        if behavior.unread:
            notes += " " + t("Non lus : {files}.", files=", ".join(behavior.unread[:5]))
        parts.append(f'<p class="muted">{_e(notes)}</p>')
    parts.append(
        f"<section><h2>{number}. {t("Répartition par dossier")}</h2>"
        + _figure(
            pr_diagrams.folders(analysis, next_marker()),
            t("Vert : lignes ajoutées. Rouge : lignes supprimées. Les barres sont à la même échelle."),
            export_name("Repartition par dossier"),
        )
        + "</section>"
    )
    number += 1
    if len(analysis.nodes) >= 2 and analysis.edges:
        graph = pr_graphs.dependency_graph(analysis)
        if sum(1 for item in analysis.files if item.is_node) > len(analysis.nodes):
            graph.caption += t(" Seules les 40 classes les plus modifiées sont représentées.")
        parts.append(f"<section><h2>{number}. {t("Dépendances entre classes Apex modifiées")}</h2>" + graph_figure(graph, "deps") + "</section>")
        number += 1
    parts.append(
        f"<section><h2>{number}. {t("Chronologie")}</h2>"
        + _figure(
            pr_diagrams.timeline(analysis, next_marker()),
            t("Ouverture, commits, revues, commentaires et fusion, dans l'ordre. Heure locale."),
            export_name(t("Chronologie")),
        )
        + "</section>"
    )
    number += 1

    parts.append(f"<section><h2>{number}. {t("Signaux automatiques")}</h2>")
    if analysis.signals:
        for signal in analysis.signals:
            parts.append(
                f'<div class="finding {signal.level}"><span class="tag">{t(_LEVELS[signal.level])}</span>'
                f"<h3>{_e(signal.title)}</h3><p>{_e(signal.detail)}</p></div>"
            )
    else:
        parts.append(f'<p class="muted">{t("Aucun signal détecté.")}</p>')
    parts.append(
        f'<p class="muted">{t("Ces signaux sont des repères, pas une revue de code : ils ne remplacent pas la lecture du diff.")}</p></section>'
    )
    number += 1

    parts.append(f"<section><h2>{number}. {t("Fichiers modifiés")}</h2><div class=\"tw\"><table>")
    parts.append(
        f'<tr><th>{t("Fichier")}</th><th>{t("Type")}</th><th>{t("Statut")}</th>'
        f'<th class="n">{t("Ajouts")}</th><th class="n">{t("Suppressions")}</th></tr>'
    )
    for info in analysis.files:
        shown = info.file.path + (f" (depuis {info.file.previous})" if info.file.previous else "")
        parts.append(
            f'<tr><td class="f"><a href="{_e(_anchor(pr, info.file.path))}" target="_blank" rel="noopener">{_e(shown)}</a></td>'
            f"<td>{_e(t(CATEGORY_LABELS[info.category]))}</td><td>{_e(t(_FILE_STATUS.get(info.file.status, info.file.status)))}</td>"
            f'<td class="n add">+{info.file.additions}</td><td class="n del">−{info.file.deletions}</td></tr>'
        )
    parts.append("</table></div></section>")
    number += 1

    reviews = [review for review in pr.reviews if review.body.strip() or review.state in {"APPROVED", "CHANGES_REQUESTED"}]
    if reviews or pr.comments:
        parts.append(f"<section><h2>{number}. {t("Revues et commentaires")}</h2>")
        names = {"APPROVED": t("approuvée"), "CHANGES_REQUESTED": t("modifications demandées"), "COMMENTED": t("commentaire"), "DISMISSED": t("rejetée")}
        for review in reviews:
            parts.append(
                f'<div class="comment"><span class="who">{_e(review.author)} · {_e(_when(review.date))} · {t("revue")} {_e(names.get(review.state, review.state.casefold()))}</span>'
                f'<div class="body">{_prose(review.body, 1500)}</div></div>'
            )
        for comment in pr.comments:
            where = f" · {_e(comment.path)}" + (f":{comment.line}" if comment.line else "") if comment.path else ""
            parts.append(
                f'<div class="comment"><span class="who">{_e(comment.author)} · {_e(_when(comment.date))}{where}</span>'
                f'<div class="body">{_prose(comment.body, 1500)}</div></div>'
            )
        parts.append("</section>")
    parts.append(f"</main><script>{_script()}</script></body></html>\n")
    return "".join(parts)
