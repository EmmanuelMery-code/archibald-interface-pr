"""Extraction des faits depuis les classeurs, OpenAPI et l'org Salesforce."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import load_workbook

NS = {"m": "http://soap.sforce.com/2006/04/metadata"}
ROUTE_KEY_RE = re.compile(r"['\"]([A-Z][A-Z0-9_]{3,})['\"]")
URL_MAPPING_RE = re.compile(r"urlMapping\s*=\s*'([^']+)'")
CAMEL_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*")


@dataclass
class Route:
    developer_name: str
    label: str
    base_path: str
    relative_path: str
    callout_type: str
    named_credential: str
    source: Path

    @property
    def full_path(self) -> str:
        base = self.base_path.rstrip("/")
        relative = self.relative_path if self.relative_path.startswith("/") else "/" + self.relative_path
        if not self.relative_path:
            return base
        return base + relative


@dataclass
class HomeLink:
    developer_name: str
    label: str
    action: str
    url: str
    source: Path


@dataclass
class EtlFacts:
    query_count: int = 0
    file_per_opportunity: bool = False
    has_json_column: bool = False
    has_csv_column: bool = False
    owen_risks: list[str] = field(default_factory=list)
    flowers_risks: list[str] = field(default_factory=list)
    hourly_shuttle: bool = False
    lecture: bool = False
    open_questions: list[str] = field(default_factory=list)


@dataclass
class BmcFacts:
    method_pj: str = ""
    method_vente: str = ""
    url_pj: str = ""
    url_vente: str = ""
    has_avis_insee: bool = False


@dataclass
class OpenApiFacts:
    title: str = ""
    version: str = ""
    paths: list[str] = field(default_factory=list)


@dataclass
class Evidence:
    files: list[str]
    routes: list[Route]
    routes_by_name: dict[str, Route]
    homepage: list[HomeLink]
    named_labels: dict[str, str]
    class_text: dict[str, str]
    class_routes: dict[str, list[str]]
    url_mappings: dict[str, str]
    mentions_sf_async: bool
    omni: bool
    score_host: str
    mapping_classes: set[str]
    mentions_avis_insee: bool
    families: list[str]
    etl: EtlFacts
    bmc: BmcFacts
    bmc_flux_api: OpenApiFacts
    bmc_pj_api: OpenApiFacts
    mh_context: OpenApiFacts
    org_classes: Path
    org_objects: Path
    org_metadata: Path
    org_named: Path
    org_external: Path

    def class_exists(self, name: str) -> bool:
        return (self.org_classes / f"{name}.cls").is_file()

    def object_exists(self, name: str) -> bool:
        return (self.org_objects / name).is_dir()

    def metadata_record_exists(self, type_name: str, record: str) -> bool:
        return (self.org_metadata / f"{type_name}.{record}.md-meta.xml").is_file()

    def prefix_exists(self, prefix: str) -> bool:
        for folder in (self.org_classes, self.org_named, self.org_external, self.org_metadata):
            if not folder.is_dir():
                continue
            if any(path.name.startswith(prefix) for path in folder.glob(prefix + "*")):
                return True
        return False


def _extend_unique(target: list[str], values: list[str]) -> None:
    for value in values:
        if value and value not in target:
            target.append(value)


def _merge_text(current: str, new: str) -> str:
    new = new.strip()
    if not new or new == current:
        return current
    if not current:
        return new
    parts = current.split(" · ")
    if new in parts:
        return current
    return f"{current} · {new}"


def _merge_etl(parts: list[EtlFacts]) -> EtlFacts:
    facts = EtlFacts()
    for item in parts:
        facts.query_count = max(facts.query_count, item.query_count)
        facts.file_per_opportunity = facts.file_per_opportunity or item.file_per_opportunity
        facts.has_json_column = facts.has_json_column or item.has_json_column
        facts.has_csv_column = facts.has_csv_column or item.has_csv_column
        facts.hourly_shuttle = facts.hourly_shuttle or item.hourly_shuttle
        facts.lecture = facts.lecture or item.lecture
        _extend_unique(facts.owen_risks, item.owen_risks)
        _extend_unique(facts.flowers_risks, item.flowers_risks)
        _extend_unique(facts.open_questions, item.open_questions)
    return facts


def _merge_bmc(parts: list[BmcFacts]) -> BmcFacts:
    facts = BmcFacts()
    for item in parts:
        facts.method_pj = _merge_text(facts.method_pj, item.method_pj)
        facts.method_vente = _merge_text(facts.method_vente, item.method_vente)
        facts.url_pj = _merge_text(facts.url_pj, item.url_pj)
        facts.url_vente = _merge_text(facts.url_vente, item.url_vente)
        facts.has_avis_insee = facts.has_avis_insee or item.has_avis_insee
    return facts


def load_evidence(sources) -> Evidence:
    files: list[str] = []

    def mark(path: Path) -> Path:
        if not path.exists():
            raise FileNotFoundError(f"Fichier ou dossier source introuvable : {path}")
        files.append(str(path))
        return path

    seen: set[Path] = set()

    def mark_once(path: Path) -> Path:
        resolved = path.resolve()
        if resolved in seen:
            if not path.exists():
                raise FileNotFoundError(f"Fichier ou dossier source introuvable : {path}")
            return path
        seen.add(resolved)
        return mark(path)

    for path in sources.brief:
        mark_once(path)
    etl_parts: list[EtlFacts] = []
    bmc_parts: list[BmcFacts] = []
    families: list[str] = []
    mapping_classes: set[str] = set()
    for path in sources.mappings:
        marked = mark_once(path)
        etl_parts.append(_read_etl(marked))
        bmc_parts.append(_read_bmc(marked))
        for family in _read_families(marked):
            if family not in families:
                families.append(family)
        mapping_classes.update(_read_class_mentions(marked))
    etl = _merge_etl(etl_parts)
    bmc = _merge_bmc(bmc_parts)
    bmc_flux_api = _optional_openapi(sources.openapi_bmc_flux, mark)
    bmc_pj_api = _optional_openapi(sources.openapi_bmc_pj, mark)
    mh_context = _optional_openapi(sources.openapi_mhcontext, mark)

    org_metadata = mark(sources.org_metadata)
    org_classes = mark(sources.org_classes)
    org_objects = mark(sources.org_objects)
    org_named = _mark_optional_dir(sources.org_named, mark)
    org_external = _mark_optional_dir(sources.org_external, mark)
    if sources.org_omni.exists():
        mark(sources.org_omni)

    routes = _read_routes(org_metadata, files)
    homepage = _read_homepage(org_metadata, files)
    named_labels = _read_named_credentials(
        [sources.named_ciam, sources.named_apim, sources.named_entra],
        files,
    )
    score_host = _read_score_host(sources.remote_score, sources.org_remote, files)

    return Evidence(
        files=files,
        routes=routes,
        routes_by_name={route.developer_name: route for route in routes},
        homepage=homepage,
        named_labels=named_labels,
        class_text={},
        class_routes={},
        url_mappings={},
        mentions_sf_async=False,
        omni=sources.org_omni.exists(),
        score_host=score_host,
        mapping_classes=mapping_classes,
        mentions_avis_insee=False,
        families=families,
        etl=etl,
        bmc=bmc,
        bmc_flux_api=bmc_flux_api,
        bmc_pj_api=bmc_pj_api,
        mh_context=mh_context,
        org_classes=org_classes,
        org_objects=org_objects,
        org_metadata=org_metadata,
        org_named=org_named,
        org_external=org_external,
    )


def attach_classes(evidence: Evidence, names: set[str]) -> None:
    """Lit les classes citées et celles du même préfixe qui portent une clé de route."""
    wanted = set(names)
    wanted.update({"ApimServices", "EntraCustomAuthProvider"})
    expanded: set[str] = set()
    for name in sorted(wanted):
        expanded.add(name)
        stem = _class_stem(name)
        if len(stem) < 8:
            continue
        for path in evidence.org_classes.glob(stem + "*.cls"):
            if path.name.endswith("_TST.cls"):
                continue
            expanded.add(path.stem)
    texts: dict[str, str] = {}
    routes: dict[str, list[str]] = {}
    mappings: dict[str, str] = {}
    sf_async = False
    avis = False
    for name in sorted(expanded):
        path = evidence.org_classes / f"{name}.cls"
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        evidence.files.append(str(path))
        texts[name] = text
        keys = [key for key in ROUTE_KEY_RE.findall(text) if key in evidence.routes_by_name]
        if keys:
            routes[name] = list(dict.fromkeys(keys))
        mapping = URL_MAPPING_RE.search(text)
        if mapping:
            mappings[name] = mapping.group(1)
        if "SF_Async__c" in text:
            sf_async = True
        if "avisinsee" in text.casefold() or "avis insee" in text.casefold():
            avis = True
    evidence.class_text = texts
    evidence.class_routes = routes
    evidence.url_mappings = mappings
    evidence.mentions_sf_async = sf_async
    evidence.mentions_avis_insee = avis


def routes_for_classes(evidence: Evidence, class_names: list[str]) -> list[Route]:
    keys: list[str] = []
    for name in class_names:
        stem = _class_stem(name)
        for class_name, class_keys in evidence.class_routes.items():
            if class_name == name or (len(stem) >= 8 and class_name.startswith(stem)):
                keys.extend(class_keys)
    ordered = list(dict.fromkeys(keys))
    return [evidence.routes_by_name[key] for key in ordered if key in evidence.routes_by_name]


def _class_stem(name: str) -> str:
    parts = CAMEL_RE.findall(name)
    if len(parts) >= 2:
        return "".join(parts[:2])
    return name


def _read_class_mentions(path: Path) -> set[str]:
    pattern = re.compile(r"\b([A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]+)+)\b")
    workbook = load_workbook(path, read_only=True, data_only=True)
    found: set[str] = set()
    try:
        names = workbook.sheetnames
        if _is_structure_book(workbook):
            names = [name for name in names if name.casefold() == "classes apex"]
        for name in names:
            if name.upper().startswith("OLD"):
                continue
            for row in workbook[name].iter_rows(values_only=True):
                for cell in row:
                    if isinstance(cell, str):
                        found.update(pattern.findall(cell))
    finally:
        workbook.close()
    return found


def _metadata_values(path: Path) -> dict[str, str]:
    root = ET.parse(path).getroot()
    values: dict[str, str] = {}
    label = root.findtext("m:label", default="", namespaces=NS)
    values["label"] = label or ""
    for node in root.findall("m:values", NS):
        field_name = node.findtext("m:field", default="", namespaces=NS)
        field_value = node.findtext("m:value", default="", namespaces=NS) or ""
        if field_name:
            values[field_name] = field_value
    return values


def _read_routes(folder: Path, files: list[str]) -> list[Route]:
    routes: list[Route] = []
    for path in sorted(folder.glob("WsEndpointRoute.*.md-meta.xml")):
        files.append(str(path))
        values = _metadata_values(path)
        match = re.match(r"WsEndpointRoute\.(.+)\.md-meta\.xml$", path.name)
        developer_name = match.group(1) if match else path.stem
        routes.append(
            Route(
                developer_name=developer_name,
                label=values.get("label", ""),
                base_path=values.get("BasePath__c", ""),
                relative_path=values.get("RelativePath__c", ""),
                callout_type=values.get("CalloutType__c", ""),
                named_credential=values.get("NamedCredential__c", ""),
                source=path,
            )
        )
    return routes


def _read_homepage(folder: Path, files: list[str]) -> list[HomeLink]:
    links: list[HomeLink] = []
    for path in sorted(folder.glob("HomePageLinkConfig.*.md-meta.xml")):
        files.append(str(path))
        values = _metadata_values(path)
        match = re.match(r"HomePageLinkConfig\.(.+)\.md-meta\.xml$", path.name)
        links.append(
            HomeLink(
                developer_name=match.group(1) if match else path.stem,
                label=values.get("LinkLabel__c") or values.get("label", ""),
                action=values.get("TypeAction__c", ""),
                url=values.get("UrlLink__c", ""),
                source=path,
            )
        )
    return links


def _credential_name(path: Path) -> str:
    suffix = ".namedCredential-meta.xml"
    if path.name.endswith(suffix):
        return path.name[: -len(suffix)]
    return path.stem


def _mark_optional_dir(path: Path, mark) -> Path:
    """Dossier de preuve : son absence laisse l'intégration sans cette source."""

    if path.is_dir():
        return mark(path)
    return path


