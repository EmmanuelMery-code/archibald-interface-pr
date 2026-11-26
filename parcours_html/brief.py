"""Lecture du brief Markdown (structure éditoriale de la page)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

CODE_TOKEN_RE = re.compile(r"[A-Z]{2,}-\d+")
LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)")
DOC_LINK_RE = re.compile(r"\[\*\*(.+?)\*\*(.*?)\]\((https?://[^)]+)\)")
DIRECTION_RE = re.compile(r"^(.*?)\s+(sortante|entrante)$", re.IGNORECASE)
LEGEND_LINES = (
    ("Appel API", "w"),
    ("Redirection navigateur (URL)", "w-redir"),
    ("Extraction ETL (lecture)", "w-etl"),
    ("À venir", "w-fut"),
)


@dataclass
class LegendItem:
    kind: str
    css: str
    label: str
    note: str = ""


@dataclass
class DocFile:
    """Un fichier d'un dossier SharePoint : titre, type (Word, Excel, JSON…) et adresse."""

    title: str
    kind: str
    href: str


@dataclass
class DocCard:
    title: str
    subtitle: str
    href: str
    files: list[DocFile] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    pending: bool = False


@dataclass
class AccessRight:
    name: str
    usage: str
    scope: str


@dataclass
class AccessGroup:
    title: str
    rights: list[AccessRight] = field(default_factory=list)
    # Squad à laquelle la rubrique se rattache ; vide : valable pour toute la page.
    squad: str = ""


@dataclass
class Interface:
    index: int
    codes: list[str]
    name: str
    kind: str
    direction: str
    channel: str
    trigger: str
    components: str
    status: str
    group_title: str
    code_links: dict[str, str] = field(default_factory=dict)
    # Informations du classeur de synthèse : texte brut, une valeur ou un lien par ligne (voir cells.py).
    docs: str = ""
    apihub: str = ""
    swagger: str = ""
    tickets: str = ""
    referent: str = ""
    system: str = ""
    mhint_apim: str = ""
    mhint_env: str = ""
    rec_apim: str = ""
    rec_env: str = ""

    def has_environments(self) -> bool:
        return any((self.system, self.mhint_apim, self.mhint_env, self.rec_apim, self.rec_env))


@dataclass
class Group:
    title: str
    links: list[tuple[str, str]]
    interfaces: list[Interface] = field(default_factory=list)
    # Squad du groupe, renseignée quand la page réunit plusieurs squads ; vide pour une page à squad unique.
    squad: str = ""


@dataclass
class Brief:
    eyebrow: str
    title: str
    intro: str
    legend: list[LegendItem]
    docs_heading: str
    docs: list[DocCard]
    registry_heading: str
    groups: list[Group]
    open_heading: str
    open_points: list[str]
    legend_explicit: bool = False
    # Rubriques que seul le classeur de synthèse renseigne ; une rubrique vide n'est pas affichée.
    header_links: list[DocCard] = field(default_factory=list)
    guide_heading: str = "Comment lire cette page"
    guide_intro: str = ""
    guide: list[tuple[str, str]] = field(default_factory=list)
    schema_heading: str = "Schéma d'architecture"
    registry_note: str = ""
    env_heading: str = "Environnements par interface"
    env_note: str = ""
    access_heading: str = "Accès MyAccess"
    access_note: str = ""
    access: list[AccessGroup] = field(default_factory=list)
    # Notes propres à une squad : squad -> {"registry_note" | "env_note" | "access_note": texte}.
    squad_notes: dict[str, dict[str, str]] = field(default_factory=dict)

    def interfaces(self) -> list[Interface]:
        rows: list[Interface] = []
        for group in self.groups:
            rows.extend(group.interfaces)
        return rows

    def squads(self) -> list[str]:
        """Squads du registre, dans l'ordre de la page. Vide quand la page n'a qu'une squad sans nom."""

        names = list(dict.fromkeys(group.squad for group in self.groups))
        return names if any(names) else []


def parse_brief(path: Path) -> Brief:
    brief = _parse_file(path)
    if not brief.groups:
        raise ValueError(f"Aucune table d'interfaces dans {path}")
    return brief


def parse_briefs(paths: tuple[Path, ...]) -> Brief:
    """Réunit tous les Markdown du dossier. Le nom des fichiers n'est pas utilisé."""

    if not paths:
        raise ValueError("Aucun fichier Markdown à lire.")
    briefs = [_parse_file(path) for path in paths]
    merged = _merge_briefs(briefs)
    if not merged.groups:
        names = ", ".join(path.name for path in paths)
        raise ValueError(f"Aucune table d'interfaces dans {names}")
    return merged


