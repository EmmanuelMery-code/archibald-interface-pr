"""Lecture d'un flow Salesforce (métadonnée XML) : éléments et connexions, pour un diagramme BPMN."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

NS = "{http://soap.sforce.com/2006/04/metadata}"
ELEMENT_KINDS = {
    "actionCalls": "action",
    "assignments": "assignment",
    "collectionProcessors": "collection",
    "customErrors": "error",
    "decisions": "decision",
    "loops": "loop",
    "recordCreates": "create",
    "recordDeletes": "delete",
    "recordLookups": "lookup",
    "recordUpdates": "update",
    "recordRollbacks": "rollback",
    "screens": "screen",
    "steps": "step",
    "subflows": "subflow",
    "transforms": "transform",
    "waits": "wait",
}
KIND_LABELS = {
    "action": "Action",
    "assignment": "Affectation",
    "collection": "Collection",
    "error": "Erreur",
    "create": "Création",
    "delete": "Suppression",
    "lookup": "Recherche",
    "update": "Mise à jour",
    "rollback": "Annulation",
    "screen": "Écran",
    "step": "Étape",
    "subflow": "Sous-flow",
    "transform": "Transformation",
    "wait": "Attente",
}


@dataclass
class FlowNode:
    key: str
    kind: str
    label: str
    detail: str = ""


@dataclass
class FlowEdge:
    source: str
    target: str
    label: str = ""
    fault: bool = False


@dataclass
class FlowModel:
    name: str
    label: str
    process_type: str
    status: str
    start_text: str
    start_target: str
    nodes: list[FlowNode] = field(default_factory=list)
    edges: list[FlowEdge] = field(default_factory=list)
    apex_actions: list[str] = field(default_factory=list)
    subflows: list[str] = field(default_factory=list)


def _text(element: ET.Element, tag: str) -> str:
    child = element.find(NS + tag)
    return (child.text or "").strip() if child is not None else ""


def _target(element: ET.Element, tag: str) -> str:
    child = element.find(NS + tag)
    return _text(child, "targetReference") if child is not None else ""


def parse_flow(path: str, text: str) -> FlowModel | None:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    name = re.sub(r"\.flow-meta\.xml$", "", path.rsplit("/", 1)[-1])
    model = FlowModel(
        name=name,
        label=_text(root, "label") or name,
        process_type=_text(root, "processType"),
        status=_text(root, "status"),
        start_text="",
        start_target="",
    )
    start = root.find(NS + "start")
    if start is not None:
        model.start_target = _target(start, "connector")
        obj = _text(start, "object")
        trigger = _text(start, "recordTriggerType")
        when = _text(start, "triggerType")
        labels = {
            "Create": "création",
            "Update": "mise à jour",
            "CreateAndUpdate": "création ou mise à jour",
            "Delete": "suppression",
        }
        timing = {"RecordBeforeSave": "avant enregistrement", "RecordAfterSave": "après enregistrement", "Scheduled": "planifié"}
        pieces = [obj, labels.get(trigger, trigger), timing.get(when, when)]
        model.start_text = " · ".join(piece for piece in pieces if piece) or model.process_type
        for scheduled in start.findall(NS + "scheduledPaths"):
            target = _target(scheduled, "connector")
            if target:
                model.edges.append(FlowEdge("__start__", target, _text(scheduled, "label") or "chemin planifié"))
        if model.start_target:
            model.edges.append(FlowEdge("__start__", model.start_target))
    for tag, kind in ELEMENT_KINDS.items():
        for element in root.findall(NS + tag):
            key = _text(element, "name")
            if not key:
                continue
            label = _text(element, "label") or key
            detail = ""
            if kind == "action":
                action = _text(element, "actionName")
                detail = f"{_text(element, 'actionType')} {action}".strip()
                if _text(element, "actionType") == "apex" and action:
                    model.apex_actions.append(action)
            elif kind in {"create", "update", "lookup", "delete"}:
                detail = _text(element, "object") or _text(element, "inputReference")
            elif kind == "subflow":
                detail = _text(element, "flowName")
                if detail:
                    model.subflows.append(detail)
            model.nodes.append(FlowNode(key, kind, label, detail))
            plain = _target(element, "connector")
            if plain:
                model.edges.append(FlowEdge(key, plain))
            fault = _target(element, "faultConnector")
            if fault:
                model.edges.append(FlowEdge(key, fault, "erreur", True))
            for rule in element.findall(NS + "rules"):
                target = _target(rule, "connector")
                if target:
                    model.edges.append(FlowEdge(key, target, _text(rule, "label") or _text(rule, "name")))
            default = _target(element, "defaultConnector")
            if default:
                model.edges.append(FlowEdge(key, default, _text(element, "defaultConnectorLabel") or "par défaut"))
            if kind == "loop":
                each = _target(element, "nextValueConnector")
                if each:
                    model.edges.append(FlowEdge(key, each, "élément suivant"))
                done = _target(element, "noMoreValuesConnector")
                if done:
                    model.edges.append(FlowEdge(key, done, "fin de boucle"))
    return model
