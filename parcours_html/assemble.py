"""Assemblage du registre et de la planche à partir du brief et des faits extraits."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from parcours_html.brief import Brief, Interface
from parcours_html.extract import Evidence, Route, attach_classes, routes_for_classes
from parcours_html.textutil import clip, fold

STANDARD_OBJECTS = {
    "Account",
    "Asset",
    "Campaign",
    "Case",
    "Contact",
    "Contract",
    "Lead",
    "Opportunity",
    "OpportunityLineItem",
    "Order",
    "PricebookEntry",
    "Product2",
    "Quote",
    "QuoteLineItem",
    "User",
}
TOKEN_RE = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*|[A-Za-z_][A-Za-z0-9_]*\*?"
)
CLASS_RE = re.compile(r"[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]+)+")
FLOW_ORDER = (
    "fasst-maj",
    "fasst-out",
    "fasst-derog",
    "fasst-ccn",
    "kbis",
    "bmc",
    "ged",
    "s3",
    "owen-api",
)
SHORT_OBJECTS = {"QuoteLineItem": "QLI", "OpportunityLineItem": "OLI"}
GENERIC_LAST = {"oauth", "auth", "token", "jeton", "resultat", "iframe"}
DROP_SEGMENTS = {"adfs", "service", "transverse", "multicanal", "gestion", "api"}


@dataclass
class Box:
    title: str
    lines: list[str] = field(default_factory=list)
    href: str = ""


@dataclass
class FlowModule:
    key: str
    title: str
    subtitle: str
    role: str
    target: Box | None
    chips: list[str]
    caption: str
    wires: list[str]
    future_note: str
    interfaces: list[Interface]
    href: str = ""


@dataclass
class Consumer:
    key: str
    title: str
    lines: list[str]
    arrow_label: str
    href: str = ""


@dataclass
class EtlBand:
    title: str
    lines: list[str]
    transport_title: str
    transport_lines: list[str]
    bulk_label: str
    consumers: list[Consumer]
    href: str = ""


@dataclass
class Diagram:
    users: Box
    adfs: Box
    ciam: Box
    auth_labels: dict[str, str]
    sf_title: str
    sf_subtitle: str
    apim_title: str
    apim_subtitle: str
    modules: list[FlowModule]
    url_items: list[str]
    url_subtitle: str
    etl: EtlBand | None
    fasst_loop: bool
    get_hook: bool
    get_hook_lines: list[str]
    apim_href: str = ""
    url_href: str = ""


@dataclass
class Page:
    brief: Brief
    diagram: Diagram
    files: list[str]


def build_page(brief: Brief, evidence: Evidence) -> Page:
    cited = _cited_class_names(brief)
    cited.update(name for name in evidence.mapping_classes if evidence.class_exists(name))
    attach_classes(evidence, cited)
    _confirm_statuses(brief, evidence)
    return Page(brief=brief, diagram=build_diagram(brief, evidence), files=list(dict.fromkeys(evidence.files)))


def build_diagram(brief: Brief, evidence: Evidence) -> Diagram:
    lanes: dict[str, list[Interface]] = {}
    order: list[str] = []
    for interface in brief.interfaces():
        key = _lane_key(interface)
        if key not in lanes:
            lanes[key] = []
            order.append(key)
        lanes[key].append(interface)

    flow_keys = [key for key in order if not key.startswith("etl-") and key != "links"]
    flow_keys.sort(key=lambda key: (0, FLOW_ORDER.index(key)) if key in FLOW_ORDER else (1, order.index(key)))

    modules: list[FlowModule] = []
    for key in flow_keys:
        modules.append(_flow_module(key, lanes[key], evidence, lanes))
    if "links" in lanes:
        modules.append(_links_module(lanes["links"], evidence))
    if _needs_socle(brief, evidence):
        modules.append(_socle_module(evidence))

    return Diagram(
        users=_users_box(brief),
        adfs=_adfs_box(brief, evidence),
        ciam=_ciam_box(brief, evidence),
        auth_labels=_auth_labels(evidence),
        sf_title=_salesforce_title(brief),
        sf_subtitle=_salesforce_subtitle(brief, evidence),
        apim_title=_apim_title(brief),
        apim_subtitle=_apim_subtitle(evidence),
        modules=modules,
        url_items=_url_items(lanes, evidence),
        url_subtitle=_url_subtitle(evidence),
        etl=_etl_band(lanes, evidence, brief),
        fasst_loop="fasst-maj" in lanes and "fasst-out" in lanes,
        get_hook="owen-api" in lanes and "etl-owen" in lanes,
        get_hook_lines=_get_hook_lines(lanes.get("owen-api", []), evidence),
    )


def _lane_key(interface: Interface) -> str:
    name = interface.name.upper()
    if interface.kind == "ETL":
        if "FLOWER" in name:
            return "etl-flowers"
        if "OWEN" in name:
            return "etl-owen"
        return "etl-" + fold(interface.name).replace(" ", "-")
    if interface.kind == "URL" and interface.channel.strip().casefold() == "lien":
        return "links"
    if name.startswith("GED"):
        return "ged"
    if "KBIS" in name or "SCORE" in name:
        return "kbis"
    if "BMC" in name or "BMC" in interface.group_title.upper().split():
        return "bmc"
    if name.startswith("S3"):
        return "s3"
    if "DEROG" in fold(name).upper():
        return "fasst-derog"
    if "OWEN" in name:
        return "owen-api"
    if interface.kind == "MOM" or name.startswith("MAJ"):
        return "fasst-maj"
    if "HUB" in name and "CCN" in name:
        return "fasst-ccn"
    if "FASST" in name:
        return "fasst-out"
    return "flow-" + fold(interface.name).replace(" ", "-")[:24]


def _flow_module(key: str, interfaces: list[Interface], evidence: Evidence, lanes: dict[str, list[Interface]]) -> FlowModule:
    routes = _routes_of(interfaces, evidence)
    return FlowModule(
        key=key,
        title=_flow_title(key, interfaces, evidence, routes),
        subtitle=_flow_subtitle(key, interfaces, evidence),
        role="flow",
        target=_target_box(key, interfaces, evidence, routes, lanes),
        chips=_chips(interfaces, routes),
        caption=_caption(key, interfaces, routes, evidence),
        wires=_wires(interfaces),
        future_note=_future_note(interfaces),
        interfaces=interfaces,
    )


def _links_module(interfaces: list[Interface], evidence: Evidence) -> FlowModule:
    return FlowModule(
        key="links",
        title="Liens utiles / débranchements URL",
        subtitle=_links_subtitle(interfaces, evidence),
        role="links",
        target=None,
        chips=[],
        caption="",
        wires=[],
        future_note="",
        interfaces=interfaces,
    )


def _socle_module(evidence: Evidence) -> FlowModule:
    parts = []
    if "ApimServices" in evidence.class_text:
        parts.append("ApimServices")
    if evidence.routes:
        parts.append("WsEndpointRoute__mdt")
    if evidence.mentions_sf_async:
        parts.append("SF_Async__c")
    return FlowModule(
        key="socle",
        title="Socle d'appel sortant",
        subtitle=" · ".join(parts),
        role="socle",
        target=None,
        chips=[],
        caption="",
        wires=[],
        future_note="",
        interfaces=[],
    )


def _needs_socle(brief: Brief, evidence: Evidence) -> bool:
    if "ApimServices" not in evidence.class_text:
        return False
    blob = " ".join(interface.channel for interface in brief.interfaces())
    return "APIM" in blob.upper() or bool(evidence.routes)


def _flow_title(key: str, interfaces: list[Interface], evidence: Evidence, routes: list[Route]) -> str:
    if key == "fasst-maj":
        families = [_short_family(name) for name in evidence.families]
        if families:
            return f"MAJ parcours depuis FASST ({', '.join(families)})"
    if key == "fasst-out":
        return "FASST : " + " et ".join(_action_phrase(interface, ["FASST"], index) for index, interface in enumerate(interfaces))
    if key == "fasst-ccn":
        return "FASST CCN"
    if key == "fasst-derog":
        return "FASST : callback dérogation"
    if key == "s3":
        return "S3 : documents hors GED"
    if key == "kbis" and any("documentsentreprise" in route.base_path.casefold() for route in routes):
        return "Kbis / documents entreprise"
    if key == "bmc":
        for interface in interfaces:
            if interface.trigger.casefold().startswith("envoi en gestion"):
                return "Envoi en gestion BMC"
    if key == "ged":
        return interfaces[0].name.split("·")[0].strip()
    if key == "owen-api" and "·" in interfaces[0].name:
        system, _, action = interfaces[0].name.partition("·")
        return f"{action.strip()} ({system.strip()})"
    if len(interfaces) == 1:
        return interfaces[0].name
    return " · ".join(interface.name for interface in interfaces)


def _action_phrase(interface: Interface, system_words: list[str], index: int) -> str:
    text = re.sub(r"\([^)]*\)", " ", interface.name)
    text = re.sub(r"[·|/]", " ", text)
    for word in system_words:
        text = re.sub(rf"\b{re.escape(word)}\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(dans|depuis|pour|avec)\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" :-")
    blob_words = re.findall(r"[A-Za-zÀ-ÿ]{4,}", f"{interface.trigger} {interface.channel} {interface.name}")
    expanded: list[str] = []
    for part in text.split():
        longer = next(
            (
                word
                for word in blob_words
                if fold(word).startswith(fold(part)) and len(fold(word)) > len(fold(part))
            ),
            part,
        )
        expanded.append(longer)
    phrase = " ".join(expanded)
    if not phrase:
        return interface.name
    if index == 0:
        words = phrase.split()
        return " ".join([words[0]] + [word.lower() for word in words[1:]])
    return phrase[0].lower() + phrase[1:]


def _flow_subtitle(key: str, interfaces: list[Interface], evidence: Evidence) -> str:
    if key == "ged":
        trigger = interfaces[0].trigger[:1].lower() + interfaces[0].trigger[1:] if interfaces[0].trigger else ""
        classes = _first_classes(interfaces)
        return " · ".join(part for part in (trigger, " · ".join(classes[:1])) if part)
    if key == "owen-api":
        classes = _first_classes(interfaces)
        mapping = ""
        for name in _class_tokens(interfaces):
            if name in evidence.url_mappings:
                mapping = "GET /services/apexrest" + evidence.url_mappings[name]
                break
        head = classes[0] if classes else ""
        return " · ".join(part for part in (head, mapping) if part)
    if key == "fasst-maj":
        return " · ".join(_object_tokens(interfaces[0].components))
    classes = _first_classes(interfaces)
    limit = 2 if len(interfaces) == 1 else 1
    if len(interfaces) > 1:
        picked: list[str] = []
        for interface in interfaces:
            own = _first_classes([interface])
            if own:
                picked.append(own[0])
        classes = picked
    else:
        classes = classes[:limit]
    return " · ".join(classes)


def _links_subtitle(interfaces: list[Interface], evidence: Evidence) -> str:
    tokens: list[str] = []
    for interface in interfaces:
        for token in TOKEN_RE.findall(interface.components):
            if "." in token:
                left, right = token.split(".", 1)
                if evidence.object_exists(left + "__mdt"):
                    tokens.append(left + "__mdt")
                if right.endswith("__c"):
                    tokens.append(right)
            elif evidence.object_exists(token + "__mdt"):
                tokens.append(token + "__mdt")
    unique = list(dict.fromkeys(tokens))
    return " · ".join(unique[:3])


def _target_box(
    key: str,
    interfaces: list[Interface],
    evidence: Evidence,
    routes: list[Route],
    lanes: dict[str, list[Interface]],
) -> Box | None:
    if key == "owen-api":
        return None
    channel = " ".join(interface.channel for interface in interfaces)
    trigger = " ".join(interface.trigger for interface in interfaces)
    if key == "fasst-maj":
        chain = re.search(r"((?:[A-Za-zÀ-ÿ]+ → )+[A-Za-zÀ-ÿ]+)", channel)
        title = "MOM → Orchestrateur"
        if chain:
            parts = [part.strip() for part in chain.group(1).split("→")]
            if len(parts) >= 3:
                title = f"{parts[1]} → {parts[2]}"
        subtitle = "External ID"
        if "étape" in trigger.casefold() and "parcours" in trigger.casefold():
            subtitle = "événements ordonnés par parcours · External ID"
        return Box(title, [subtitle])
    if key == "fasst-out":
        sibling = " ".join(interface.trigger for interface in lanes.get("fasst-maj", []))
        subtitle = "redirection vers FASST"
        if sibling.casefold().startswith("événement"):
            rest = re.sub(r"^événement\s+fasst\s+", "", sibling, flags=re.IGNORECASE)
            rest = rest.replace("à chaque étape", "par étape")
            subtitle = "publie un événement " + rest[:1].lower() + rest[1:]
        return Box("FASST", [subtitle])
    if key == "fasst-derog":
        return Box("FASST", ["retour de dérogation"])
    if key == "s3":
        return Box("S3 · documents hors GED", ["mode d'échange à définir"])
    if key == "fasst-ccn":
        path = _first_code(channel) or "/checkcontexttoken"
        return Box("FASST Hub CCN", [f"échange de jetons puis redirection {path}"])
    if key == "kbis":
        bits = ["Kbis"]
        if evidence.bmc.has_avis_insee or evidence.mentions_avis_insee:
            bits[0] = "Kbis, avis INSEE"
        detail = "PDF lu en direct" if "pdf" in channel.casefold() else ""
        if evidence.score_host:
            detail = (detail + " (Remote Site)").strip()
        subtitle = " · ".join(part for part in (bits[0], detail) if part)
        return Box("Score & Décisions" if evidence.score_host else "Score & D", [subtitle])
    if key == "bmc":
        return Box("BMC", ["flux de vente + pièces jointes → gestion"])
    if key == "ged":
        parts = ["accès document par URL"]
        future = [interface for interface in interfaces if interface.status.casefold().startswith("à venir")]
        if future:
            signature = re.search(r"signature\s+(\S+)", future[0].trigger, re.IGNORECASE)
            who = signature.group(1).strip(".,") if signature else ""
            deposit = "dépôt KBIS" + (f" à la signature {who}" if who else "")
            parts.append(deposit)
        return Box("GED", [" · ".join(parts)])
    title = interfaces[0].name.split("·")[0].strip()
    return Box(title, [clip(channel, 70)])


def _chips(interfaces: list[Interface], routes: list[Route]) -> list[str]:
    channel = " ".join(interface.channel for interface in interfaces)
    chips: list[str] = []
    if re.search(r"bearer", channel, re.IGNORECASE):
        chips.append("Bearer token")
    if re.search(r"flexiproduct|(?<!\w)oauth(?!\w)", channel, re.IGNORECASE) or any(
        "flexiproduct" in route.base_path.casefold() for route in routes
    ):
        chips.append("OAuth AM")
    if re.search(r"\bADFS\b", channel) or any(route.base_path.startswith("/adfs/") for route in routes):
        chips.append("ADFS")
    if re.search(r"\bCIAM\b", channel) or any(route.base_path.startswith("/service/") for route in routes):
        chips.append("CIAM")
    if not chips and any(interface.direction == "entrante" and "OWEN" in interface.name.upper() for interface in interfaces):
        chips.append("appel OWEN")
    return chips


def _caption(key: str, interfaces: list[Interface], routes: list[Route], evidence: Evidence) -> str:
    channel = " ".join(interface.channel for interface in interfaces)
    if "composite graph" in channel.casefold():
        version = _version_in(channel) or "v66.0"
        upsert = " · upsert" if "upsert" in channel.casefold() else ""
        return f"composite/graph {version}{upsert}"
    if key == "owen-api":
        described = " ".join(f"{item.channel} {item.trigger}" for item in interfaces).casefold()
        if "consultation unitaire" in described:
            return "consultation unitaire"
        return "appel OWEN"
    visible = [route for route in routes if route.relative_path.strip("/") != "checkcontexttoken"]
    if visible:
        labels = [label for label in dict.fromkeys(_compact_route(route, channel) for route in visible) if label]
        if key == "bmc":
            labels = [label for label in labels if _openapi_allows(label, evidence)]
        caption = " · ".join(labels)
        if len(labels) > 1 and all(label.startswith("oft/") for label in labels):
            caption = "oft/" + " · ".join(label.split("/", 1)[1] for label in labels)
        elif any("/bmc/" in route.base_path for route in visible) and caption and not caption.startswith("bmc/"):
            caption = "bmc/" + caption
        return caption
    if any(interface.kind == "URL" for interface in interfaces):
        return "hors APIM · navigateur"
    return ""


def _compact_route(route: Route, channel: str) -> str:
    raw = [segment for segment in route.base_path.strip("/").split("/") if segment]
    version = next((segment for segment in raw if re.fullmatch(r"v\d+", segment)), "")
    segments = []
    for segment in raw:
        if segment.casefold() in DROP_SEGMENTS or re.fullmatch(r"v\d+", segment):
            continue
        if segment.casefold().endswith("prod") and segment[:-4].casefold() in channel.casefold():
            segment = segment[:-4]
        segments.append(segment)
    if not segments:
        return route.relative_path.strip("/")
    last = segments[-1]
    relative = route.relative_path.strip("/").split("/")[-1] if route.relative_path else ""
    if last.casefold() in {"flux", "fluxpj"}:
        return f"{last} {version}".strip()
    if last.casefold() == "oauth" and len(segments) >= 2:
        return f"{segments[0]}/{segments[-2]}"
    if last.casefold() in GENERIC_LAST:
        useful = [segment for segment in segments if segment.casefold() != "api"]
        label = "/".join(useful[-2:])
        if relative == "token":
            return f"{label}/{relative}"
        return label
    if len(segments) >= 2 and segments[0].casefold() in {"am", "oft", "ext", "crm"}:
        label = f"{segments[0]}/{last}"
    else:
        label = last
    if version and "document" in last.casefold():
        return f"{label}/{version}"
    return label


def _wires(interfaces: list[Interface]) -> list[str]:
    active = [interface for interface in interfaces if not interface.status.casefold().startswith("à venir")]
    future = [interface for interface in interfaces if interface.status.casefold().startswith("à venir")]
    wires: list[str] = []
    if any(interface.kind == "URL" for interface in active):
        wires.append("redir")
    elif any(interface.direction == "entrante" for interface in active):
        wires.append("inbound")
    elif active:
        wires.append("outbound")
    if future:
        wires.append("future")
    return wires


def _future_note(interfaces: list[Interface]) -> str:
    future = [interface for interface in interfaces if interface.status.casefold().startswith("à venir")]
    if not future:
        return ""
    interface = future[0]
    if "KBIS" in interface.name.upper() and re.search(r"d[ée]p[oô]t", interface.name, re.IGNORECASE):
        base = "dépôt KBIS"
    else:
        base = interface.name.split("·")[-1].strip()
        base = base[:1].lower() + base[1:]
    note = f"{base} · à venir"
    signature = re.search(r"signature\s+(\S+)", interface.trigger, re.IGNORECASE)
    if signature:
        note += f" (signature {signature.group(1).strip('.,')})"
    return note


def _url_items(lanes: dict[str, list[Interface]], evidence: Evidence) -> list[str]:
    items: list[str] = []
    for interface in lanes.get("links", []):
        items.append(_link_label(interface, evidence))
    for key, suffix in (("fasst-out", "jeton"), ("fasst-ccn", "jetons")):
        for interface in lanes.get(key, []):
            if "redirection" not in interface.channel.casefold():
                continue
            word = "jetons" if re.search(r"jetons", interface.channel, re.IGNORECASE) else suffix
            if key == "fasst-out" and evidence.mh_context.paths:
                token = evidence.mh_context.paths[0].strip("/")
                if token and not re.search(r"jetons", interface.channel, re.IGNORECASE):
                    word = token
            system = "FASST CCN" if key == "fasst-ccn" else "FASST"
            items.append(f"{system} (après {word})")
            break
    if any(interface.kind == "URL" for interface in lanes.get("ged", [])):
        items.append("GED (consultation)")
    return items


def _link_label(interface: Interface, evidence: Evidence) -> str:
    quoted = re.search(r"«([^»]+)»", interface.name)
    if quoted:
        return quoted.group(1).strip()
    before = interface.name.split("·")[0].strip()
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]*", interface.name)
    for link in evidence.homepage:
        if not link.label:
            continue
        for word in words:
            if len(word) > 3 and fold(word) == fold(link.label):
                return word
        if fold(link.label) == fold(before):
            return before
    return before


def _url_subtitle(evidence: Evidence) -> str:
    if any(link.action == "UrlRedirect" for link in evidence.homepage):
        return "nouvel onglet"
    return "UrlRedirect"


def _etl_band(lanes: dict[str, list[Interface]], evidence: Evidence, brief: Brief) -> EtlBand | None:
    keys = [key for key in ("etl-owen", "etl-flowers") if key in lanes]
    keys += [key for key in lanes if key.startswith("etl-") and key not in keys]
    if not keys:
        return None
    blob = " ".join(interface.channel for interface in brief.interfaces())
    title = "ETL"
    if "SSIS" in blob and "Kingsway" in blob:
        title = "ETL · SSIS + Kingsway"
    lines: list[str] = []
    if evidence.etl.query_count:
        lines.append(f"{evidence.etl.query_count} requêtes SOQL chaînées")
    flags = []
    lecture = evidence.etl.lecture
    if lecture:
        flags.append("lecture seule")
    if any("incrémental" in interface.trigger.casefold() for key in keys for interface in lanes[key]):
        flags.append("incrémental")
    if flags:
        lines.append(" · ".join(flags))
    transport_lines = []
    if evidence.etl.file_per_opportunity or "1 fichier" in blob:
        transport_lines.append("1 fichier par opportunité")
    if evidence.etl.hourly_shuttle:
        transport_lines.append("navette horaire")
    consumers = [_consumer(key, lanes[key], evidence, "owen-api" in lanes) for key in keys]
    bulk = "Bulk API 2.0" if "Bulk API" in blob else "Extraction"
    if lecture and "Bulk API" in blob:
        bulk = "Bulk API 2.0 (lecture)"
    transport = "Secure Transport" if "secure transport" in blob.casefold() else "Transport"
    return EtlBand(title, lines, transport, transport_lines, bulk, consumers)


def _consumer(key: str, interfaces: list[Interface], evidence: Evidence, owen_api: bool) -> Consumer:
    channel = " ".join(interface.channel for interface in interfaces)
    if key == "etl-owen":
        risks = _risk_label(evidence.etl.owen_risks, "santé / prévoyance")
        extra = "JSON + API unitaire" if owen_api or "json" in channel.casefold() else "JSON"
        if owen_api and "json" in channel.casefold():
            extra = "JSON + API unitaire"
        return Consumer(key, "OWEN", [f"OAV {risks}", extra], "JSON" if "json" in channel.casefold() else "")
    if key == "etl-flowers":
        risks = _risk_label(evidence.etl.flowers_risks, "épargne")
        extra = "CSV, uniquement via l'ETL" if "csv" in channel.casefold() else "CSV"
        return Consumer(key, "Flowers", [f"OAV {risks}", extra], "CSV" if "csv" in channel.casefold() else "")
    return Consumer(key, interfaces[0].name.split("·")[0].strip(), [clip(channel, 40)], "")


def _risk_label(risks: list[str], default: str) -> str:
    cleaned = []
    for risk in risks:
        folded = fold(risk)
        if folded in {"in", "santeprevoyance"}:
            continue
        if folded == "sante":
            cleaned.append("santé")
        elif folded == "prevoyance":
            cleaned.append("prévoyance")
        elif folded == "epargne":
            cleaned.append("épargne")
        else:
            cleaned.append(risk)
    return " / ".join(cleaned) if cleaned else default


def _get_hook_lines(interfaces: list[Interface], evidence: Evidence) -> list[str]:
    if not interfaces:
        return []
    trigger = interfaces[0].trigger
    described = f"{interfaces[0].channel} {interfaces[0].trigger}".casefold()
    method = "GET unitaire" if "consultation unitaire" in described else "GET"
    lines = [method]
    if "siren" in trigger.casefold() and "opportunité" in trigger.casefold():
        lines.append("siren / opportunité")
    return lines


def _users_box(brief: Brief) -> Box:
    return Box("Collaborateurs MH", ["navigateur · poste MH", "Parcours de Vente"])


def _adfs_box(brief: Brief, evidence: Evidence) -> Box:
    names = " ".join([*evidence.class_text, *(route.developer_name for route in evidence.routes), brief.intro])
    title = "ADFS / Entra ID" if "entra" in names.casefold() else "ADFS"
    provider = "EntraCustom" if "EntraCustomAuthProvider" in evidence.class_text else "Entra"
    obo = next((route for route in evidence.routes if route.developer_name == "ENTRA_AUTH_OBO_TOKEN"), None)
    obo_path = obo.relative_path if obo else ""
    lines = ["SSO des utilisateurs vers Salesforce"]
    if obo_path:
        lines.append(f"Auth. Provider {provider} · jeton OBO ({obo_path})")
    legend = next((item.note for item in brief.legend if item.label.casefold() == "adfs"), "")
    if any(route.base_path.startswith("/adfs/") for route in evidence.routes):
        context = "contexte utilisateur" if "utilisateur" in legend else "jeton OBO"
        lines.append(f"→ routes APIM /adfs/… ({context})")
    return Box(title, lines)


def _ciam_box(brief: Brief, evidence: Evidence) -> Box:
    label = evidence.named_labels.get("MH_CIAM", "CIAM")
    title = f"{label} MH" if label.upper() == "CIAM" else label
    lines = []
    if any("CLIENT_CREDENTIALS" in route.developer_name or "CREDENTIALS" in route.label.upper() for route in evidence.routes):
        lines.append("jeton technique client_credentials")
    if "MH_CIAM" in evidence.named_labels:
        lines.append("Named Credential MH_CIAM")
    legend = next((item.note for item in brief.legend if item.label.casefold() == "ciam"), "")
    if any(route.base_path.startswith("/service/") for route in evidence.routes):
        mode = "asynchrone, sans SSO" if "asynchrone" in legend else "jeton technique"
        lines.append(f"→ routes APIM /service/… ({mode})")
    return Box(title, lines)


def _auth_labels(evidence: Evidence) -> dict[str, str]:
    corpus = " ".join([*evidence.class_text, *evidence.class_text.values()]).casefold()
    sso = "SSO SAML" if "saml" in corpus else "SSO"
    obo = any(route.developer_name == "ENTRA_AUTH_OBO_TOKEN" for route in evidence.routes)
    return {
        "login": "login",
        "sso": sso,
        "sso_sub": "+ échange de jeton OBO" if obo else "",
        "ciam": "client_credentials",
        "validation": "validation des jetons",
        "uses": "utilise",
    }


def _salesforce_title(brief: Brief) -> str:
    for part in brief.eyebrow.split("·"):
        if "Salesforce" in part:
            name = part.replace("Salesforce", "").strip()
            return f"Salesforce · {name}" if name else "Salesforce"
    return "Salesforce"


def _salesforce_subtitle(brief: Brief, evidence: Evidence) -> str:
    parts = ["Parcours de Vente"]
    if evidence.omni:
        parts.append("OmniStudio")
    parts.append("Apex")
    return " · ".join(parts)


def _apim_title(brief: Brief) -> str:
    org = brief.eyebrow.split("·")[0].strip()
    return f"APIM {org}".strip()


def _apim_subtitle(evidence: Evidence) -> str:
    marks = []
    if any(route.base_path.startswith("/adfs/") for route in evidence.routes):
        marks.append("/adfs/…")
    if any(route.base_path.startswith("/service/") for route in evidence.routes):
        marks.append("/service/…")
    return " · ".join(marks)


def _routes_of(interfaces: list[Interface], evidence: Evidence) -> list[Route]:
    names: list[str] = []
    for interface in interfaces:
        names.extend(_class_tokens_in(interface.components))
    return routes_for_classes(evidence, names)


def _cited_class_names(brief: Brief) -> set[str]:
    names: set[str] = set()
    for interface in brief.interfaces():
        names.update(_class_tokens_in(interface.components))
    return names


def _class_tokens_in(components: str) -> list[str]:
    found: list[str] = []
    for token in TOKEN_RE.findall(components.replace("`", " ")):
        candidate = token.split(".", 1)[0]
        if candidate in STANDARD_OBJECTS:
            continue
        if CLASS_RE.fullmatch(candidate):
            found.append(candidate)
    return found


def _class_tokens(interfaces: list[Interface]) -> list[str]:
    found: list[str] = []
    for interface in interfaces:
        found.extend(_class_tokens_in(interface.components))
    return found


def _first_classes(interfaces: list[Interface]) -> list[str]:
    found: list[str] = []
    for interface in interfaces:
        for name in _class_tokens_in(interface.components):
            if name not in found:
                found.append(name)
    return found


def _object_tokens(components: str) -> list[str]:
    raw = re.sub(r"`([^`]*)`", r"\1", components)
    raw = re.sub(r"\([^)]*\)", " ", raw)
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw)
    kept: list[str] = []
    for token in tokens:
        short = SHORT_OBJECTS.get(token, token)
        if short in {"Opportunity", "Quote", "QLI", "OLI"} or short.endswith("__c") or short.endswith("__mdt"):
            kept.append(short)
    if "Exemption__c" in kept and "ExemptionLineItem__c" in kept and len(kept) > 4:
        kept = [token for token in kept if token != "ExemptionLineItem__c"]
    return list(dict.fromkeys(kept))


def _first_code(channel: str) -> str:
    match = re.search(r"`([^`]+)`", channel)
    return match.group(1) if match else ""


def _openapi_allows(label: str, evidence: Evidence) -> bool:
    if label.startswith("flux "):
        if not evidence.bmc_flux_api.paths:
            return True
        return "/flux/vente" in evidence.bmc_flux_api.paths
    if "fluxPJ" in label or "piecesJointes" in label:
        if not evidence.bmc_pj_api.paths:
            return True
        return "/flux/piecesJointes" in evidence.bmc_pj_api.paths
    return True


def _version_in(channel: str) -> str:
    match = re.search(r"\bv\d+(?:\.\d+)?\b", channel)
    return match.group(0) if match else ""


def _short_family(name: str) -> str:
    if fold(name).startswith("prevoy"):
        return "Prév."
    return name


def _confirm_statuses(brief: Brief, evidence: Evidence) -> None:
    for interface in brief.interfaces():
        if interface.status.casefold().startswith("à venir"):
            continue
        if interface.status.casefold() != "en place":
            continue
        if not _components_present(interface.components, evidence):
            interface.status = "à confirmer"


def _components_present(components: str, evidence: Evidence) -> bool:
    if components.strip() in {"", "—", "-"}:
        return True
    for token in TOKEN_RE.findall(components.replace("`", " ")):
        if token.endswith("*"):
            if not evidence.prefix_exists(token[:-1]):
                return False
            continue
        if "." in token:
            left, right = token.split(".", 1)
            if evidence.metadata_record_exists(left, right) or evidence.class_exists(left):
                continue
            if left in STANDARD_OBJECTS or evidence.object_exists(left):
                continue
            if CLASS_RE.fullmatch(left):
                return False
            continue
        if token.endswith("__mdt"):
            if not evidence.object_exists(token):
                return False
            continue
        if token in STANDARD_OBJECTS or token.endswith("__c") or token.isupper() or token[:1].islower():
            continue
        if CLASS_RE.fullmatch(token) and not evidence.class_exists(token):
            return False
    return True