def _read_named_credentials(paths: list[Path | None], files: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for path in paths:
        if path is None or not path.is_file():
            continue
        files.append(str(path))
        root = ET.parse(path).getroot()
        label = root.findtext("m:label", default="", namespaces=NS) or path.stem
        labels[_credential_name(path)] = label
    return labels


def _read_score_host(explicit: Path | None, folder: Path, files: list[str]) -> str:
    candidates = [explicit] if explicit is not None and explicit.is_file() else []
    if not candidates and folder.is_dir():
        candidates = sorted(folder.glob("*.remoteSite-meta.xml"))
    for path in candidates:
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"<url>([^<]+)</url>", text)
        if match and "score" in match.group(1).casefold():
            files.append(str(path))
            return urlparse(match.group(1)).netloc
    return ""


def _sheet(workbook, predicate) -> object | None:
    for name in workbook.sheetnames:
        if predicate(name):
            return workbook[name]
    return None


def _rows(worksheet) -> list[tuple]:
    if worksheet is None:
        return []
    return [tuple(row) for row in worksheet.iter_rows(values_only=True)]


def _norm_label(value: str) -> str:
    return value.casefold().replace("’", "'").replace("´", "'")


def _text(value) -> str:
    return "" if value is None else str(value).replace("\n", " ").strip()