def _parse_file(path: Path) -> Brief:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    preamble, sections = _split_sections(lines)
    eyebrow, title, intro, legend, legend_explicit = _parse_preamble(preamble)
    docs_heading, docs = "", []
    registry_heading, groups = "", []
    open_heading, open_points = "", []
    for heading, body in sections:
        kind = _section_kind(body)
        if kind == "docs" and not docs:
            docs_heading, docs = heading, _parse_docs(body)
        elif kind == "registry" and not groups:
            registry_heading, groups = heading, _parse_registry(body)
        elif kind == "open" and not open_points:
            open_heading, open_points = heading, _parse_open_points(body)
    return Brief(
        eyebrow=eyebrow,
        title=title,
        intro=intro,
        legend=legend,
        docs_heading=docs_heading or "Dossiers",
        docs=docs,
        registry_heading=registry_heading or "Registre",
        groups=groups,
        open_heading=open_heading or "Points ouverts",
        open_points=open_points,
        legend_explicit=legend_explicit,
    )


def _merge_briefs(briefs: list[Brief]) -> Brief:
    first = briefs[0]
    eyebrow = next((item.eyebrow for item in briefs if item.eyebrow.strip()), first.eyebrow)
    title = next((item.title for item in briefs if item.title.strip()), first.title)
    intros = []
    for item in briefs:
        intro = item.intro.strip()
        if intro and intro not in intros:
            intros.append(intro)
    legend = next((item.legend for item in briefs if item.legend_explicit), first.legend)
    docs_heading = next((item.docs_heading for item in briefs if item.docs), "Dossiers")
    registry_heading = next((item.registry_heading for item in briefs if item.groups), "Registre")
    open_heading = next((item.open_heading for item in briefs if item.open_points), "Points ouverts")
    docs: list[DocCard] = []
    seen_docs: set[str] = set()
    groups: list[Group] = []
    open_points: list[str] = []
    for item in briefs:
        for card in item.docs:
            if card.href in seen_docs:
                continue
            seen_docs.add(card.href)
            docs.append(card)
        squad = _squad_name(item) if len(briefs) > 1 else ""
        for group in item.groups:
            if squad and not group.squad:
                group.squad = squad
        groups.extend(item.groups)
        for point in item.open_points:
            if point not in open_points:
                open_points.append(point)
    _renumber(groups)
    return Brief(
        eyebrow=eyebrow,
        title=title,
        intro=" ".join(intros),
        legend=legend,
        docs_heading=docs_heading,
        docs=docs,
        registry_heading=registry_heading,
        groups=groups,
        open_heading=open_heading,
        open_points=open_points,
        legend_explicit=any(item.legend_explicit for item in briefs),
    )


SQUAD_RE = re.compile(r"\bsquad\s+(.+?)\s*(?:·|\||$)", re.IGNORECASE)


def _squad_name(brief: Brief) -> str:
    """Nom de la squad d'un brief : « Squad X · Intégrations » (surtitre) ou « Interfaces de la squad X » (titre)."""

    for text in (brief.eyebrow, brief.title):
        match = SQUAD_RE.search(text or "")
        if match:
            return match.group(1).strip()
    return ""


def _renumber(groups: list[Group]) -> None:
    index = 0
    for group in groups:
        for interface in group.interfaces:
            interface.index = index
            index += 1


def load_briefs(paths: tuple[Path, ...]) -> Brief:
    """Lit les Markdown présents. Un fichier sans en-tête est ignoré."""

    parts: list[Brief] = []
    for path in paths:
        try:
            parts.append(_parse_file(path))
        except ValueError:
            continue
    if not parts:
        return _empty_brief()
    return _merge_briefs(parts)


