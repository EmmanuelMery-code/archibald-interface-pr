# -*- coding: utf-8 -*-
"""Point d'entrée : ouvre l'écran « Création des diagrammes ».

Si configuration.json existe, l'écran le charge à l'ouverture. Chaque création
l'enregistre à nouveau. Les noms proposés sont
Interface_synthese.html et diagramme_BDD.html. Les spécifications OpenAPI
ne sont pas demandées : si elles sont absentes, la création continue sans elles.

Répertoires par défaut :

- C:\\Users\\emery\\Desktop\\mejdi\\sources\\brief
  Tous les fichiers Markdown du dossier.
- C:\\Users\\emery\\Desktop\\mejdi\\sources\\mappings
  Tous les classeurs Excel du dossier, dont structure.xlsx.
- C:\\Users\\emery\\Desktop\\mejdi\\sources\\openapi
  bmc-flux-apigw-v3.6.0.json, bmc-fluxPJ-apigw-v3.0.0.json,
  MHContext 2.2.0 (1).json.
- C:\\Users\\emery\\Desktop\\Dewey\\org\\test new version\\20261102\\retrieve\\force-app\\main\\default
  Métadonnées Salesforce : customMetadata, classes, objects, namedCredentials,
  externalCredentials, remoteSiteSettings, omniDataTransforms.

Le bouton « Créer les briefs et les structures » écrit un brief Markdown et un
classeur par squad. Il lit la section dd_object_squad du fichier de réglages et
les métadonnées Salesforce, sans IA.

Le bouton « Créer le classeur de la synthèse » écrit un classeur Excel qui reprend
ce qu'affiche la page : informations générales, dossiers et fichiers, guide, accès,
légendes, zones du graphique et registre (liens, documentation, APIHub, tickets,
référents, environnements). Les informations que le code ne contient pas sont
préremplies par les modèles du dossier modeles_synthese. Ce classeur se
modifie dans Excel ou avec « Gérer le fichier ». Quand il est indiqué, la création
de la page le lit et applique ses valeurs.

Dépendances : openpyxl.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from parcours_html.assemble import build_page
from parcours_html.brief import parse_briefs
from parcours_html.extract import load_evidence
from parcours_html.html_page import render_page
from parcours_html.locate import Sources
from parcours_html.model_graph import load_model
from parcours_html.model_page import render_model_page
from parcours_html.synthesis_book import (
    apply_to_brief,
    apply_to_diagram,
    parse,
    read_book,
    tables_from_page,
    write_book,
)
from parcours_html.synthesis_model import apply_models

ROOT = Path(r"C:\Users\emery\Desktop\mejdi")
DIR_BRIEF = ROOT / "sources" / "brief"
DIR_MAPPINGS = ROOT / "sources" / "mappings"
DIR_OPENAPI = ROOT / "sources" / "openapi"
DIR_ORG = Path(
    r"C:\Users\emery\Desktop\Dewey\org\test new version\20261102\retrieve\force-app\main\default"
)
DIR_OUTPUT = ROOT
OUTPUT_NAME = "Interface_synthese.html"
DIAGRAM_NAME = "diagramme_BDD.html"

DEFAULTS = {
    "brief": "",
    "mappings": "",
    "openapi": str(DIR_OPENAPI),
    "org": "",
    "settings": str(ROOT / "bdd.json"),
    "synthesis_book": "",
    "output": "",
    "filename": OUTPUT_NAME,
    "diagram": DIAGRAM_NAME,
}


@dataclass(frozen=True)
class Generated:
    page: Path | None
    page_error: str | None
    files_read: int
    diagram: Path | None
    diagram_error: str | None
    tabs: int
    objects: int
    synthesis: bool
    model: bool


def _failure(exc: BaseException) -> str:
    if isinstance(exc, SystemExit):
        if isinstance(exc.code, int) or exc.code is None:
            return "La création a été interrompue."
        return str(exc.code)
    return str(exc)


def _write_synthesis(sources: Sources) -> int:
    brief = parse_briefs(sources.brief)
    tables = None
    if sources.synthesis_book is not None:
        tables = read_book(sources.synthesis_book)
        apply_to_brief(brief, parse(tables))
    evidence = load_evidence(sources)
    page = build_page(brief, evidence)
    if tables is not None:
        apply_to_diagram(page.diagram, tables)
    html_text = render_page(page)
    missing = [
        code
        for interface in brief.interfaces()
        for code in interface.codes
        if code not in html_text
    ]
    if missing:
        raise SystemExit("Codes absents du HTML généré : " + ", ".join(missing))
    sources.output.write_text(html_text, encoding="utf-8")
    return len(page.files)


def export_synthesis_book(sources: Sources, target: Path) -> tuple[int, int]:
    """Écrit le classeur de la synthèse à partir des briefs et des métadonnées.

    Retourne le nombre d'interfaces et le nombre de lignes du graphique.
    """

    brief = parse_briefs(sources.brief)
    evidence = load_evidence(sources)
    page = build_page(brief, evidence)
    # Documentation, APIHub, tickets, référents, environnements, dossiers et accès : repris des modèles
    # du dossier modeles_synthese pour les interfaces et la squad qu'ils concernent.
    apply_models(page.brief)
    tables = tables_from_page(page)
    write_book(target, tables)
    return len(brief.interfaces()), len(tables.graph)


def _write_diagram(sources: Sources) -> tuple[int, int]:
    objects, tabs = load_model(sources)
    sources.diagram.write_text(render_model_page("BDD", objects, tabs), encoding="utf-8")
    return len(tabs), len(objects)


def generate(sources: Sources, *, synthesis: bool = True, model: bool = True) -> Generated:
    page: Path | None = None
    page_error: str | None = None
    files_read = 0
    if synthesis:
        try:
            files_read = _write_synthesis(sources)
            page = sources.output
        except (Exception, SystemExit) as exc:
            page_error = _failure(exc)
            files_read = 0

    diagram: Path | None = None
    diagram_error: str | None = None
    tabs = 0
    objects = 0
    if model:
        try:
            tabs, objects = _write_diagram(sources)
            diagram = sources.diagram
        except (Exception, SystemExit) as exc:
            diagram_error = _failure(exc)

    return Generated(
        page=page,
        page_error=page_error,
        files_read=files_read,
        diagram=diagram,
        diagram_error=diagram_error,
        tabs=tabs,
        objects=objects,
        synthesis=synthesis,
        model=model,
    )


def main() -> None:
    from parcours_html.ui import launch

    launch(DEFAULTS, generate, export_synthesis_book)


if __name__ == "__main__":
    main()
