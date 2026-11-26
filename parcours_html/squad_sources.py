"""Crée un brief et un classeur de structure par squad, sans IA.

La section ``dd_object_squad`` du JSON indique la squad de chaque objet.
Le script parcourt les classes Apex, les triggers, les flows et OmniStudio
de l'org, puis écrit un Markdown et un classeur dont le nom contient la squad.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from html import unescape
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from parcours_html.brief import LEGEND_LINES, Brief, Group, Interface, LegendItem, render_brief, _pill_css
from parcours_html.extract import ROUTE_KEY_RE, _read_routes
from parcours_html.locate import _org_root

SECTION = "dd_object_squad"
UNASSIGNED = "Non attribuée"
FRAMEWORK = {
    "IAsyncTask",
    "WfsPayload",
    "WfsResponse",
    "WfsRest",
    "WsBodyMarker",
    "WsHttpRequestBuilder",
    "WsAsyncTask",
    "WsAsyncTaskBuilder",
    "WsAsyncTaskConfig",
    "ApimServices",
    "WsResponse",
    "WsRequest",
    "AsyncWorkerQueueable",
    "AsyncCleanupTask",
    "AsyncStatisticsTask",
}
MECHANISM_ORDER = ("SMATCH", "WFS", "Apex")
GROUP_TITLES = {
    "SMATCH": "Tâches SMATCH (IAsyncTask)",
    "WFS": "Composants WFS",
    "Apex": "Appels Apex",
    "Flow": "Flows",
    "Omni": "OmniStudio",
}
AUTH_TOKENS = (("CIAM", "ciam"), ("ADFS", "adfs"), ("APIM", "apim"), ("Entra", "entra"))
DESCRIPTION_RE = re.compile(r"@description\s+(.+)")
IMPLEMENTS_RE = re.compile(r"\bimplements\b[^\{]{0,240}\bIAsyncTask\b")
WFS_RE = re.compile(r"\b(?:WfsPayload|WfsResponse|WfsRest|WsBodyMarker)\b")
APIM_RE = re.compile(r"\bApimServices\b")
METHOD_RE = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\b")
CALLOUT_RE = re.compile(r"callout:([A-Za-z0-9_]+)(/[A-Za-z0-9_./{}-]*)?")
URL_RE = re.compile(r"https?://[^\s'\"<>]+")
PATH_RE = re.compile(r"(?<![:\w])/[A-Za-z][A-Za-z0-9_-]{2,}(?:/[A-Za-z0-9_{}.-]+)*")
XML_DESCRIPTION_RE = re.compile(r"<description>(.*?)</description>", re.DOTALL)
ACTION_RE = re.compile(r"<actionName>([^<]+)</actionName>")
OBJECT_XML_RE = re.compile(r"<object>([A-Za-z][A-Za-z0-9_]*)</object>")
REMOTE_RE = re.compile(r"remoteClass&quot;\s*:\s*&quot;([^&]+)&quot;|\"remoteClass\"\s*:\s*\"([^\"]+)\"")
REST_RE = re.compile(r"restPath&quot;\s*:\s*&quot;([^&]*)&quot;|\"restPath\"\s*:\s*\"([^\"]*)\"")
NAMED_RE = re.compile(r"namedCredential&quot;\s*:\s*&quot;([^&]*)&quot;|\"namedCredential\"\s*:\s*\"([^\"]*)\"")
INTEREST_RE = re.compile(
    r"https?://|callout:|\bendpoint\b|\bwebservice\b|\bweb service\b|\binsee\b|\bsmatch\b|"
    r"\bapim\b|\bci[a]?m\b|\badfs\b|\bentra\b|appel\s+sortant|appel\s+entrant|int[eé]gration",
    re.IGNORECASE,
)
TEST_RE = re.compile(r"(?i)(?:test$|_tst$|_test$)")
SHEETS = (
    ("Mode d'emploi", []),
    ("Paramètres d'extraction", ["Indication", "Valeur"]),
    ("Filtres de sélection", ["Libellé du critère", "Périmètre couvert", "Objet Salesforce", "Champ Salesforce", "Numéro de requête", "Valeur ou condition", "Commentaire"]),
    ("Questions en suspens", ["Numéro", "Sujet", "Question", "Interlocuteur", "Réponse"]),
    ("Attributs extraits", ["Section", "Attribut dans le fichier produit", "Nom de la colonne du fichier", "Ordre de la colonne", "Périmètre couvert", "Donnée métier", "Objet Salesforce", "Champ Salesforce"]),
    ("Champs de l'appel unitaire", ["Groupe de la réponse", "Champ renvoyé", "Type attendu", "Libellé de l'objet", "Objet Salesforce", "Libellé du champ", "Champ Salesforce", "Type du champ"]),
    ("Points de service", ["Élément décrit", "Pièces jointes", "Flux de vente"]),
    ("Champs d'interface", ["Interface", "Sens de l'échange", "Feuille d'origine", "Groupe", "Chemin", "Emplacement", "Type", "Contraintes", "Obligatoire", "Description", "Attribut technique", "Objet Salesforce"]),
    ("Codes de document", ["Enregistrement", "Libellé", "Objet Salesforce", "Type de document", "Risque", "Code transmis"]),
    ("Écarts relevés", ["Interface", "Gravité", "Constat", "Suivi", "Détail du suivi", "Localisation"]),
    ("Présence des champs", ["Section", "Champ", "Description", "Type ou valeurs", "Famille et déclinaison", "Présence"]),
    ("Familles", ["Famille", "Déclinaison", "Reprise sur la page", "Feuille d'origine"]),
    ("Correspondances par famille", ["Famille", "Déclinaison", "Reprise sur la page", "Objet Salesforce", "Nom du champ", "Libellé du champ", "Type du champ", "Valeurs possibles", "Type de ligne", "Balise source", "Type de la balise"]),
    ("Appels sortants", ["Chemin de l'appel", "Obligatoire", "Type", "Format", "Valeurs énumérées", "Exemple", "Description", "Objet Salesforce"]),
    ("Transcodifications", ["Liste", "Valeur d'origine", "Valeur cible"]),
    ("Classes Apex", ["Nom de la classe"]),
)


@dataclass(frozen=True)
class SquadOutput:
    squad: str
    brief_path: Path
    workbook_path: Path
    interface_count: int
    object_count: int


@dataclass
class _Hit:
    name: str
    origin: str
    mechanisms: tuple[str, ...]
    description: str
    endpoint: str
    method: str
    auth: tuple[str, ...]
    components: str
    mentions: tuple[str, ...]
    direction: str
    squads: tuple[str, ...] = ()


@dataclass
class _Draft:
    squad: str
    objects: tuple[str, ...]
    hits: tuple[_Hit, ...]
    fields: tuple[tuple[str, str, str], ...]
    brief_path: Path
    workbook_path: Path
    prefix: str


def prepare_squad_sources(
    settings_path: Path,
    org_dir: Path,
    brief_dir: Path,
    mappings_dir: Path,
) -> tuple[_Draft, ...]:
    """Repère les intégrations et prépare un fichier par squad, sans rien écrire."""

    squad_of, objects_of = _load_squads(settings_path)
    org = _org_root(org_dir)
    _require_directory(brief_dir, "Texte")
    _require_directory(mappings_dir, "Tableaux")
    object_re = _object_pattern(squad_of)
    try:
        routes = {route.developer_name: route for route in _read_routes(org / "customMetadata", [])}
    except ET.ParseError as exc:
        raise ValueError(f"Métadonnées : un fichier de route est illisible ({exc}).") from exc
    directs, texts = _scan_apex(org, object_re, routes)
    callers = _scan_callers(texts, directs)
    hits = list(directs.values())
    hits.extend(_scan_flows(org, object_re, directs, callers))
    hits.extend(_scan_omni(org, object_re, directs, callers))
    _assign(hits, squad_of)
    notes = _scan_descriptions(org, objects_of)
    return _drafts(objects_of, hits, notes, brief_dir, mappings_dir)


def write_squad_sources(drafts: tuple[_Draft, ...]) -> tuple[SquadOutput, ...]:
    """Écrit les briefs et les classeurs préparés."""

    written: list[SquadOutput] = []
    for draft in drafts:
        _write_brief(draft)
        _write_workbook(draft)
        written.append(
            SquadOutput(
                squad=draft.squad,
                brief_path=draft.brief_path,
                workbook_path=draft.workbook_path,
                interface_count=len(draft.hits),
                object_count=len(draft.objects),
            )
        )
    return tuple(written)


def build_squad_sources(
    settings_path: Path,
    org_dir: Path,
    brief_dir: Path,
    mappings_dir: Path,
) -> tuple[SquadOutput, ...]:
    """Prépare puis écrit les fichiers de chaque squad."""

    return write_squad_sources(prepare_squad_sources(settings_path, org_dir, brief_dir, mappings_dir))


def _load_squads(path: Path) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[str, ...]]]:
    if not path.is_file():
        raise FileNotFoundError(f"Réglages : fichier introuvable ({path}).")
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError(f"Réglages : le JSON n'a pas pu être lu ({exc}).") from exc
    raw = payload.get(SECTION) if isinstance(payload, dict) else None
    if not isinstance(raw, dict) or not raw:
        raise ValueError(f"Réglages : la section {SECTION} est absente ou vide.")
    spellings: dict[str, list[str]] = {}
    members: dict[str, list[str]] = {}
    for name, value in raw.items():
        if not isinstance(name, str) or not isinstance(value, str):
            continue
        api = name.strip()
        if len(api) < 3:
            continue
        for part in value.split("|"):
            label = " ".join(part.split())
            if not label:
                continue
            key = label.casefold()
            spellings.setdefault(key, []).append(label)
            members.setdefault(key, []).append(api)
    if not spellings:
        raise ValueError(f"Réglages : la section {SECTION} ne contient aucune squad.")
    canonical = {key: _preferred(labels) for key, labels in spellings.items()}
    squad_of: dict[str, list[str]] = {}
    objects_of: dict[str, list[str]] = {}
    for key, names in members.items():
        squad = canonical[key]
        for api in names:
            squad_of.setdefault(api, [])
            if squad not in squad_of[api]:
                squad_of[api].append(squad)
            objects_of.setdefault(squad, [])
            if api not in objects_of[squad]:
                objects_of[squad].append(api)
    return (
        {api: tuple(squads) for api, squads in squad_of.items()},
        {squad: tuple(sorted(names)) for squad, names in objects_of.items()},
    )


def _preferred(labels: list[str]) -> str:
    counts = Counter(labels)
    order: list[str] = []
    for label in labels:
        if label not in order:
            order.append(label)
    return max(order, key=lambda label: (counts[label], -order.index(label)))


def _object_pattern(squad_of: dict[str, tuple[str, ...]]) -> re.Pattern[str]:
    names = sorted(squad_of, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(name) for name in names) + r")\b")


def _scan_apex(org: Path, object_re: re.Pattern[str], routes: dict) -> tuple[dict[str, _Hit], dict[str, str]]:
    hits: dict[str, _Hit] = {}
    texts: dict[str, str] = {}
    folders = ((org / "classes", "*.cls", "Classe Apex"), (org / "triggers", "*.trigger", "Trigger"))
    for folder, pattern, origin in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob(pattern)):
            name = path.stem
            if name in FRAMEWORK or TEST_RE.search(name):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            texts[name] = text
            mechanisms = _mechanisms(text)
            if not mechanisms:
                continue
            meta = path.with_suffix(path.suffix + "-meta.xml")
            description = _apex_description(text) or _xml_description(meta, 20_000)
            mentions = tuple(object_re.findall(text))
            hits[name] = _Hit(
                name=name,
                origin=origin,
                mechanisms=tuple(mechanisms),
                description=description,
                endpoint=_endpoint(text, routes),
                method=_method(text),
                auth=_auth(text),
                components=name,
                mentions=mentions,
                direction=_direction(name, description),
            )
    return hits, texts


def _mechanisms(text: str) -> list[str]:
    found: list[str] = []
    if IMPLEMENTS_RE.search(text):
        found.append("SMATCH")
    if WFS_RE.search(text):
        found.append("WFS")
    if "callout:" in text or "HttpRequest" in text or "setEndpoint" in text or APIM_RE.search(text):
        found.append("Apex")
    return found


def _scan_callers(texts: dict[str, str], directs: dict[str, _Hit]) -> dict[str, tuple[str, ...]]:
    if not directs:
        return {}
    names = sorted(directs, key=len, reverse=True)
    pattern = re.compile(r"\b(" + "|".join(re.escape(name) for name in names) + r")\b")
    callers: dict[str, tuple[str, ...]] = {}
    for name, text in texts.items():
        if name in directs:
            continue
        found = tuple(dict.fromkeys(pattern.findall(text)))
        if found and len(found) <= 8:
            callers[name] = found
    return callers


def _scan_flows(org: Path, object_re: re.Pattern[str], directs: dict[str, _Hit], callers: dict[str, tuple[str, ...]]) -> list[_Hit]:
    folder = org / "flows"
    if not folder.is_dir():
        return []
    hits: list[_Hit] = []
    for path in sorted(folder.glob("*.flow-meta.xml")):
        text = path.read_text(encoding="utf-8", errors="replace")
        linked = _linked_actions(ACTION_RE.findall(text), directs, callers)
        if not linked:
            continue
        description = _xml_description(path, 4_000)
        mentions = object_re.findall(text)
        mentions.extend(_mentions_of(linked, directs, callers))
        hits.append(
            _Hit(
                name=path.name.replace(".flow-meta.xml", ""),
                origin="Flow",
                mechanisms=("Flow",),
                description=description,
                endpoint="",
                method="",
                auth=_auth(text),
                components=", ".join(linked),
                mentions=tuple(mentions),
                direction=_direction(path.stem, description),
            )
        )
    return hits


def _scan_omni(org: Path, object_re: re.Pattern[str], directs: dict[str, _Hit], callers: dict[str, tuple[str, ...]]) -> list[_Hit]:
    hits: list[_Hit] = []
    folders = ("omniIntegrationProcedures", "omniScripts", "omniDataTransforms")
    for folder_name in folders:
        folder = org / folder_name
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.xml")):
            text = path.read_text(encoding="utf-8", errors="replace")
            if "<isTestProcedure>true</isTestProcedure>" in text:
                continue
            linked = _linked_actions(_remote_classes(text), directs, callers)
            paths = [item for item in _capture(REST_RE, text) if item.strip()]
            credentials = [item for item in _capture(NAMED_RE, text) if item.strip()]
            if not linked and not paths and not credentials:
                continue
            head = text.split("<omniProcessElements>", 1)[0]
            description = _first_xml_description(head) or _first_xml_description(text)
            mentions = list(object_re.findall(text))
            mentions.extend(_mentions_of(linked, directs, callers))
            endpoint = paths[0] if paths else (credentials[0] if credentials else "")
            hits.append(
                _Hit(
                    name=_omni_name(path, head),
                    origin="OmniStudio",
                    mechanisms=("Omni",),
                    description=description,
                    endpoint=endpoint[:180],
                    method=_method(text),
                    auth=_auth(text),
                    components=", ".join(linked) if linked else path.stem,
                    mentions=tuple(mentions),
                    direction=_direction(path.stem, description),
                )
            )
    return hits


def _linked_actions(actions: list[str], directs: dict[str, _Hit], callers: dict[str, tuple[str, ...]]) -> list[str]:
    linked: list[str] = []
    for action in actions:
        if action in directs or action in callers:
            if action not in linked:
                linked.append(action)
    return linked


def _mentions_of(actions: list[str], directs: dict[str, _Hit], callers: dict[str, tuple[str, ...]]) -> list[str]:
    names: list[str] = []
    for action in actions:
        if action in directs:
            names.append(action)
        names.extend(callers.get(action, ()))
    mentions: list[str] = []
    for name in names:
        if name in directs:
            mentions.extend(directs[name].mentions)
    return mentions


def _assign(hits: list[_Hit], squad_of: dict[str, tuple[str, ...]]) -> None:
    for hit in hits:
        hit.squads = tuple(_attribute(hit.mentions, squad_of))


def _attribute(mentions: tuple[str, ...] | list[str], squad_of: dict[str, tuple[str, ...]]) -> list[str]:
    counts: Counter[str] = Counter()
    order: list[str] = []
    for name in mentions:
        for squad in squad_of.get(name, ()):
            if squad not in counts:
                order.append(squad)
            counts[squad] += 1
    if not counts:
        return []
    best = max(counts.values())
    if len(order) == 1:
        return order
    if best == 1:
        return order[:2] if len(order) <= 2 else order[:1]
    return [squad for squad in order if counts[squad] == best or counts[squad] >= 2]


def _scan_descriptions(org: Path, objects_of: dict[str, tuple[str, ...]]) -> dict[str, list[tuple[str, str, str]]]:
    notes: dict[str, list[tuple[str, str, str]]] = {squad: [] for squad in objects_of}
    objects = org / "objects"
    if not objects.is_dir():
        return notes
    owner: dict[str, list[str]] = {}
    for squad, names in objects_of.items():
        for api in names:
            owner.setdefault(api, []).append(squad)
    for api, squads in owner.items():
        folder = objects / api
        if not folder.is_dir():
            continue
        candidates = [folder / f"{api}.object-meta.xml"]
        fields = folder / "fields"
        if fields.is_dir():
            candidates.extend(sorted(fields.glob("*.field-meta.xml")))
        for path in candidates:
            if not path.is_file():
                continue
            description = _xml_description(path, None if path.parent.name == "fields" else 30_000)
            if not description or not INTEREST_RE.search(description):
                continue
            field_name = path.name.split(".")[0] if path.parent.name == "fields" else api
            for squad in squads:
                if len(notes[squad]) < 80:
                    notes[squad].append((api, field_name, description[:300]))
    return notes


def _drafts(
    objects_of: dict[str, tuple[str, ...]],
    hits: list[_Hit],
    notes: dict[str, list[tuple[str, str, str]]],
    brief_dir: Path,
    mappings_dir: Path,
) -> tuple[_Draft, ...]:
    by_squad: dict[str, list[_Hit]] = {squad: [] for squad in objects_of}
    loose: list[_Hit] = []
    for hit in hits:
        if not hit.squads:
            loose.append(hit)
            continue
        for squad in hit.squads:
            by_squad.setdefault(squad, []).append(hit)
    names = sorted(by_squad, key=str.casefold)
    if loose:
        names.append(UNASSIGNED)
        by_squad[UNASSIGNED] = loose
    slugs: dict[str, str] = {}
    used: set[str] = set()
    for name in names:
        slug = _slug(name)
        candidate = slug
        number = 2
        while candidate.casefold() in used:
            candidate = f"{slug}_{number}"
            number += 1
        used.add(candidate.casefold())
        slugs[name] = candidate
    prefixes = _prefixes(names)
    drafts: list[_Draft] = []
    for name in names:
        hits_of = tuple(sorted(by_squad.get(name, []), key=lambda item: ( _group_key(item), item.name.casefold())))
        drafts.append(
            _Draft(
                squad=name,
                objects=objects_of.get(name, ()),
                hits=hits_of,
                fields=tuple(notes.get(name, ())),
                brief_path=brief_dir / f"brief_{slugs[name]}.md",
                workbook_path=mappings_dir / f"structure_{slugs[name]}.xlsx",
                prefix=prefixes[name],
            )
        )
    return tuple(drafts)


def _prefixes(names: list[str]) -> dict[str, str]:
    used: set[str] = set()
    found: dict[str, str] = {}
    for name in names:
        words = re.findall(r"[A-Za-z0-9]+", _ascii(name))
        letters = "".join(word[0] for word in words if word[0].isalpha()).upper()
        if len(letters) < 2:
            letters = ("".join(words).upper() + "XX")[:2]
        candidate = letters[:6]
        number = 0
        while candidate in used:
            number += 1
            suffix = _letter_suffix(number)
            candidate = (letters[: max(2, 6 - len(suffix))] + suffix)[:6]
        used.add(candidate)
        found[name] = candidate
    return found


def _letter_suffix(number: int) -> str:
    suffix = ""
    value = number
    while value:
        value, rest = divmod(value - 1, 26)
        suffix = chr(65 + rest) + suffix
    return suffix or "A"


def _write_brief(draft: _Draft) -> None:
    auth = tuple(dict.fromkeys(token for hit in draft.hits for token in hit.auth))
    legend = [LegendItem("line", css, label) for label, css in LEGEND_LINES]
    legend.extend(LegendItem("pill", _pill_css(token), token, "repéré dans le code") for token in auth)
    groups = _groups(draft)
    points = ["Le statut de ces interfaces est à confirmer : elles sont repérées dans le code et les descriptions."]
    if not draft.hits:
        points.append("Aucun appel Apex, Flow, OmniStudio, SMATCH ou WFS ne référence les objets de cette squad.")
    for api, field_name, description in draft.fields[:5]:
        if URL_RE.search(description) or "callout:" in description.casefold():
            points.append(f"La description de {api}.{field_name} signale un échange externe.")
    objects = ", ".join(draft.objects) if draft.objects else "aucun objet de la section dd_object_squad"
    intro = (
        f"Périmètre de la squad {draft.squad}. Objets : {objects}. "
        "Les interfaces sont repérées dans les classes Apex, les triggers, les flows, "
        "les procédures OmniStudio, les commentaires et les descriptions de métadonnées."
    )
    brief = Brief(
        eyebrow=draft.squad,
        title=f"Interfaces — {draft.squad}",
        intro=intro,
        legend=legend,
        docs_heading="Dossiers",
        docs=[],
        registry_heading="Registre",
        groups=groups,
        open_heading="Points ouverts",
        open_points=points,
        legend_explicit=True,
    )
    draft.brief_path.write_text(render_brief(brief), encoding="utf-8")


def _groups(draft: _Draft) -> list[Group]:
    if not draft.hits:
        return [Group("Aucune interface détectée", [])]
    grouped: dict[str, list[_Hit]] = {}
    for hit in draft.hits:
        grouped.setdefault(_group_key(hit), []).append(hit)
    order = [key for key in ("SMATCH", "WFS", "Apex", "Flow", "Omni") if key in grouped]
    groups: list[Group] = []
    number = 1
    for key in order:
        group = Group(GROUP_TITLES[key], [])
        for hit in grouped[key]:
            group.interfaces.append(
                Interface(
                    index=number,
                    codes=[f"{draft.prefix}-{number}"],
                    name=hit.name,
                    kind=_kind(hit),
                    direction=hit.direction,
                    channel=_channel(hit),
                    trigger=hit.description or hit.origin,
                    components=hit.components,
                    status="à confirmer",
                    group_title=GROUP_TITLES[key],
                )
            )
            number += 1
        groups.append(group)
    return groups


def _write_workbook(draft: _Draft) -> None:
    book = Workbook()
    default = book.active
    book.remove(default)
    bold = Font(bold=True)
    rows = {name: [] for name, _headers in SHEETS}
    rows["Mode d'emploi"] = [[
        f"Classeur produit à partir des métadonnées Salesforce et de la section dd_object_squad. "
        f"Il décrit les interfaces de la squad {draft.squad}."
    ]]
    rows["Paramètres d'extraction"] = [
        ["Formats du fichier produit", ""],
        ["Découpage du fichier", ""],
        ["Nombre de requêtes enchaînées", ""],
        ["Navette horaire", "non"],
        ["Lecture seule", "non"],
    ]
    rows["Questions en suspens"] = [[
        "1",
        draft.squad,
        "Confirmer le statut des interfaces détectées dans le code et les descriptions.",
        "",
        "",
    ]]
    service = next((hit for hit in draft.hits if hit.method or hit.endpoint), None)
    if service is not None:
        rows["Points de service"] = [
            ["Méthode", "", service.method],
            ["URL appelée", "", service.endpoint],
        ]
    for api, field_name, description in draft.fields:
        rows["Champs d'interface"].append([
            field_name,
            "",
            "description",
            api,
            "",
            api,
            "",
            "",
            "",
            description,
            "",
            api,
        ])
    if any("avis insee" in " ".join(hit.description for hit in draft.hits).casefold() or "avisinsee" in hit.description.casefold() for hit in draft.hits) or any(
        "avis insee" in note.casefold() or "avisinsee" in note.casefold() for _api, _field, note in draft.fields
    ):
        rows["Codes de document"].append(["Avis INSEE", "Avis INSEE", "", "", "", ""])
    for family in _families(draft.objects):
        rows["Familles"].append([family, "", "oui", "objets de la squad"])
    classes: list[str] = []
    for hit in draft.hits:
        if hit.origin in {"Classe Apex", "Trigger"} and hit.name not in classes:
            classes.append(hit.name)
        rows["Appels sortants"].append([
            hit.endpoint,
            "",
            hit.method,
            "",
            "",
            "",
            hit.description,
            _primary_object(hit),
        ])
    rows["Classes Apex"] = [[name] for name in classes]
    for name, headers in SHEETS:
        sheet = book.create_sheet(name[:31])
        if name == "Mode d'emploi":
            sheet.append(rows[name][0])
            continue
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = bold
        for row in rows[name]:
            sheet.append([_excel_text(value) for value in row])
    book.save(draft.workbook_path)


def _excel_text(value: str) -> str:
    if value[:1] in "=+-@":
        return " " + value
    return value


def _families(objects: tuple[str, ...]) -> list[str]:
    blob = " ".join(objects).casefold()
    found: list[str] = []
    if "sante" in blob or "health" in blob:
        found.append("Santé")
    if "prevoyance" in blob or "provident" in blob:
        found.append("Prévoyance")
    if "epargne" in blob:
        found.append("Épargne")
    return found


def _group_key(hit: _Hit) -> str:
    for key in MECHANISM_ORDER:
        if key in hit.mechanisms:
            return key
    return hit.mechanisms[0]


def _kind(hit: _Hit) -> str:
    if hit.endpoint.startswith("http") and not hit.method and "SMATCH" not in hit.mechanisms and "WFS" not in hit.mechanisms:
        return "URL"
    return "API"


def _channel(hit: _Hit) -> str:
    parts = list(hit.mechanisms)
    if hit.method:
        parts.append(hit.method)
    parts.extend(hit.auth)
    return " ".join(parts)


def _primary_object(hit: _Hit) -> str:
    if not hit.mentions:
        return ""
    counts = Counter(hit.mentions)
    return max(hit.mentions, key=lambda name: (counts[name], -hit.mentions.index(name)))


def _apex_description(text: str) -> str:
    match = DESCRIPTION_RE.search(text)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1).strip(" *"))[:240]


def _endpoint(text: str, routes: dict) -> str:
    keys = [key for key in dict.fromkeys(ROUTE_KEY_RE.findall(text)) if key in routes]
    if keys:
        route = routes[keys[0]]
        return (route.full_path or route.developer_name)[:180]
    callout = CALLOUT_RE.search(text)
    if callout:
        return callout.group(0).removeprefix("callout:")[:180]
    url = URL_RE.search(text)
    if url:
        return url.group(0).rstrip(".,);")[:180]
    path = PATH_RE.search(text)
    return path.group(0)[:180] if path else ""


def _method(text: str) -> str:
    match = METHOD_RE.search(text)
    return match.group(1) if match else ""


def _auth(text: str) -> tuple[str, ...]:
    folded = text.casefold()
    return tuple(label for label, needle in AUTH_TOKENS if needle in folded)


def _direction(name: str, description: str) -> str:
    blob = f"{name} {description}"
    if re.search(r"_IN\b|Inbound|\bentrante\b|\bentrant\b", blob, re.IGNORECASE):
        return "entrante"
    return "sortante"


def _xml_description(path: Path, limit: int | None) -> str:
    if not path.is_file():
        return ""
    if limit is None:
        chunk = path.read_text(encoding="utf-8", errors="replace")
    else:
        with path.open(encoding="utf-8", errors="replace") as handle:
            chunk = handle.read(limit)
    return _clean_description(_first_xml_description(chunk))


def _first_xml_description(text: str) -> str:
    match = XML_DESCRIPTION_RE.search(text)
    return match.group(1) if match else ""


def _clean_description(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(value)).strip()


def _remote_classes(text: str) -> list[str]:
    found: list[str] = []
    for left, right in REMOTE_RE.findall(text):
        name = left or right
        if name and name not in found:
            found.append(name)
    return found


def _capture(pattern: re.Pattern[str], text: str) -> list[str]:
    return [left or right for left, right in pattern.findall(text)]


def _omni_name(path: Path, head: str) -> str:
    match = re.search(r"<name>([^<]+)</name>", head)
    if match and match.group(1).strip():
        return match.group(1).strip()
    return path.stem


def _slug(name: str) -> str:
    cleaned = name.replace("(?)", " a confirmer").replace("?", "")
    cleaned = re.sub(r"[^\w()]+", "_", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"_?\(\)_?", "", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "squad"


def _ascii(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")


def _require_directory(path: Path, label: str) -> None:
    if not path.is_dir():
        raise FileNotFoundError(f"{label} : dossier introuvable ({path}).")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Crée un brief et un classeur de structure par squad.")
    parser.add_argument("--reglages", required=True, type=Path)
    parser.add_argument("--metadonnees", required=True, type=Path)
    parser.add_argument("--texte", required=True, type=Path)
    parser.add_argument("--tableaux", required=True, type=Path)
    args = parser.parse_args(argv)
    written = build_squad_sources(args.reglages, args.metadonnees, args.texte, args.tableaux)
    for item in written:
        print(f"{item.squad}\t{item.interface_count}\t{item.brief_path.name}\t{item.workbook_path.name}")


if __name__ == "__main__":
    main()