def _is_structure_book(workbook) -> bool:
    names = {name.casefold() for name in workbook.sheetnames}
    return "paramètres d'extraction" in names or "parametres d'extraction" in names


def _column(header: tuple, *parts: str) -> int:
    cells = [_norm_label(_text(cell)) for cell in header]
    for part in parts:
        needle = _norm_label(part)
        for index, cell in enumerate(cells):
            if needle in cell:
                return index
    return -1


def _cell(row: tuple, index: int) -> str:
    if index < 0 or index >= len(row):
        return ""
    return _text(row[index])


def _yes(value: str) -> bool:
    return value.casefold() in {"oui", "o", "yes", "true"}


def _query_count(value: str) -> int:
    span = re.search(r"(\d+)\s*à\s*(\d+)", value)
    if span:
        return int(span.group(2))
    numbers = [int(item) for item in re.findall(r"\d+", value)]
    return max(numbers) if numbers else 0


def _etl_from_structure(workbook) -> EtlFacts:
    facts = EtlFacts()
    params = _rows(_sheet(workbook, lambda name: "extraction" in name.casefold() and "param" in name.casefold()))
    if params:
        label_index = _column(params[0], "indication")
        value_index = _column(params[0], "valeur")
        for row in params[1:]:
            label = _norm_label(_cell(row, label_index))
            content = _cell(row, value_index)
            if "format" in label:
                facts.has_json_column = "json" in content.casefold()
                facts.has_csv_column = "csv" in content.casefold()
            if "découpage" in label or "decoupage" in label:
                facts.file_per_opportunity = "un fichier par" in content.casefold()
            if "requête" in label or "requete" in label:
                facts.query_count = _query_count(content)
            if "navette" in label:
                facts.hourly_shuttle = _yes(content)
            if "lecture" in label:
                facts.lecture = _yes(content)
    filters = _rows(_sheet(workbook, lambda name: "filtre" in name.casefold()))
    if filters:
        label_index = _column(filters[0], "libellé", "libelle")
        scope_index = _column(filters[0], "périmètre", "perimetre")
        value_index = _column(filters[0], "valeur")
        for row in filters[1:]:
            label = _norm_label(_cell(row, label_index))
            scope = _norm_label(_cell(row, scope_index))
            if not label.startswith("risque de l'opportunity"):
                continue
            words = re.findall(r"[A-Za-z]+", _cell(row, value_index))
            sante = any(token in scope for token in ("santé", "sante", "prévoyance", "prevoyance")) or "(owen)" in label
            epargne = any(token in scope for token in ("épargne", "epargne")) or "(flowers)" in label
            if sante:
                facts.owen_risks = words
            if epargne:
                facts.flowers_risks = words
    questions = _rows(_sheet(workbook, lambda name: name.strip().lower().startswith("question")))
    if questions:
        question_index = _column(questions[0], "question")
        answer_index = _column(questions[0], "réponse", "reponse")
        for row in questions[1:]:
            question = _cell(row, question_index)
            answer = _cell(row, answer_index)
            if question and not answer:
                facts.open_questions.append(question)
            if "navette" in question.casefold() and "heure" in question.casefold():
                facts.hourly_shuttle = True
            if "lecture" in question.casefold():
                facts.lecture = True
    return facts


