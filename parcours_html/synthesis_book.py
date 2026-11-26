"""Classeur Excel de la synthèse d'interface.

Le classeur reprend ce qui est affiché sur la page Interface_synthese.html, en
quatre onglets :

- Classeur : textes et titres de la page, boutons d'en-tête, rubriques du guide, dossiers
  (avec leurs fichiers), accès MyAccess et points ouverts. Chaque ligne a un type (colonne
  Élément) ; les fichiers et notes suivent leur dossier, les droits suivent leur rubrique d'accès ;
- Légendes : traits, pastilles et repères de la légende ;
- Graphique : les zones du schéma et le texte de chacune ;
- Registre : groupes et interfaces, avec une adresse cliquable pour chaque code, la documentation,
  les fiches APIHub et tickets APIM, le référent et les environnements (format des cellules : cells.py).

Les informations sont des tableaux de texte. Le même contenu sert à l'écriture
du fichier Excel, à la lecture, à l'écran de gestion et à la création de la page.
Une rubrique sans information n'apparaît pas sur la page. Les colonnes ajoutées après
la première version du classeur sont facultatives : un ancien classeur reste lisible.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation

from parcours_html import cells as cell_formats
from parcours_html.assemble import Diagram, Page
from parcours_html.brief import AccessGroup, AccessRight, Brief, DocCard, DocFile, Group, Interface, LegendItem

SHEET_INFO = "Classeur"
SHEET_LEGEND = "Légendes"
SHEET_GRAPH = "Graphique"
SHEET_REGISTRY = "Registre"

INFO_HEADERS = ("Élément", "Valeur", "Complément", "Lien", "Détail")
LEGEND_HEADERS = ("Type", "Libellé", "Note", "Style")
GRAPH_HEADERS = ("Zone", "Élément", "Valeur", "Valeur calculée")
REGISTRY_HEADERS = (
    "Groupe",
    "Liens du groupe",
    "Code",
    "Lien du code",
    "Interface",
    "Type",
    "Sens",
    "Canal et authentification",
    "Déclencheur",
    "Composants Salesforce",
    "Statut",
    "Documentation",
    "APIHub",
    "Swagger",
    "Tickets APIM",
    "Référent",
    "Système final",
    "mhint : APIM",
    "mhint : environnement",
    "rec : APIM",
    "rec : environnement",
    "Squad",
)
# Colonne facultative qui rattache la ligne à une squad (registre, environnements et accès sont alors présentés par squad).
SQUAD_COLUMN = REGISTRY_HEADERS.index("Squad")
# Nombre de colonnes indispensables par onglet : les suivantes sont facultatives (classeurs des versions précédentes).
REQUIRED_COLUMNS = {SHEET_INFO: 4, SHEET_LEGEND: 4, SHEET_GRAPH: 4, SHEET_REGISTRY: 11}

PAGE_FIELDS = (
    ("Surtitre", "eyebrow"),
    ("Titre", "title"),
    ("Introduction", "intro"),
    ("Titre du schéma", "schema_heading"),
    ("Titre du guide", "guide_heading"),
    ("Introduction du guide", "guide_intro"),
    ("Titre de la section des dossiers", "docs_heading"),
    ("Titre du registre", "registry_heading"),
    ("Note du registre", "registry_note"),
    ("Titre des environnements", "env_heading"),
    ("Note des environnements", "env_note"),
    ("Titre des accès", "access_heading"),
    ("Note des accès", "access_note"),
    ("Titre des points ouverts", "open_heading"),
)
# Titres qui gardent leur valeur par défaut quand la cellule est vide ; les autres textes (introduction, notes) se vident.
HEADING_FIELDS = (
    "eyebrow",
    "title",
    "docs_heading",
    "registry_heading",
    "open_heading",
    "schema_heading",
    "guide_heading",
    "env_heading",
    "access_heading",
)
TEXT_FIELDS = ("intro", "guide_intro", "registry_note", "env_note", "access_note")
DOC_LABEL = "Dossier"
FILE_LABEL = "Fichier"
NOTE_LABEL = "Note de dossier"
HEADER_LABEL = "Bouton d'en-tête"
GUIDE_LABEL = "Rubrique du guide"
ACCESS_GROUP_LABEL = "Rubrique d'accès"
RIGHT_LABEL = "Droit d'accès"
POINT_LABEL = "Point ouvert"
PENDING_VALUES = {"en attente", "attente", "oui"}

LINE_STYLES = {"w": "plein", "w-redir": "tirets", "w-etl": "épais", "w-fut": "pointillés"}
PILL_STYLES = {"a-adfs": "bleu", "a-ciam": "orange", "a-oth": "vert"}
TYPE_NAMES = {"line": "Trait", "pill": "Pastille", "mark": "Repère"}
DIRECTIONS = ("sortante", "entrante", "dépôt", "consultation")
STATUSES = ("en place", "à venir", "à confirmer")

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
MAX_LINK = 2000
NO_VALUES = {"non", "no", "faux", "false", "0", "masqué", "masque", "caché", "cache"}


@dataclass
class Tables:
    """Contenu du classeur : une liste de lignes de texte par onglet."""

    info: list[list[str]] = field(default_factory=list)
    legend: list[list[str]] = field(default_factory=list)
    graph: list[list[str]] = field(default_factory=list)
    registry: list[list[str]] = field(default_factory=list)


SHEETS = (
    (SHEET_INFO, INFO_HEADERS, "info"),
    (SHEET_LEGEND, LEGEND_HEADERS, "legend"),
    (SHEET_GRAPH, GRAPH_HEADERS, "graph"),
    (SHEET_REGISTRY, REGISTRY_HEADERS, "registry"),
)


@dataclass
class Parsed:
    fields: dict[str, str]
    docs: list[DocCard]
    points: list[str]
    legend: list[LegendItem]
    groups: list[Group]
    header_links: list[DocCard] = field(default_factory=list)
    guide: list[tuple[str, str]] = field(default_factory=list)
    access: list[AccessGroup] = field(default_factory=list)
    squad_fields: dict[str, dict[str, str]] = field(default_factory=dict)


# Textes qui peuvent aussi être donnés par squad (colonne Complément de la ligne).
SQUAD_FIELDS = ("registry_note", "env_note", "access_note")


# ---------------------------------------------------------------------------
# Texte
# ---------------------------------------------------------------------------


def _one(value: str) -> str:
    return " ".join(value.split())


def _lines(value: str) -> list[str]:
    return [_one(line) for line in value.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]


def _norm(value: str) -> str:
    return "\n".join(_lines(value))


def _cell(row: list[str], index: int) -> str:
    return row[index] if index < len(row) else ""


def _url(value: str, where: str) -> str:
    text = "%20".join(value.split())
    if not text:
        return ""
    if not URL_RE.fullmatch(text):
        raise ValueError(f"{where} : l'adresse « {text} » doit commencer par http:// ou https:// et ne pas contenir d'espace.")
    return text


# ---------------------------------------------------------------------------
# De la page vers les tableaux
# ---------------------------------------------------------------------------


def tables_from_page(page: Page) -> Tables:
    brief = page.brief
    info = [[label, getattr(brief, attr), "", "", ""] for label, attr in PAGE_FIELDS]
    for label, attr in PAGE_FIELDS:
        if attr in SQUAD_FIELDS:
            info.extend(
                [label, notes[attr], squad, "", ""]
                for squad, notes in brief.squad_notes.items()
                if notes.get(attr)
            )
    info.extend([HEADER_LABEL, card.title, card.subtitle, card.href, ""] for card in brief.header_links)
    info.extend([GUIDE_LABEL, term, text, "", ""] for term, text in brief.guide)
    for card in brief.docs:
        info.append([DOC_LABEL, card.title, card.subtitle, card.href, "en attente" if card.pending else ""])
        info.extend([FILE_LABEL, file.title, file.kind, file.href, ""] for file in card.files)
        info.extend([NOTE_LABEL, note, "", "", ""] for note in card.notes)
    for group in brief.access:
        info.append([ACCESS_GROUP_LABEL, group.title, group.squad, "", ""])
        info.extend([RIGHT_LABEL, right.name, right.usage, "", right.scope] for right in group.rights)
    info.extend([POINT_LABEL, point, "", "", ""] for point in brief.open_points)
    legend = [
        [
            TYPE_NAMES.get(item.kind, "Pastille"),
            item.label,
            item.note,
            "" if item.kind == "mark" else (LINE_STYLES if item.kind == "line" else PILL_STYLES).get(item.css, item.css),
        ]
        for item in brief.legend
    ]
    return Tables(info=info, legend=legend, graph=graph_rows(page.diagram), registry=_registry_rows(brief))


def _registry_rows(brief: Brief) -> list[list[str]]:
    rows: list[list[str]] = []
    for group in brief.groups:
        links = "\n".join(f"{label} | {href}" for label, href in group.links)
        if not group.interfaces:
            empty = [group.title, links] + [""] * (len(REGISTRY_HEADERS) - 2)
            empty[SQUAD_COLUMN] = group.squad
            rows.append(empty)
        for position, interface in enumerate(group.interfaces):
            rows.append(
                [
                    group.title,
                    links if position == 0 else "",
                    "\n".join(interface.codes),
                    _code_links_text(interface),
                    interface.name,
                    interface.kind,
                    interface.direction,
                    interface.channel,
                    interface.trigger,
                    interface.components,
                    interface.status,
                    interface.docs,
                    interface.apihub,
                    interface.swagger,
                    interface.tickets,
                    interface.referent,
                    interface.system,
                    interface.mhint_apim,
                    interface.mhint_env,
                    interface.rec_apim,
                    interface.rec_env,
                    group.squad,
                ]
            )
    return rows


def _code_links_text(interface: Interface) -> str:
    found = [(code, interface.code_links[code]) for code in interface.codes if interface.code_links.get(code)]
    if len(interface.codes) == 1 and found:
        return found[0][1]
    return "\n".join(f"{code} {href}" for code, href in found)


# ---------------------------------------------------------------------------
# Lecture des tableaux
# ---------------------------------------------------------------------------


def parse(tables: Tables) -> Parsed:
    """Contrôle les tableaux et en tire ce qui sert à la page. Lève ValueError."""

    fields: dict[str, str] = {}
    docs: list[DocCard] = []
    points: list[str] = []
    header_links: list[DocCard] = []
    guide: list[tuple[str, str]] = []
    access: list[AccessGroup] = []
    squad_fields: dict[str, dict[str, str]] = {}
    by_label = {label.casefold(): attr for label, attr in PAGE_FIELDS}
    for number, row in enumerate(tables.info, start=2):
        element = _one(_cell(row, 0))
        if not element and not any(cell.strip() for cell in row):
            continue
        where = f"{SHEET_INFO}, ligne {number}"
        folded = element.casefold()
        if folded in by_label:
            attr, squad = by_label[folded], _one(_cell(row, 2))
            if attr in SQUAD_FIELDS and squad:
                squad_fields.setdefault(squad, {})[attr] = _one(_cell(row, 1))
            else:
                fields[attr] = _one(_cell(row, 1))
        elif folded == HEADER_LABEL.casefold():
            href = _url(_cell(row, 3), where)
            title = _one(_cell(row, 1))
            if not title and not href:
                continue
            if not title or not href:
                raise ValueError(f"{where} : un bouton d'en-tête a un titre et un lien.")
            header_links.append(DocCard(title=title, subtitle=_one(_cell(row, 2)), href=href))
        elif folded == GUIDE_LABEL.casefold():
            term, text = _one(_cell(row, 1)), _norm(_cell(row, 2))
            if term or text:
                if not term:
                    raise ValueError(f"{where} : la rubrique du guide « {text[:40]} » n'a pas de titre (colonne Valeur).")
                guide.append((term, text))
        elif folded == DOC_LABEL.casefold():
            href = _url(_cell(row, 3), where)
            title = _one(_cell(row, 1))
            if not title and not href:
                continue
            if not href:
                raise ValueError(f"{where} : le lien du dossier « {title} » est obligatoire.")
            pending = _one(_cell(row, 4)).casefold() in PENDING_VALUES
            docs.append(DocCard(title=title, subtitle=_one(_cell(row, 2)), href=href, pending=pending))
        elif folded == FILE_LABEL.casefold():
            title = _one(_cell(row, 1))
            href = _url(_cell(row, 3), where)
            if not title and not href:
                continue
            if not docs:
                raise ValueError(f"{where} : un fichier se place sous la ligne de son dossier.")
            if not title or not href:
                raise ValueError(f"{where} : un fichier a un titre et un lien.")
            docs[-1].files.append(DocFile(title=title, kind=_one(_cell(row, 2)), href=href))
        elif folded == NOTE_LABEL.casefold():
            text = _one(_cell(row, 1))
            if text:
                if not docs:
                    raise ValueError(f"{where} : une note de dossier se place sous la ligne de son dossier.")
                docs[-1].notes.append(text)
        elif folded == ACCESS_GROUP_LABEL.casefold():
            access.append(AccessGroup(title=_one(_cell(row, 1)), squad=_one(_cell(row, 2))))
        elif folded == RIGHT_LABEL.casefold():
            name = _one(_cell(row, 1))
            if name:
                if not access:
                    access.append(AccessGroup(title=""))
                access[-1].rights.append(AccessRight(name=name, usage=_one(_cell(row, 2)), scope=_one(_cell(row, 4))))
        elif folded == POINT_LABEL.casefold():
            text = _one(_cell(row, 1))
            if text:
                points.append(text)
        else:
            known = ", ".join(
                [label for label, _attr in PAGE_FIELDS]
                + [HEADER_LABEL, GUIDE_LABEL, DOC_LABEL, FILE_LABEL, NOTE_LABEL, ACCESS_GROUP_LABEL, RIGHT_LABEL, POINT_LABEL]
            )
            raise ValueError(f"{where} : élément « {element} » inconnu. Éléments permis : {known}.")
    return Parsed(
        fields,
        docs,
        points,
        _parse_legend(tables.legend),
        _parse_registry(tables.registry),
        header_links=header_links,
        guide=guide,
        access=access,
        squad_fields=squad_fields,
    )


def _parse_legend(rows: list[list[str]]) -> list[LegendItem]:
    types = {"trait": "line", "ligne": "line", "pastille": "pill", "repère": "mark", "repere": "mark"}
    line_by_name = {name.casefold(): css for css, name in LINE_STYLES.items()}
    pill_by_name = {name.casefold(): css for css, name in PILL_STYLES.items()}
    items: list[LegendItem] = []
    for number, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        where = f"{SHEET_LEGEND}, ligne {number}"
        kind = types.get(_one(_cell(row, 0)).casefold())
        if kind is None:
            raise ValueError(f"{where} : le type doit être Trait, Pastille ou Repère.")
        label = _one(_cell(row, 1))
        if not label:
            raise ValueError(f"{where} : le libellé est obligatoire.")
        if kind == "mark":
            items.append(LegendItem("mark", "", label, _one(_cell(row, 2))))
            continue
        names, default = (line_by_name, "w") if kind == "line" else (pill_by_name, "a-oth")
        style = _one(_cell(row, 3)).casefold()
        if not style:
            css = default
        elif style in names:
            css = names[style]
        elif style in (LINE_STYLES if kind == "line" else PILL_STYLES):
            css = style
        else:
            allowed = ", ".join((LINE_STYLES if kind == "line" else PILL_STYLES).values())
            raise ValueError(f"{where} : style « {_cell(row, 3).strip()} » inconnu. Styles permis : {allowed}.")
        note = "" if kind == "line" else _one(_cell(row, 2))
        items.append(LegendItem(kind, css, label, note))
    return items


def _parse_group_links(text: str, where: str) -> list[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    for line in _lines(text):
        label, separator, address = line.rpartition("|")
        if not separator:
            label, address = "", line
        href = _url(address, where)
        if href:
            links.append((_one(label) or "lien ↗", href))
    return links


def _parse_codes(text: str) -> list[str]:
    return list(dict.fromkeys(token for token in re.split(r"[\s,;]+", text.strip()) if token))


def _parse_code_links(text: str, codes: list[str], where: str) -> dict[str, str]:
    links: dict[str, str] = {}
    for position, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) == 2 and not URL_RE.match(parts[0]):
            code, address = parts[0], parts[1]
            if code not in codes:
                raise ValueError(
                    f"{where} : « {line} » doit être une adresse http:// ou https://, "
                    "ou « CODE adresse » avec un code de la colonne Code."
                )
        elif len(codes) == 1:
            code, address = codes[0], line
        elif position < len(codes):
            code, address = codes[position], line
        else:
            raise ValueError(f"{where} : une adresse n'est associée à aucun code. Écrivez « CODE adresse » sur chaque ligne.")
        href = _url(address, where)
        if href:
            links[code] = href
    return links


def _parse_registry(rows: list[list[str]]) -> list[Group]:
    groups: list[Group] = []
    current: Group | None = None
    index = 0
    for number, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        where = f"{SHEET_REGISTRY}, ligne {number}"
        title = _one(_cell(row, 0))
        squad = _one(_cell(row, SQUAD_COLUMN))
        if current is None or (title and current.title != title) or (squad and current.squad != squad):
            current = Group(title=title, links=[], squad=squad or (current.squad if current else ""))
            groups.append(current)
        for link in _parse_group_links(_cell(row, 1), where):
            if link not in current.links:
                current.links.append(link)
        codes = _parse_codes(_cell(row, 2))
        # Le canal peut porter des lignes complémentaires (par exemple « **Deux systèmes en aval** ») : elles sont conservées.
        values = [(_norm if position == 7 else _one)(_cell(row, position)) for position in range(4, 11)]
        extras = [_norm(_cell(row, position)) for position in range(11, SQUAD_COLUMN)]
        if not codes and not any(values) and not any(extras):
            if _cell(row, 3).strip():
                raise ValueError(f"{where} : une adresse est indiquée sans code.")
            continue
        name, kind, direction, channel, trigger, components, status = values
        if direction.casefold() not in {"", *DIRECTIONS}:
            raise ValueError(f"{where} : le sens doit être {', '.join(DIRECTIONS)}.")
        docs, apihub, swagger, tickets, referent, system, mhint_apim, mhint_env, rec_apim, rec_env = extras
        cell_formats.parse_links(docs, f"{where}, colonne Documentation")
        cell_formats.parse_apihub(apihub, f"{where}, colonne APIHub")
        if swagger:
            swagger = _url(swagger, f"{where}, colonne Swagger")
        cell_formats.parse_tickets(tickets, f"{where}, colonne Tickets APIM")
        for header, value in (
            ("mhint : APIM", mhint_apim),
            ("mhint : environnement", mhint_env),
            ("rec : APIM", rec_apim),
            ("rec : environnement", rec_env),
        ):
            cell_formats.parse_env(value, f"{where}, colonne {header}")
        current.interfaces.append(
            Interface(
                index=index,
                codes=codes,
                name=name,
                kind=kind,
                direction=direction.casefold(),
                channel=channel,
                trigger=trigger,
                components=components,
                status=status,
                group_title=current.title,
                code_links=_parse_code_links(_cell(row, 3), codes, where),
                docs=docs,
                apihub=apihub,
                swagger=swagger,
                tickets=tickets,
                referent=referent,
                system=system,
                mhint_apim=mhint_apim,
                mhint_env=mhint_env,
                rec_apim=rec_apim,
                rec_env=rec_env,
            )
        )
        index += 1
    if not groups:
        raise ValueError(f"{SHEET_REGISTRY} : aucune ligne.")
    return groups


# ---------------------------------------------------------------------------
# Application à la page
# ---------------------------------------------------------------------------


def apply_to_brief(brief: Brief, parsed: Parsed) -> None:
    """Remplace le texte, la légende et le registre du brief par ceux du classeur."""

    for attr in HEADING_FIELDS:
        value = parsed.fields.get(attr, "")
        if value:
            setattr(brief, attr, value)
    for attr in TEXT_FIELDS:
        if attr in parsed.fields:
            setattr(brief, attr, parsed.fields[attr])
    brief.docs = parsed.docs
    brief.header_links = parsed.header_links
    brief.guide = parsed.guide
    brief.access = parsed.access
    brief.open_points = parsed.points
    if parsed.legend:
        brief.legend = parsed.legend
        brief.legend_explicit = True
    brief.groups = parsed.groups
    brief.squad_notes = parsed.squad_fields


def apply_to_diagram(diagram: Diagram, tables: Tables) -> None:
    """Applique les valeurs du graphique que l'utilisateur a changées.

    Une ligne dont la valeur est identique à la valeur calculée est laissée au
    calcul automatique. Une zone qui n'existe plus est ignorée.
    """

    specs = {(spec.zone.casefold(), spec.element.casefold()): spec for spec in _graph_specs(diagram)}
    for row in tables.graph:
        zone, element = _one(_cell(row, 0)), _one(_cell(row, 1))
        if not zone or not element:
            continue
        value, computed = _cell(row, 2), _cell(row, 3)
        if _norm(value) == _norm(computed):
            continue
        spec = specs.get((zone.casefold(), element.casefold()))
        if spec is not None:
            spec.set(value)


# ---------------------------------------------------------------------------
# Zones du graphique
# ---------------------------------------------------------------------------


@dataclass
class _Spec:
    zone: str
    element: str
    get: Callable[[], str]
    set: Callable[[str], None]


def graph_rows(diagram: Diagram) -> list[list[str]]:
    return [[spec.zone, spec.element, spec.get(), spec.get()] for spec in _graph_specs(diagram)]


def _graph_specs(diagram: Diagram) -> list[_Spec]:
    specs: list[_Spec] = []

    def text(zone: str, element: str, owner: object, attr: str) -> None:
        specs.append(_Spec(zone, element, lambda: getattr(owner, attr), lambda value: setattr(owner, attr, _one(value))))

    def lines(zone: str, element: str, owner: object, attr: str) -> None:
        specs.append(
            _Spec(zone, element, lambda: "\n".join(getattr(owner, attr)), lambda value: setattr(owner, attr, _lines(value)))
        )

    def label(zone: str, element: str, key: str) -> None:
        specs.append(
            _Spec(zone, element, lambda: diagram.auth_labels.get(key, ""), lambda value: diagram.auth_labels.__setitem__(key, _one(value)))
        )

    def link(zone: str, owner: object, attr: str = "href") -> None:
        specs.append(
            _Spec(
                zone,
                "Lien",
                lambda: getattr(owner, attr),
                lambda value: setattr(owner, attr, "".join(value.split()) if URL_RE.fullmatch("".join(value.split())) else ""),
            )
        )

    def shown(zone: str, hide: Callable[[], None]) -> None:
        specs.append(_Spec(zone, "Affiché", lambda: "oui", lambda value: hide() if _one(value).casefold() in NO_VALUES else None))

    for zone, box in (("Collaborateurs", diagram.users), ("ADFS", diagram.adfs), ("CIAM", diagram.ciam)):
        text(zone, "Titre", box, "title")
        lines(zone, "Lignes", box, "lines")
        if box is not diagram.users:
            link(zone, box)
    zone = "Flèches d'authentification"
    for element, key in (
        ("Connexion", "login"),
        ("SSO", "sso"),
        ("Complément du SSO", "sso_sub"),
        ("Jeton technique", "ciam"),
        ("Validation des jetons", "validation"),
        ("Utilisation", "uses"),
    ):
        label(zone, element, key)
    text("Salesforce", "Titre", diagram, "sf_title")
    text("Salesforce", "Sous-titre", diagram, "sf_subtitle")
    text("APIM", "Titre", diagram, "apim_title")
    text("APIM", "Sous-titre", diagram, "apim_subtitle")
    link("APIM", diagram, "apim_href")

    for module in diagram.modules:
        zone = f"Flux : {module.key}"
        shown(zone, lambda module=module: _discard(diagram.modules, module))
        text(zone, "Titre", module, "title")
        text(zone, "Sous-titre", module, "subtitle")
        link(zone, module)
        if module.target is not None:
            target = module.target
            text(zone, "Cible : titre", target, "title")
            specs.append(
                _Spec(
                    zone,
                    "Cible : texte",
                    lambda target=target: target.lines[0] if target.lines else "",
                    lambda value, target=target: setattr(target, "lines", [_one(value), *target.lines[1:]] if _one(value) else []),
                )
            )
            specs.append(
                _Spec(
                    zone,
                    "Cible : lien",
                    lambda target=target: target.href,
                    lambda value, target=target: setattr(
                        target, "href", "".join(value.split()) if URL_RE.fullmatch("".join(value.split())) else ""
                    ),
                )
            )
        if module.role == "flow":
            lines(zone, "Pastilles", module, "chips")
            text(zone, "Légende APIM", module, "caption")
        if "future" in module.wires:
            text(zone, "Note à venir", module, "future_note")

    if diagram.url_items:
        zone = "Débranchements URL"
        shown(zone, lambda: setattr(diagram, "url_items", []))
        text(zone, "Sous-titre", diagram, "url_subtitle")
        lines(zone, "Éléments", diagram, "url_items")
        link(zone, diagram, "url_href")

    if diagram.etl is not None:
        band = diagram.etl
        zone = "ETL"
        shown(zone, lambda: setattr(diagram, "etl", None))
        text(zone, "Titre", band, "title")
        lines(zone, "Lignes", band, "lines")
        text(zone, "Transport : titre", band, "transport_title")
        lines(zone, "Transport : lignes", band, "transport_lines")
        text(zone, "Extraction : libellé", band, "bulk_label")
        link(zone, band)
        for consumer in band.consumers:
            zone = f"ETL : {consumer.key}"
            text(zone, "Titre", consumer, "title")
            link(zone, consumer)
            lines(zone, "Lignes", consumer, "lines")
            text(zone, "Libellé de la flèche", consumer, "arrow_label")

    if diagram.get_hook:
        lines("Appel unitaire OWEN", "Lignes", diagram, "get_hook_lines")
    return specs


def _discard(items: list, item: object) -> None:
    if item in items:
        items.remove(item)


# ---------------------------------------------------------------------------
# Fichier Excel
# ---------------------------------------------------------------------------

_HEAD_FILL = PatternFill("solid", fgColor="1F3A56")
_HEAD_FONT = Font(bold=True, color="FFFFFF")
_LINK_FONT = Font(color="0563C1", underline="single")
_GREY_FONT = Font(color="808080")
_TOP = Alignment(vertical="top", wrap_text=True)

_WIDTHS = {
    SHEET_INFO: (34, 70, 56, 60, 40),
    SHEET_LEGEND: (14, 34, 60, 14),
    SHEET_GRAPH: (30, 26, 60, 60),
    SHEET_REGISTRY: (24, 40, 18, 50, 40, 14, 12, 50, 40, 50, 14, 50, 50, 50, 44, 34, 24, 16, 50, 16, 50, 22),
}

_NOTES = {
    (SHEET_INFO, "Élément"): (
        "Type de la ligne : Surtitre, Titre, Introduction, titres et notes des sections, Bouton d'en-tête, "
        "Rubrique du guide, Dossier, Fichier, Note de dossier, Rubrique d'accès, Droit d'accès, Point ouvert. "
        "Un fichier ou une note de dossier se place sous la ligne de son dossier ; un droit d'accès sous sa rubrique."
    ),
    (SHEET_INFO, "Valeur"): (
        "Le texte, ou le titre. Les notes et le guide acceptent `code`, **gras**, [libellé](adresse) et [[NA]] "
        "ou [[à compléter]] pour une pastille."
    ),
    (SHEET_INFO, "Complément"): (
        "Bouton ou dossier : sous-titre. Fichier : type (Word, Excel, JSON, RAR). Rubrique du guide : le texte ; "
        "une ligne commençant par « - » devient une puce. Droit d'accès : l'usage. "
        "Rubrique d'accès, Note du registre / des environnements / des accès : la squad concernée (facultatif)."
    ),
    (SHEET_INFO, "Lien"): (
        "Adresse (http:// ou https://) du bouton, du dossier ou du fichier. "
        "Elle rend l'élément cliquable sur la page."
    ),
    (SHEET_INFO, "Détail"): (
        "Dossier : écrire « en attente » pour l'afficher en violet pointillé (pas encore démarré). "
        "Droit d'accès : les interfaces concernées."
    ),
    (SHEET_LEGEND, "Type"): "Trait, Pastille, ou Repère (un signe comme ↗ avec son explication, dans Libellé et Note).",
    (SHEET_LEGEND, "Style"): "Trait : plein, tirets, épais, pointillés. Pastille : bleu, orange, vert. Repère : vide.",
    (SHEET_REGISTRY, "Documentation"): (
        "Une ligne par lien : libellé | adresse. La première ligne est le document (CI, DT…), "
        "les suivantes (par exemple « dossier ») sont des liens secondaires."
    ),
    (SHEET_REGISTRY, "APIHub"): "chemin | adresse de la fiche APIHub, ou un texte seul : non concerné, à définir.",
    (SHEET_REGISTRY, "Swagger"): "Adresse du swagger déposé sur SharePoint.",
    (SHEET_REGISTRY, "Tickets APIM"): (
        "Une ligne par ticket : « SAPI-3483 conso ADFS | adresse ». Le premier mot est le ticket, le reste son usage."
    ),
    (SHEET_REGISTRY, "Référent"): "Le nom, puis l'adresse e-mail sur la ligne suivante (Alt+Entrée).",
    (SHEET_REGISTRY, "Système final"): "Le système en face. Une deuxième ligne donne un complément (par exemple « → Joachim, GED »).",
    (SHEET_REGISTRY, "mhint : environnement"): (
        "Première ligne : l'environnement du système final (integ, recf, prod, NA, à compléter). "
        "Lignes suivantes : « libellé | adresse » pour un lien, ou « Système | environnement | libellé | adresse » "
        "quand plusieurs systèmes sont en aval."
    ),
    (SHEET_REGISTRY, "mhint : APIM"): "Couloir APIM appelé depuis mhint (int, tst, recf, NA, à compléter).",
    (SHEET_REGISTRY, "rec : APIM"): "Couloir APIM appelé depuis rec (int, tst, recf, NA, à compléter).",
    (SHEET_REGISTRY, "rec : environnement"): "Même format que « mhint : environnement », pour rec.",
    (SHEET_GRAPH, "Valeur"): (
        "Modifiez cette colonne. La colonne « Valeur calculée » sert de repère : seule une valeur "
        "différente est appliquée au schéma. Pour une liste, une valeur par ligne (Alt+Entrée). "
        "La ligne « Affiché » accepte oui ou non."
    ),
    (SHEET_REGISTRY, "Squad"): (
        "Facultatif. Squad propriétaire de la ligne : le registre, les environnements et les accès MyAccess sont alors "
        "présentés par squad. Vide : même squad que la ligne précédente."
    ),
    (SHEET_REGISTRY, "Liens du groupe"): "Un lien par ligne : libellé | adresse. À renseigner sur la première ligne du groupe.",
    (SHEET_REGISTRY, "Code"): "Un code par ligne (Alt+Entrée) quand l'interface en porte plusieurs.",
    (SHEET_REGISTRY, "Lien du code"): (
        "Adresse cliquable du code (http:// ou https://). Avec plusieurs codes, écrivez une ligne « CODE adresse » par code. "
        "Avec un seul code, vous pouvez aussi poser un lien Excel (Ctrl+K) sur la cellule du code."
    ),
}


def write_book(path: Path, tables: Tables) -> None:
    parse(tables)
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, headers, attr in SHEETS:
        rows = getattr(tables, attr)
        sheet = workbook.create_sheet(name)
        sheet.append(list(headers))
        for column, header in enumerate(headers, start=1):
            head = sheet.cell(row=1, column=column)
            head.font, head.fill, head.alignment = _HEAD_FONT, _HEAD_FILL, Alignment(vertical="center")
            sheet.column_dimensions[get_column_letter(column)].width = _WIDTHS[name][column - 1]
            note = _NOTES.get((name, header))
            if note:
                head.comment = Comment(note, "Synthèse", width=340, height=max(140, 24 * (len(note) // 38 + 2)))
        for row in rows:
            sheet.append([_excel(_cell(row, column)) for column in range(len(headers))])
        for line in sheet.iter_rows(min_row=2):
            for cell in line:
                cell.alignment = _TOP
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(2, len(rows) + 1)}"
    _style_info(workbook[SHEET_INFO], tables.info)
    _style_legend(workbook[SHEET_LEGEND], len(tables.legend))
    _style_graph(workbook[SHEET_GRAPH], tables.graph)
    _style_registry(workbook[SHEET_REGISTRY], tables.registry)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def _excel(value: str) -> str:
    cleaned = ILLEGAL_CHARACTERS_RE.sub("", value)
    return " " + cleaned if cleaned[:1] in ("=", "+", "-", "@") else cleaned


def _link(cell, url: str) -> None:
    if URL_RE.fullmatch(url) and len(url) <= MAX_LINK:
        cell.hyperlink = url
        cell.font = _LINK_FONT


def _choices(sheet, column: str, values: tuple[str, ...], last: int, strict: bool = False) -> None:
    check = DataValidation(
        type="list",
        formula1='"' + ",".join(values) + '"',
        allow_blank=True,
        showErrorMessage=True,
        errorStyle="stop" if strict else "warning",
    )
    sheet.add_data_validation(check)
    check.add(f"{column}2:{column}{last}")


LINK_ROWS = {label.casefold() for label in (DOC_LABEL, FILE_LABEL, HEADER_LABEL)}


def _style_info(sheet, rows: list[list[str]]) -> None:
    for number, row in enumerate(rows, start=2):
        if _one(_cell(row, 0)).casefold() in LINK_ROWS:
            _link(sheet.cell(row=number, column=4), _cell(row, 3).strip())


def _style_legend(sheet, count: int) -> None:
    last = max(200, count + 100)
    _choices(sheet, "A", tuple(TYPE_NAMES.values()), last)
    _choices(sheet, "D", (*LINE_STYLES.values(), *PILL_STYLES.values()), last)


def _style_graph(sheet, rows: list[list[str]]) -> None:
    check = DataValidation(type="list", formula1='"oui,non"', allow_blank=True, showErrorMessage=True, errorStyle="stop")
    sheet.add_data_validation(check)
    for number, row in enumerate(rows, start=2):
        sheet.cell(row=number, column=4).font = _GREY_FONT
        sheet.cell(row=number, column=1).font = Font(bold=True)
        if _one(_cell(row, 1)) == "Affiché":
            check.add(f"C{number}")


def _style_registry(sheet, rows: list[list[str]]) -> None:
    last = max(500, len(rows) + 200)
    _choices(sheet, "G", DIRECTIONS, last)
    _choices(sheet, "K", STATUSES, last)
    for number, row in enumerate(rows, start=2):
        codes = _parse_codes(_cell(row, 2))
        address = _cell(row, 3).strip()
        if len(codes) == 1 and URL_RE.fullmatch(address):
            _link(sheet.cell(row=number, column=3), address)
        if not codes and not _cell(row, 4).strip():
            sheet.cell(row=number, column=1).font = Font(bold=True)


def read_book(path: Path) -> Tables:
    """Lit le classeur. Lève FileNotFoundError, OSError ou ValueError."""

    if not path.is_file():
        raise FileNotFoundError(f"Classeur de la synthèse : fichier introuvable ({path}).")
    try:
        workbook = load_workbook(path, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, InvalidFileException) as exc:
        raise ValueError(f"Classeur de la synthèse : le fichier n'est pas un classeur Excel lisible ({path.name}).") from exc
    try:
        found = {name.casefold(): name for name in workbook.sheetnames}
        tables = Tables()
        for name, headers, attr in SHEETS:
            real = found.get(name.casefold())
            if real is None:
                raise ValueError(f"Classeur de la synthèse : l'onglet « {name} » est absent.")
            setattr(tables, attr, _read_sheet(workbook[real], name, headers))
        return tables
    finally:
        workbook.close()


def _read_sheet(sheet, name: str, headers: tuple[str, ...]) -> list[list[str]]:
    first = [_text(cell.value) for cell in next(sheet.iter_rows(min_row=1, max_row=1), ())]
    position = {value.casefold(): index for index, value in enumerate(first) if value}
    required = headers[: REQUIRED_COLUMNS.get(name, len(headers))]
    missing = [header for header in required if header.casefold() not in position]
    if missing:
        raise ValueError(f"Onglet « {name} » : colonne absente ({', '.join(missing)}).")
    rows: list[list[str]] = []
    for line in sheet.iter_rows(min_row=2):
        cells = [
            line[position[header.casefold()]]
            if header.casefold() in position and position[header.casefold()] < len(line)
            else None
            for header in headers
        ]
        values = [_text(cell.value) if cell is not None else "" for cell in cells]
        if not any(value.strip() for value in values):
            continue
        _fold_hyperlink(name, headers, cells, values)
        rows.append(values)
    return rows


def _fold_hyperlink(name: str, headers: tuple[str, ...], cells: list, values: list[str]) -> None:
    """Reprend le lien posé avec Ctrl+K lorsque la cellule d'adresse ne contient pas d'adresse."""

    def target(cell) -> str:
        link = getattr(cell, "hyperlink", None) if cell is not None else None
        return (link.target or "").strip() if link is not None else ""

    if name == SHEET_INFO:
        if values[3].strip() and not URL_RE.fullmatch(values[3].strip()) and target(cells[3]):
            values[3] = target(cells[3])
        elif not values[3].strip() and target(cells[1]) and _one(values[0]).casefold() in LINK_ROWS:
            values[3] = target(cells[1])
    elif name == SHEET_REGISTRY:
        codes = _parse_codes(values[2])
        if not values[3].strip() and len(codes) == 1 and target(cells[2]):
            values[3] = target(cells[2])
        elif values[3].strip() and not URL_RE.search(values[3]) and len(codes) == 1 and target(cells[3]):
            values[3] = target(cells[3])


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip() if not isinstance(value, str) else value.strip(" \t")