def render_brief(brief: Brief) -> str:
    """Écrit un Markdown lu par la génération, à partir des champs du formulaire."""

    lines = [
        brief.eyebrow.strip() or "Surtitre",
        "",
        f"# {brief.title.strip() or brief.eyebrow.strip() or 'Titre'}",
        "",
        brief.intro.strip(),
        "",
        "Appel API Redirection navigateur (URL) Extraction ETL (lecture) À venir",
    ]
    for item in brief.legend:
        if item.kind != "pill":
            continue
        label = _legend_label(item.label)
        if not label:
            continue
        lines.append(f"{label} : {_cell(item.note)}")
    lines.extend(["", f"## {brief.docs_heading.strip() or 'Dossiers'}", ""])
    for card in brief.docs:
        if not card.title.strip() and not card.href.strip():
            continue
        lines.append(f"[**{_md_label(card.title)}**{_md_label(card.subtitle)}]({_md_url(card.href)})")
    lines.extend(["", f"## {brief.registry_heading.strip() or 'Registre'}", ""])
    lines.append("| Code | Interface | Type | Canal et authentification | Déclencheur | Composants Salesforce | Statut |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for group in brief.groups:
        if not group.title.strip() and not group.interfaces and not group.links:
            continue
        link_text = " ".join(
            f"[{_md_label(label)}]({_md_url(href)})"
            for label, href in group.links
            if label.strip() or href.strip()
        )
        title = " ".join(part for part in (group.title.strip(), link_text) if part)
        lines.append(f"| {_cell(title)} | | | | | | |")
        for interface in group.interfaces:
            if not interface.codes and not interface.name.strip():
                continue
            kind = interface.kind.strip()
            if interface.direction.strip():
                kind = f"{kind} {interface.direction.strip()}".strip()
            code = " ".join(interface.codes) if interface.codes else ""
            lines.append(
                "| "
                + " | ".join(
                    _cell(value)
                    for value in (
                        code,
                        interface.name,
                        kind,
                        _markdown_code_tokens(interface.channel),
                        _markdown_code_tokens(interface.trigger),
                        _markdown_components(interface.components),
                        interface.status,
                    )
                )
                + " |"
            )
    lines.extend(["", f"## {brief.open_heading.strip() or 'Points ouverts'}", ""])
    number = 1
    for point in brief.open_points:
        if not point.strip():
            continue
        lines.append(f"{number}. {point.strip()}")
        number += 1
    lines.append("")
    return "\n".join(lines)


def _empty_brief() -> Brief:
    return Brief(
        eyebrow="",
        title="",
        intro="",
        legend=_default_legend(),
        docs_heading="Dossiers",
        docs=[],
        registry_heading="Registre",
        groups=[],
        open_heading="Points ouverts",
        open_points=[],
        legend_explicit=False,
    )


def _cell(value: str) -> str:
    return value.replace("|", "/").replace("\n", " ").strip()


def _md_label(value: str) -> str:
    return value.replace("[", "(").replace("]", ")").strip()


def _md_url(value: str) -> str:
    return value.replace(")", "%29").replace(" ", "%20").strip()


def _markdown_code_tokens(value: str) -> str:
    def wrap(match: re.Match[str]) -> str:
        token = match.group(0)
        if "/" in token or "__" in token or "." in token:
            return f"`{token}`"
        return token

    return re.sub(r"\S+", wrap, value.replace("`", ""))


def _markdown_components(value: str) -> str:
    def wrap(match: re.Match[str]) -> str:
        token = match.group(0)
        if token[:1].isupper() or "__" in token:
            return f"`{token}`"
        return token

    return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", wrap, value.replace("`", ""))


def _split_sections(lines: list[str]) -> tuple[list[str], list[tuple[str, list[str]]]]:
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current: list[str] = []
    for line in lines:
        if line.startswith("## "):
            if current_title is not None:
                sections.append((current_title, current))
            current_title = line[3:].strip()
            current = []
        elif current_title is None:
            preamble.append(line)
        else:
            current.append(line)
    if current_title is not None:
        sections.append((current_title, current))
    return preamble, sections


def _parse_preamble(lines: list[str]) -> tuple[str, str, str, list[LegendItem], bool]:
    content = [line.strip() for line in lines if line.strip()]
    if not content:
        raise ValueError("Le brief ne contient pas d'en-tête.")
    eyebrow = content[0]
    title = ""
    rest: list[str] = []
    for line in content[1:]:
        if line.startswith("# "):
            title = line[2:].strip()
        else:
            rest.append(line)
    legend: list[LegendItem] | None = None
    intro_parts: list[str] = []
    index = 0
    while index < len(rest):
        line = rest[index]
        if legend is None and _is_stroke_line(line):
            legend = _parse_legend(line)
            index += 1
            while index < len(rest) and _PILL_LINE_RE.match(rest[index]):
                label, note = _split_pill(rest[index])
                if label:
                    legend.append(LegendItem("pill", _pill_css(label), label, note))
                index += 1
            continue
        intro_parts.append(line)
        index += 1
    if legend is None:
        return eyebrow, title, " ".join(intro_parts), _default_legend(), False
    return eyebrow, title, " ".join(intro_parts), legend, True


def _is_stroke_line(line: str) -> bool:
    return sum(label in line for label, _css in LEGEND_LINES) >= 2


_PILL_LINE_RE = re.compile(r"^(.+?)\s*:\s*(.*)$")


def _split_pill(line: str) -> tuple[str, str]:
    match = _PILL_LINE_RE.match(line.strip())
    if not match:
        return "", ""
    return _legend_label(match.group(1)), match.group(2).strip(" ,")


def _legend_label(value: str) -> str:
    return " ".join(value.replace(":", " ").split())


def _pill_css(label: str) -> str:
    folded = label.casefold()
    if folded == "adfs":
        return "a-adfs"
    if folded == "ciam":
        return "a-ciam"
    return "a-oth"


def _default_legend() -> list[LegendItem]:
    return [LegendItem("line", css, label) for label, css in LEGEND_LINES] + [
        LegendItem("pill", "a-adfs", "ADFS", "jeton utilisateur"),
        LegendItem("pill", "a-ciam", "CIAM", "jeton technique"),
    ]


def _parse_legend(line: str) -> list[LegendItem]:
    items: list[LegendItem] = []
    rest = line.strip()
    for label, css in LEGEND_LINES:
        position = rest.find(label)
        if position >= 0:
            items.append(LegendItem("line", css, label))
            rest = rest[position + len(label) :].strip()
    items.extend(_pills_from_rest(rest))
    if not any(item.kind == "line" for item in items):
        items = _default_legend()
    return items


def _pills_from_rest(rest: str) -> list[LegendItem]:
    rest = rest.strip()
    match = re.match(r"ADFS\s*(.*?)\s*CIAM\s*(.*)", rest)
    if not match:
        return []
    return [
        LegendItem("pill", "a-adfs", "ADFS", match.group(1).strip(" ,")),
        LegendItem("pill", "a-ciam", "CIAM", match.group(2).strip(" ,")),
    ]


def _section_kind(lines: list[str]) -> str:
    text = "\n".join(lines)
    if any(line.strip().startswith("|") for line in lines) and "---" in text:
        return "registry"
    if re.search(r"(?m)^\d+\.\s+\S", text):
        return "open"
    if "](http" in text:
        return "docs"
    return "other"


def _parse_docs(lines: list[str]) -> list[DocCard]:
    text = " ".join(line.strip() for line in lines if line.strip())
    cards = [
        DocCard(title=title.strip(), subtitle=subtitle.strip(" -·"), href=href)
        for title, subtitle, href in DOC_LINK_RE.findall(text)
    ]
    if cards:
        return cards
    return [
        DocCard(title=label.strip(), subtitle="", href=href)
        for label, href in LINK_RE.findall(text)
    ]


def _parse_open_points(lines: list[str]) -> list[str]:
    points: list[str] = []
    for line in lines:
        match = re.match(r"^\d+\.\s+(.*\S)\s*$", line.strip())
        if match:
            points.append(match.group(1).strip())
    return points


def _parse_registry(lines: list[str]) -> list[Group]:
    groups: list[Group] = []
    current: Group | None = None
    index = 0
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = _split_row(line)
        if not cells or _is_separator(cells) or _is_header(cells):
            continue
        if _is_group_row(cells):
            title, links = _group_cell(cells[0])
            current = Group(title=title, links=links)
            groups.append(current)
            continue
        if current is None:
            current = Group(title="", links=[])
            groups.append(current)
        kind, direction = _split_type(cells[2] if len(cells) > 2 else "")
        current.interfaces.append(
            Interface(
                index=index,
                codes=CODE_TOKEN_RE.findall(LINK_RE.sub("", cells[0])),
                name=cells[1] if len(cells) > 1 else "",
                kind=kind,
                direction=direction,
                channel=cells[3] if len(cells) > 3 else "",
                trigger=cells[4] if len(cells) > 4 else "",
                components=cells[5] if len(cells) > 5 else "",
                status=(cells[6] if len(cells) > 6 else "").strip(),
                group_title=current.title,
            )
        )
        index += 1
    return groups


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return all(not cell or set(cell) <= set("-: ") for cell in cells)


def _is_header(cells: list[str]) -> bool:
    return cells[0].casefold() in {"code", "codes"}


def _is_group_row(cells: list[str]) -> bool:
    if not cells[0] or any(cells[1:]):
        return False
    visible = LINK_RE.sub("", cells[0]).strip()
    without_codes = CODE_TOKEN_RE.sub("", visible).strip()
    return bool(without_codes)


def _group_cell(cell: str) -> tuple[str, list[tuple[str, str]]]:
    links = [(label.strip(), href) for label, href in LINK_RE.findall(cell)]
    title = LINK_RE.sub("", cell).strip()
    return title, links


def _split_type(cell: str) -> tuple[str, str]:
    match = DIRECTION_RE.match(cell.strip())
    if not match:
        return cell.strip(), ""
    return match.group(1).strip(), match.group(2).lower()