def _bmc_from_structure(workbook) -> BmcFacts:
    facts = BmcFacts()
    points = _rows(_sheet(workbook, lambda name: "service" in name.casefold()))
    if points:
        label_index = _column(points[0], "élément", "element")
        pj_index = _column(points[0], "pièce", "piece")
        vente_index = _column(points[0], "vente")
        for row in points[1:]:
            label = _cell(row, label_index)
            if label.startswith("Méthode"):
                facts.method_pj = _cell(row, pj_index)
                facts.method_vente = _cell(row, vente_index)
            if label.lower().startswith("url"):
                facts.url_pj = _cell(row, pj_index)
                facts.url_vente = _cell(row, vente_index)
    codes = _sheet(workbook, lambda name: "code" in name.casefold())
    blob = " ".join(_text(cell) for row in _rows(codes) for cell in row).casefold()
    facts.has_avis_insee = "avisinsee" in blob or "avis insee" in blob
    return facts


def _families_from_structure(workbook) -> list[str]:
    rows = _rows(_sheet(workbook, lambda name: name.casefold() == "familles"))
    if not rows:
        return []
    family_index = _column(rows[0], "famille")
    kept_index = _column(rows[0], "reprise")
    found: list[str] = []
    for row in rows[1:]:
        if kept_index >= 0 and _norm_label(_cell(row, kept_index)) != "oui":
            continue
        family = _cell(row, family_index)
        if family in {"Santé", "Prévoyance", "Épargne"} and family not in found:
            found.append(family)
    return found


