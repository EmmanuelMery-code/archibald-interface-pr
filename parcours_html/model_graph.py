"""Objets et onglets du modèle de données, calculés à partir de l'org.

Le périmètre est celui des sources de la page : un objet Salesforce n'entre
que s'il est nommé par le brief ou un mapping, ou s'il est la cible d'une
relation de ces objets et qu'il existe dans l'org. Les onglets sont déduits
du graphe (vue d'ensemble, domaines, satellites, objets isolés) : les hubs
très liés sont sortis du graphe pour faire apparaître les domaines, puis
rattachés à chaque onglet qui les référence.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from parcours_html.locate import Sources

NS = {"m": "http://soap.sforce.com/2006/04/metadata"}
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
DOT_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\.")

MIN_HUB_DEGREE = 6
READABLE_TAB_SIZE = 12
MIN_DOMAIN_SIZE = 2
OVERVIEW = "overview"
DOMAIN = "domain"
SATELLITE = "satellite"
UNRELATED = "unrelated"
ALL_OBJECTS = "all"
MAX_BODY_LINES = 5
_REQUIRED_RE = re.compile(r"<required>\s*true\s*</required>", re.IGNORECASE)
_MASTER_RE = re.compile(r"<type>\s*MasterDetail\s*</type>", re.IGNORECASE)


@dataclass(frozen=True)
class Relation:
    field_name: str
    relationship_type: str
    required: bool
    targets: tuple[str, ...]

    @property
    def is_master_detail(self) -> bool:
        return "master" in self.relationship_type.casefold()

    @property
    def is_direct(self) -> bool:
        kind = self.relationship_type.casefold()
        return any(marker in kind for marker in ("lookup", "master", "hierarchy"))


@dataclass(frozen=True)
class FieldLine:
    text: str
    required: bool = False


@dataclass
class OrgObject:
    api_name: str
    custom: bool
    custom_fields: list[str] = field(default_factory=list)
    relations: list[Relation] = field(default_factory=list)
    required_fields: set[str] = field(default_factory=set)
    custom_settings_type: str = ""


@dataclass(frozen=True)
class ModelLink:
    source: str
    target: str
    field_name: str
    relationship_type: str
    required: bool

    @property
    def is_master_detail(self) -> bool:
        return "master" in self.relationship_type.casefold()

    @property
    def is_direct(self) -> bool:
        kind = self.relationship_type.casefold()
        return any(marker in kind for marker in ("lookup", "master", "hierarchy"))


@dataclass
class ModelTab:
    kind: str
    label: str
    object_names: list[str]
    hub_names: set[str] = field(default_factory=set)
    links: list[ModelLink] = field(default_factory=list)
    squads: dict[str, str] = field(default_factory=dict)
    missing: tuple[str, ...] = ()


def load_model(sources: Sources) -> tuple[dict[str, OrgObject], list[ModelTab]]:
    objects_dir = sources.org_objects
    if not objects_dir.is_dir():
        raise FileNotFoundError(f"Objets Salesforce introuvables : {objects_dir}")
    available = {path.name for path in objects_dir.iterdir() if path.is_dir()}
    cited = _cited_names(sources, available)
    loaded: dict[str, OrgObject] = {}
    tabs: list[ModelTab] = []
    if cited:
        loaded = {name: _read_object(objects_dir / name) for name in sorted(cited)}
        extra = {
            target
            for obj in loaded.values()
            for relation in obj.relations
            for target in relation.targets
            if target in available and target not in loaded
        }
        for name in sorted(extra):
            loaded[name] = _read_object(objects_dir / name)
        tabs = plan_tabs(list(loaded.values()))
    catalog = sources.object_catalog
    if catalog is None:
        return loaded, tabs
    selection = read_object_selection(catalog)
    present: dict[str, str] = {}
    missing: list[str] = []
    for name, squad in selection.items():
        if name not in available:
            missing.append(name)
            continue
        if name not in loaded:
            loaded[name] = _read_object(objects_dir / name)
        present[name] = squad
    tabs.append(_catalogue_tab(present, missing, selection, loaded))
    return loaded, tabs


def read_object_selection(path: Path) -> dict[str, str]:
    """Lit la liste d'objets d'un JSON (clé dd_object_squad, comme bdd.json)."""

    if not path.is_file():
        raise ValueError(f"Tous les objets : fichier introuvable ({path}).")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Tous les objets : le fichier JSON est illisible ({exc}).") from exc
    source = payload.get("dd_object_squad") if isinstance(payload, dict) and "dd_object_squad" in payload else payload
    if not isinstance(source, dict) or not source:
        raise ValueError("Tous les objets : le fichier ne contient pas la liste dd_object_squad.")
    selection: dict[str, str] = {}
    for name, squad in source.items():
        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(squad, str):
            raise ValueError(f"Tous les objets : la squad de {name} doit être un texte.")
        selection[name.strip()] = squad.strip()
    if not selection:
        raise ValueError("Tous les objets : la liste dd_object_squad est vide.")
    return selection


def _catalogue_tab(
    present: dict[str, str],
    missing: list[str],
    selection: dict[str, str],
    loaded: dict[str, OrgObject],
) -> ModelTab:
    names = sorted(present, key=str.lower)
    return ModelTab(
        kind=ALL_OBJECTS,
        label="Tous les objets",
        object_names=names,
        links=_links([loaded[name] for name in names]),
        squads=dict(selection),
        missing=tuple(sorted(missing, key=str.lower)),
    )


def plan_tabs(objects: list[OrgObject]) -> list[ModelTab]:
    by_name = {obj.api_name: obj for obj in objects if obj.api_name}
    links = _links(list(by_name.values()))
    adjacency: dict[str, set[str]] = defaultdict(set)
    for link in links:
        adjacency[link.source].add(link.target)
        adjacency[link.target].add(link.source)
    connected = {name for name, neighbours in adjacency.items() if neighbours}
    unrelated = sorted((name for name in by_name if name not in connected), key=str.lower)
    tabs: list[ModelTab] = []
    if connected:
        overview = sorted(connected, key=str.lower)
        tabs.append(
            ModelTab(
                kind=OVERVIEW,
                label="Vue d'ensemble",
                object_names=overview,
                links=_within(links, overview),
            )
        )
        degrees: Counter[str] = Counter()
        for link in links:
            degrees[link.source] += 1
            degrees[link.target] += 1
        hubs = {name for name, degree in degrees.items() if degree >= MIN_HUB_DEGREE}
        components = _components(connected, adjacency, hubs)
        if len(components) < 2 and len(connected) <= READABLE_TAB_SIZE:
            hubs = set()
            components = _components(connected, adjacency, hubs)
        domains = [group for group in components if len(group) >= MIN_DOMAIN_SIZE]
        satellites = sorted(
            (group[0] for group in components if len(group) < MIN_DOMAIN_SIZE),
            key=str.lower,
        )
        for index, domain in enumerate(domains, start=1):
            tab = _attach(DOMAIN, _domain_label(index, domain, hubs, links), domain, hubs, adjacency, links)
            if tab.object_names != overview:
                tabs.append(tab)
        if satellites:
            tab = _attach(SATELLITE, "Objets satellites", satellites, hubs, adjacency, links)
            if tab.object_names != overview:
                tabs.append(tab)
    if unrelated:
        tabs.append(ModelTab(kind=UNRELATED, label="Objets sans relation", object_names=unrelated))
    return tabs


def _clip(value: str, limit: int = 30) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def body_lines(obj: OrgObject, foreign_keys: list[str]) -> list[FieldLine]:
    lines = [FieldLine("Id (PK)")]
    shown: set[str] = set()
    for name in foreign_keys:
        lines.append(FieldLine(_clip(f"{name} (FK)"), name in obj.required_fields))
        shown.add(name)
    names = list(obj.custom_fields) if not obj.custom else []
    required_only = sorted(
        (name for name in obj.required_fields if name not in shown and name not in names),
        key=str.lower,
    )
    for name in (*names, *required_only):
        if name in shown:
            continue
        shown.add(name)
        lines.append(FieldLine(_clip(name), name in obj.required_fields))
    return lines


def split_lines(lines: list[FieldLine]) -> tuple[list[FieldLine], list[FieldLine]]:
    """Garde les premières lignes et réserve le reste derrière « + N champs »."""

    if len(lines) <= MAX_BODY_LINES:
        return lines, []
    hidden = lines[MAX_BODY_LINES - 1 :]
    count = len(hidden)
    label = f"+ {count} champ" if count == 1 else f"+ {count} champs"
    return [*lines[: MAX_BODY_LINES - 1], FieldLine(label)], hidden


def _cited_names(sources: Sources, available: set[str]) -> set[str]:
    custom = {name for name in available if "__" in name}
    standard = available - custom
    found: set[str] = set()
    for text in _source_texts(sources):
        if text in available:
            found.add(text)
        if "__" in text:
            for token in TOKEN_RE.findall(text):
                if token in custom:
                    found.add(token)
        if "`" in text:
            for piece in text.split("`")[1::2]:
                for token in TOKEN_RE.findall(piece):
                    if token in standard:
                        found.add(token)
        if "." in text:
            for match in DOT_RE.finditer(text):
                if match.group(1) in standard:
                    found.add(match.group(1))
    return found


def _source_texts(sources: Sources) -> list[str]:
    texts: list[str] = []
    for path in sources.brief:
        texts.append(path.read_text(encoding="utf-8"))
    for path in sources.mappings:
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    for cell in row:
                        if isinstance(cell, str) and cell.strip():
                            texts.append(cell.strip())
        finally:
            workbook.close()
    return texts


_SETTING_TYPES = frozenset({"list", "hierarchy"})


def object_nature(obj: OrgObject) -> str:
    """standard, custom, setting ou metadata.

    Le suffixe décide : __mdt est une custom metadata, __c sans
    customSettingsType est un custom object, __c avec List ou Hierarchy
    est un custom setting. Un préfixe de package ne change rien.
    """

    name = obj.api_name.casefold()
    if name.endswith("__mdt"):
        return "metadata"
    if name.endswith("__c"):
        settings = obj.custom_settings_type.strip().casefold()
        if settings in _SETTING_TYPES:
            return "setting"
        if not settings:
            return "custom"
    return "standard"


def _read_object(directory: Path) -> OrgObject:
    api_name = directory.name
    obj = OrgObject(
        api_name=api_name,
        custom="__" in api_name,
        custom_settings_type=_custom_settings_type(directory),
    )
    fields = directory / "fields"
    if not fields.is_dir():
        return obj
    for path in sorted(fields.glob("*.field-meta.xml")):
        field_name = path.name.replace(".field-meta.xml", "")
        raw = path.read_text(encoding="utf-8")
        if _REQUIRED_RE.search(raw) or _MASTER_RE.search(raw):
            obj.required_fields.add(field_name)
        if not obj.custom and field_name.endswith("__c") and "referenceTo" not in raw:
            obj.custom_fields.append(field_name)
        if "referenceTo" not in raw:
            continue
        root = ET.fromstring(raw)
        targets = tuple(
            (node.text or "").strip()
            for node in root.findall("m:referenceTo", NS)
            if node.text and node.text.strip()
        )
        if not targets:
            continue
        name = _child(root, "fullName") or field_name
        obj.relations.append(
            Relation(
                field_name=name,
                relationship_type=_child(root, "type") or "Lookup",
                required=_child(root, "required").casefold() == "true",
                targets=targets,
            )
        )
    return obj


def _custom_settings_type(directory: Path) -> str:
    path = directory / f"{directory.name}.object-meta.xml"
    if not path.is_file():
        return ""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return ""
    return _child(root, "customSettingsType")


def _child(root: ET.Element, tag: str) -> str:
    node = root.find(f"m:{tag}", NS)
    return (node.text or "").strip() if node is not None and node.text else ""


def _links(objects: list[OrgObject]) -> list[ModelLink]:
    scope = {obj.api_name for obj in objects}
    links: list[ModelLink] = []
    seen: set[tuple[str, str, str]] = set()
    for obj in objects:
        for relation in obj.relations:
            for target in relation.targets:
                if target not in scope or target == obj.api_name:
                    continue
                key = (obj.api_name, target, relation.field_name)
                if key in seen:
                    continue
                seen.add(key)
                links.append(
                    ModelLink(
                        source=obj.api_name,
                        target=target,
                        field_name=relation.field_name,
                        relationship_type=relation.relationship_type,
                        required=relation.required,
                    )
                )
    return sorted(links, key=lambda link: (link.source.lower(), link.target.lower(), link.field_name.lower()))


def _within(links: list[ModelLink], names: list[str] | set[str]) -> list[ModelLink]:
    scope = set(names)
    return [link for link in links if link.source in scope and link.target in scope]


def _components(names: set[str], adjacency: dict[str, set[str]], excluded: set[str]) -> list[list[str]]:
    seen = set(excluded)
    components: list[list[str]] = []
    for name in sorted(names, key=str.lower):
        if name in seen:
            continue
        seen.add(name)
        stack = [name]
        group: list[str] = []
        while stack:
            current = stack.pop()
            group.append(current)
            for neighbour in adjacency.get(current, ()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
        components.append(sorted(group, key=str.lower))
    return sorted(components, key=lambda group: (-len(group), group[0].lower()))


def _attach(
    kind: str,
    label: str,
    core: list[str],
    hubs: set[str],
    adjacency: dict[str, set[str]],
    links: list[ModelLink],
) -> ModelTab:
    attached = sorted(
        {hub for name in core for hub in adjacency.get(name, ()) if hub in hubs},
        key=str.lower,
    )
    names = sorted(set(core) | set(attached), key=str.lower)
    return ModelTab(
        kind=kind,
        label=label,
        object_names=names,
        hub_names=set(attached),
        links=_within(links, names),
    )


def _domain_label(index: int, names: list[str], hubs: set[str], links: list[ModelLink]) -> str:
    core = [name for name in names if name not in hubs]
    degree: Counter[str] = Counter()
    scope = set(core)
    for link in links:
        if link.source in scope and link.target in scope:
            degree[link.source] += 1
            degree[link.target] += 1
    if not degree:
        focus = sorted(core, key=str.lower)[0]
    else:
        focus = sorted(degree, key=lambda name: (-degree[name], name.lower()))[0]
    return f"Domaine {index} — {focus}"