def _read_etl(path: Path) -> EtlFacts:
    workbook = load_workbook(path, read_only=True, data_only=True)
    facts = EtlFacts()
    try:
        if _is_structure_book(workbook):
            return _etl_from_structure(workbook)
        etl_sheet = _sheet(workbook, lambda name: name.strip().upper() == "ETL")
        criteria = _sheet(workbook, lambda name: name.strip().lower().startswith("crit"))
        questions = _sheet(workbook, lambda name: name.strip().lower().startswith("question"))
        etl_rows = _rows(etl_sheet)
        if etl_rows:
            header = " ".join(_text(cell) for cell in etl_rows[0])
            count = re.search(r"(\d+)\s*à\s*(\d+)", header)
            if count:
                facts.query_count = int(count.group(2))
            facts.has_json_column = "json" in header.casefold()
            facts.has_csv_column = "csv" in header.casefold()
            for row in etl_rows[1:4]:
                banner = _text(row[0]) if row else ""
                if "un fichier par" in banner.casefold():
                    facts.file_per_opportunity = True
        for row in _rows(criteria)[1:]:
            label = _norm_label(_text(row[0]))
            value = _text(row[4]) if len(row) > 4 else ""
            if label.startswith("risque de l'opportunity") and "(owen)" in label:
                facts.owen_risks = re.findall(r"[A-Za-z]+", value)
            if label.startswith("risque de l'opportunity") and "(flowers)" in label:
                facts.flowers_risks = re.findall(r"[A-Za-z]+", value)
        for row in _rows(questions)[1:]:
            question = _text(row[2]) if len(row) > 2 else ""
            answer = _text(row[4]) if len(row) > 4 else ""
            if question and not answer:
                facts.open_questions.append(question)
            if "navette" in question.casefold() and "heure" in question.casefold():
                facts.hourly_shuttle = True
            if "lecture" in question.casefold():
                facts.lecture = True
        blob = " ".join(_text(cell) for row in etl_rows for cell in row).casefold()
        if "lecture" in blob:
            facts.lecture = True
    finally:
        workbook.close()
    return facts


def _read_bmc(path: Path) -> BmcFacts:
    workbook = load_workbook(path, read_only=True, data_only=True)
    facts = BmcFacts()
    try:
        if _is_structure_book(workbook):
            return _bmc_from_structure(workbook)
        sheet = _sheet(workbook, lambda name: "synth" in name.casefold())
        for row in _rows(sheet):
            label = _text(row[0])
            if label.startswith("Méthode"):
                facts.method_pj = _text(row[1]) if len(row) > 1 else ""
                facts.method_vente = _text(row[2]) if len(row) > 2 else ""
            if label.lower().startswith("url"):
                facts.url_pj = _text(row[1]) if len(row) > 1 else ""
                facts.url_vente = _text(row[2]) if len(row) > 2 else ""
        codes = _sheet(workbook, lambda name: "code" in name.casefold())
        blob = " ".join(_text(cell) for row in _rows(codes) for cell in row).casefold()
        facts.has_avis_insee = "avisinsee" in blob or "avis insee" in blob
    finally:
        workbook.close()
    return facts


def _read_families(path: Path) -> list[str]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if _is_structure_book(workbook):
            return _families_from_structure(workbook)
        found: list[str] = []
        for name in workbook.sheetnames:
            first = name.strip().split()[0]
            if first in {"Santé", "Prévoyance", "Épargne"} and first not in found:
                found.append(first)
        return found
    finally:
        workbook.close()


def _optional_openapi(path: Path | None, mark) -> OpenApiFacts:
    if path is None or not path.is_file():
        return OpenApiFacts()
    return _read_openapi(mark(path))


def _read_openapi(path: Path) -> OpenApiFacts:
    payload = json.loads(path.read_text(encoding="utf-8"))
    info = payload.get("info") or {}
    paths = payload.get("paths") or {}
    return OpenApiFacts(
        title=str(info.get("title") or ""),
        version=str(info.get("version") or ""),
        paths=list(paths),
    )
