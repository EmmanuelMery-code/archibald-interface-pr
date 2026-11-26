"""Reconstruction du comportement d'une PR à partir du code : vue d'ensemble, séquencements, logigrammes, flows."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from parcours_html.i18n import t
from parcours_html.apex_model import ApexClass, ApexMethod, Event, Stmt, parse_apex, significant, statements
from parcours_html.flow_model import KIND_LABELS, FlowModel, parse_flow

ENTRY_LABEL = {
    "trigger": "Trigger",
    "batch": "Batch",
    "queueable": "Queueable",
    "schedulable": "Planification",
    "invocable": "Action de flow",
    "aura": "Lightning",
    "rest": "API REST",
    "future": "Méthode @future",
    "smatch": "Tâche SMATCH",
    "root": "Appelée hors PR",
}
ENTRY_PRIORITY = ["trigger", "batch", "queueable", "schedulable", "smatch", "invocable", "rest", "aura", "future", "root"]
MAX_DEPTH = 4
MAX_MESSAGES = 60
MAX_SEQUENCES = 6
MAX_LOGIGRAMS = 3
MAX_GRAPH_NODES = 45
DB = "__db__"


@dataclass
class GNode:
    key: str
    label: list[str]
    shape: str  # task, gateway, start, end, entry, class, db
    css: str = ""
    tip: str = ""


@dataclass
class GEdge:
    src: str
    dst: str
    label: str = ""
    style: str = ""  # fault, dash


@dataclass
class Graph:
    title: str
    caption: str
    nodes: list[GNode]
    edges: list[GEdge]


@dataclass
class SeqItem:
    kind: str  # msg, frame, else, end
    src: str = ""
    dst: str = ""
    label: str = ""
    style: str = ""  # call, self, db, async ; pour un cadre : alt, loop, opt


@dataclass
class Sequence:
    title: str
    caption: str
    participants: list[tuple[str, list[str], str]]
    items: list[SeqItem]
    truncated: bool = False


@dataclass
class Entry:
    kind: str
    cls: ApexClass
    methods: list[str]


@dataclass
class Behavior:
    overview: Graph | None = None
    sequences: list[Sequence] = field(default_factory=list)
    logigrams: list[Graph] = field(default_factory=list)
    flows: list[Graph] = field(default_factory=list)
    classes: int = 0
    flow_count: int = 0
    unread: list[str] = field(default_factory=list)


def _clip(value: str, limit: int) -> str:
    text = " ".join(value.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def build_behavior(infos: list) -> Behavior:
    """``infos`` : liste de FileInfo (fichier, catégorie). Seuls les fichiers dont le contenu a été lu sont analysés."""

    result = Behavior()
    classes: dict[str, ApexClass] = {}
    status: dict[str, str] = {}
    stats: dict[str, tuple[int, int]] = {}
    flows: list[FlowModel] = []
    for info in infos:
        path = info.file.path
        if info.file.status == "removed":
            continue
        if path.endswith((".cls", ".trigger")) and info.category != "apex_test":
            if not info.file.content:
                result.unread.append(info.name)
                continue
            model = parse_apex(path, info.file.content)
            if model is not None:
                classes[model.name] = model
                status[model.name] = info.file.status
                stats[model.name] = (info.file.additions, info.file.deletions)
        elif path.endswith(".flow-meta.xml"):
            if not info.file.content:
                result.unread.append(info.name)
                continue
            model = parse_flow(path, info.file.content)
            if model is not None:
                flows.append(model)
    result.classes = len(classes)
    result.flow_count = len(flows)
    entries = _entries(classes)
    result.overview = _overview(classes, flows, entries, status, stats)
    result.sequences = _sequences(classes, entries)
    result.logigrams = _logigrams(classes)
    result.flows = [_flow_graph(flow) for flow in flows[:6]]
    return result


# ---------------------------------------------------------------------------
# Points d'entrée
# ---------------------------------------------------------------------------


def _entries(classes: dict[str, ApexClass]) -> list[Entry]:
    entries: list[Entry] = []
    called: set[tuple[str, str]] = set()
    for model in classes.values():
        for methods in model.methods.values():
            for method in methods:
                for event in _all_events(model, method):
                    if event.kind == "call":
                        called.add((event.target, event.label.removesuffix("()")))
    claimed: set[tuple[str, str]] = set()
    for model in classes.values():
        impl = " ".join(model.implements)
        kinds: list[tuple[str, list[str]]] = []
        if model.kind == "trigger":
            kinds.append(("trigger", ["trigger"]))
        if "Batchable" in impl:
            kinds.append(("batch", [name for name in ("start", "execute", "finish") if name in model.methods]))
        if "Queueable" in impl:
            kinds.append(("queueable", [name for name in ("execute",) if name in model.methods]))
        if "Schedulable" in impl:
            kinds.append(("schedulable", [name for name in ("execute",) if name in model.methods]))
        if "IAsyncTask" in impl:
            kinds.append(("smatch", [name for name in ("execute", "run", "process") if name in model.methods][:1]))
        if "RestResource" in model.annotations:
            http = [
                name
                for name, methods in model.methods.items()
                if any({"HttpGet", "HttpPost", "HttpPut", "HttpPatch", "HttpDelete"} & set(m.annotations) for m in methods)
            ]
            kinds.append(("rest", http))
        for tag, kind in (("InvocableMethod", "invocable"), ("AuraEnabled", "aura"), ("future", "future")):
            names = [name for name, methods in model.methods.items() if any(tag in m.annotations for m in methods)]
            kinds.append((kind, names))
        for kind, names in kinds:
            if names:
                entries.append(Entry(kind, model, names))
                claimed.update((model.name, name) for name in names)
    for model in classes.values():
        if model.kind == "trigger":
            continue
        names = [
            name
            for name, methods in model.methods.items()
            if name != model.name
            and (model.name, name) not in claimed
            and (model.name, name) not in called
            and any(m.access in {"public", "global"} for m in methods)
            and any(significant(statements(model, m)) for m in methods)
        ]
        if names:
            entries.append(Entry("root", model, names[:3]))
    entries.sort(key=lambda item: (ENTRY_PRIORITY.index(item.kind), item.cls.name.casefold()))
    return entries


def _all_events(model: ApexClass, method: ApexMethod) -> list[Event]:
    found: list[Event] = []

    def walk(block: list[Stmt]) -> None:
        for stmt in block:
            found.extend(stmt.events)
            walk(stmt.body)
            for _label, inner in stmt.branches:
                walk(inner)

    walk(statements(model, method))
    return found


# ---------------------------------------------------------------------------
# Vue d'ensemble
# ---------------------------------------------------------------------------


def _overview(
    classes: dict[str, ApexClass],
    flows: list[FlowModel],
    entries: list[Entry],
    status: dict[str, str],
    stats: dict[str, tuple[int, int]],
) -> Graph | None:
    if not classes and not flows:
        return None
    kind_of: dict[str, str] = {}
    for entry in entries:
        kind_of.setdefault(entry.cls.name, entry.kind)
    nodes: dict[str, GNode] = {}
    edges: dict[tuple[str, str], list[str]] = {}
    external: Counter[str] = Counter()
    db_labels: dict[str, list[str]] = {}

    def add_edge(src: str, dst: str, label: str) -> None:
        bucket = edges.setdefault((src, dst), [])
        if label and label not in bucket:
            bucket.append(label)

    for name, model in classes.items():
        added, removed = stats.get(name, (0, 0))
        state = {"added": t("ajoutée"), "removed": t("supprimée")}.get(status.get(name, ""), t("modifiée"))
        if model.kind == "trigger":
            nodes[name] = GNode(
                name,
                [name, f"Trigger · {model.trigger_object} · {_clip(model.trigger_events, 34)}"],
                "entry",
                "e-trigger",
                f"{state} +{added} −{removed}",
            )
        else:
            caption = t(ENTRY_LABEL.get(kind_of.get(name, ""), "Classe Apex"))
            nodes[name] = GNode(name, [name, f"{caption} · {state}"], "class", f"n-{status.get(name, 'modified')}", f"+{added} −{removed}")
    for flow in flows:
        key = f"flow:{flow.name}"
        nodes[key] = GNode(key, [flow.label, f"Flow · {_clip(flow.start_text, 38)}"], "entry", "e-flow", flow.status)
    for name, model in classes.items():
        for methods in model.methods.values():
            for method in methods:
                for event in _all_events(model, method):
                    if event.kind in {"call", "async"} and event.target != name:
                        add_edge(name, event.target, event.label.removesuffix("()").replace(" (asynchrone)", " ⏱"))
                        if event.target not in classes:
                            external[event.target] += 1
                    elif event.kind in {"soql", "dml"}:
                        bucket = db_labels.setdefault(name, [])
                        if event.label not in bucket:
                            bucket.append(event.label)
    for flow in flows:
        key = f"flow:{flow.name}"
        for action in dict.fromkeys(flow.apex_actions):
            add_edge(key, action, "action Apex")
            if action not in classes:
                external[action] += 1
        for sub in dict.fromkeys(flow.subflows):
            if f"flow:{sub}" in nodes:
                add_edge(key, f"flow:{sub}", "sous-flow")
    keep_external = {name for name, _count in external.most_common(8)}
    for name in keep_external:
        nodes[name] = GNode(name, [name, t("Classe non modifiée")], "class", "ext")
    for name, labels in db_labels.items():
        reads = any(label.startswith("SOQL") for label in labels)
        writes = any(label.startswith("DML") for label in labels)
        add_edge(name, DB, t("lecture + écriture") if reads and writes else t("lecture") if reads else t("écriture"))
    graph_edges = [
        GEdge(src, dst, " · ".join(labels[:2]) + (f" +{len(labels) - 2}" if len(labels) > 2 else ""))
        for (src, dst), labels in edges.items()
        if src in nodes and (dst in nodes or dst == DB)
    ]
    if db_labels:
        objects = Counter(label for labels in db_labels.values() for label in labels)
        lines = [t("Base de données")] + [label for label, _n in objects.most_common(4)]
        if len(objects) > 4:
            lines.append(t("… {count} autres accès", count=len(objects) - 4))
        nodes[DB] = GNode(DB, lines, "db", "db")
    if len(nodes) < 2:
        return None
    ordered = list(nodes.values())[:60]
    keys = {node.key for node in ordered}
    return Graph(
        "Vue d'ensemble",
        t("Points d'entrée (triggers, flows, batchs, actions) et classes de la PR reliés par leurs appels. Les étiquettes sont les méthodes appelées. ⏱ : appel asynchrone. Reconstruit depuis le code, pas depuis l'exécution."),
        ordered,
        [edge for edge in graph_edges if edge.src in keys and edge.dst in keys],
    )


# ---------------------------------------------------------------------------
# Séquencements
# ---------------------------------------------------------------------------


class _Tracer:
    def __init__(self, classes: dict[str, ApexClass]) -> None:
        self.classes = classes
        self.items: list[SeqItem] = []
        self.participants: list[str] = []
        self.count = 0
        self.truncated = False

    def participant(self, name: str) -> None:
        if name not in self.participants:
            self.participants.append(name)

    def message(self, out: list[SeqItem], src: str, dst: str, label: str, style: str) -> bool:
        if self.count >= MAX_MESSAGES:
            self.truncated = True
            return False
        if out and out[-1].kind == "msg" and (out[-1].src, out[-1].dst, out[-1].label) == (src, dst, label):
            return True
        self.participant(src)
        self.participant(dst)
        out.append(SeqItem("msg", src, dst, label, style))
        self.count += 1
        return True

    def walk(self, block: list[Stmt], current: str, depth: int, stack: tuple, out: list[SeqItem]) -> None:
        for stmt in block:
            if self.truncated:
                return
            for event in stmt.events:
                self.event(event, current, depth, stack, out)
            if stmt.kind == "loop":
                inner: list[SeqItem] = []
                self.walk(stmt.body, current, depth, stack, inner)
                if inner:
                    out.append(SeqItem("frame", label=_loop_label(stmt.text), style="loop"))
                    out.extend(inner)
                    out.append(SeqItem("end"))
            elif stmt.kind in {"if", "switch", "try"}:
                self.branches(stmt, current, depth, stack, out)

    def branches(self, stmt: Stmt, current: str, depth: int, stack: tuple, out: list[SeqItem]) -> None:
        collected: list[tuple[str, list[SeqItem]]] = []
        for index, (label, block) in enumerate(stmt.branches):
            inner: list[SeqItem] = []
            self.walk(block, current, depth, stack, inner)
            if stmt.kind == "try" and index == 0:
                out.extend(inner)
                continue
            if inner:
                collected.append((label, inner))
        if not collected:
            return
        style = "opt" if len(collected) == 1 else "alt"
        for position, (label, inner) in enumerate(collected):
            text = _clip(label, 46)
            out.append(SeqItem("frame" if position == 0 else "else", label=text, style=style))
            out.extend(inner)
        out.append(SeqItem("end"))

    def event(self, event: Event, current: str, depth: int, stack: tuple, out: list[SeqItem]) -> None:
        if event.kind in {"soql", "dml"}:
            self.message(out, current, DB, event.label, "db")
            return
        if event.kind == "async":
            self.message(out, current, event.target, event.label, "async")
            return
        target = current if event.kind == "self" else event.target
        name = event.label.removesuffix("()")
        if not self.message(out, current, target, event.label, "self" if target == current else "call"):
            return
        model = self.classes.get(target)
        if model is None or depth >= MAX_DEPTH or (target, name) in stack:
            return
        for method in model.methods.get(name, [])[:1]:
            self.walk(significant(statements(model, method)), target, depth + 1, stack + ((target, name),), out)


def _loop_label(text: str) -> str:
    if re.search(r"\s:\s", text):
        return _clip(t("pour chaque ") + text.replace(" : ", " dans "), 46)
    return _clip(text, 46) or "boucle"


def _sequences(classes: dict[str, ApexClass], entries: list[Entry]) -> list[Sequence]:
    candidates: list[tuple[int, Sequence]] = []
    for entry in entries:
        tracer = _Tracer(classes)
        actor = "Plateforme" if entry.kind in {"trigger", "batch", "queueable", "schedulable", "smatch", "future"} else (
            "Flow ou composant" if entry.kind in {"invocable", "aura"} else "Client API" if entry.kind == "rest" else "Appelant"
        )
        tracer.participant(actor)
        tracer.participant(entry.cls.name)
        for name in entry.methods:
            if tracer.truncated:
                break
            label = f"{entry.cls.trigger_events}" if entry.kind == "trigger" else f"{name}()"
            tracer.message(tracer.items, actor, entry.cls.name, label, "call")
            for method in entry.cls.methods.get(name, [])[:1]:
                tracer.walk(significant(statements(entry.cls, method)), entry.cls.name, 1, ((entry.cls.name, name),), tracer.items)
        if tracer.count < 2:
            continue
        order = [name for name in tracer.participants if name != DB]
        participants = []
        for name in order:
            if name == entry.cls.name:
                participants.append((name, [name, t(ENTRY_LABEL.get(entry.kind, ""))], "p-entry"))
            elif name in classes:
                participants.append((name, [name], "p-class"))
            elif name == actor:
                participants.append((name, [name], "p-actor"))
            else:
                participants.append((name, [name], "p-ext"))
        if DB in tracer.participants:
            participants.append((DB, [t("Base de données")], "p-db"))
        title = f"{t(ENTRY_LABEL.get(entry.kind, entry.kind))} : {entry.cls.name}"
        caption = (
            t("Appels dans l'ordre où ils apparaissent dans le code. Les cadres reprennent les conditions (si, sinon) et les boucles. Seules les classes modifiées par la PR sont suivies en profondeur (4 niveaux).")
        )
        if tracer.truncated:
            caption += t(" La suite est tronquée à {count} messages.", count=MAX_MESSAGES)
        candidates.append((tracer.count, Sequence(title, caption, participants, tracer.items, tracer.truncated)))
    chosen: list[Sequence] = []
    seen_kinds: Counter[str] = Counter()
    for count, sequence in sorted(candidates, key=lambda pair: -pair[0]):
        kind = sequence.title.split(" : ")[0]
        if seen_kinds[kind] >= 3:
            continue
        seen_kinds[kind] += 1
        chosen.append(sequence)
        if len(chosen) >= MAX_SEQUENCES:
            break
    order = {title: index for index, title in enumerate(item.title for item in sorted(chosen, key=lambda s: ENTRY_PRIORITY.index(_kind_of(s.title))))}
    return sorted(chosen, key=lambda item: order[item.title])


def _kind_of(title: str) -> str:
    label = title.split(" : ")[0]
    return next((key for key, value in ENTRY_LABEL.items() if t(value) == label), "root")


# ---------------------------------------------------------------------------
# Logigrammes de méthodes
# ---------------------------------------------------------------------------


class _Builder:
    def __init__(self) -> None:
        self.nodes: list[GNode] = []
        self.edges: list[GEdge] = []
        self.end: str | None = None
        self.error: str | None = None
        self.gateways = 0

    def node(self, label: list[str], shape: str, css: str = "", tip: str = "") -> str:
        key = f"n{len(self.nodes)}"
        self.nodes.append(GNode(key, label, shape, css, tip))
        return key

    def connect(self, sources: list[tuple[str, str]], target: str) -> None:
        for source, label in sources:
            self.edges.append(GEdge(source, target, label))

    def terminal(self, bad: bool) -> str:
        if bad:
            if self.error is None:
                self.error = self.node([t("Exception")], "end", "bad")
            return self.error
        if self.end is None:
            self.end = self.node([t("Fin")], "end")
        return self.end

    def block(self, block: list[Stmt], prev: list[tuple[str, str]]) -> list[tuple[str, str]]:
        index = 0
        while index < len(block):
            stmt = block[index]
            if stmt.kind == "simple":
                lines: list[str] = []
                while index < len(block) and block[index].kind == "simple":
                    lines.extend(_event_lines(block[index].events))
                    index += 1
                lines = list(dict.fromkeys(lines))
                shown = lines[:4] + ([f"… +{len(lines) - 4}"] if len(lines) > 4 else [])
                key = self.node(shown, "task")
                self.connect(prev, key)
                prev = [(key, "")]
                continue
            index += 1
            if stmt.kind in {"return", "throw"}:
                lines = _event_lines(stmt.events)
                if lines:
                    key = self.node(lines[:3], "task")
                    self.connect(prev, key)
                    prev = [(key, "")]
                self.connect(prev, self.terminal(stmt.kind == "throw"))
                prev = []
            elif stmt.kind == "if" or stmt.kind == "switch":
                prev = self.decision(stmt, self.condition(stmt, prev))
            elif stmt.kind == "loop":
                prev = self.condition(stmt, prev)
                gate = self.node([_loop_label(stmt.text)], "gateway", tip=stmt.text)
                self.gateways += 1
                self.connect(prev, gate)
                body = self.block(stmt.body, [(gate, t("pour chaque"))])
                for source, label in body:
                    self.edges.append(GEdge(source, gate, label, "dash"))
                prev = [(gate, t("fin"))]
            elif stmt.kind == "try":
                gate = self.node(["try / catch"], "gateway")
                self.gateways += 1
                self.connect(prev, gate)
                exits: list[tuple[str, str]] = []
                for position, (label, inner) in enumerate(stmt.branches):
                    if label == "finally":
                        continue
                    start = [(gate, "" if position == 0 else _clip(label, 24))]
                    exits += self.block(inner, start) if inner else (start if position == 0 else [])
                prev = exits
        return prev

    def condition(self, stmt: Stmt, prev: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Les appels faits dans l'expression de la condition forment une tâche placée avant le losange."""

        lines = list(dict.fromkeys(_event_lines(stmt.events)))
        if not lines:
            return prev
        key = self.node(lines[:4], "task")
        self.connect(prev, key)
        return [(key, "")]

    def decision(self, stmt: Stmt, prev: list[tuple[str, str]]) -> list[tuple[str, str]]:
        exits: list[tuple[str, str]] = []
        current = prev
        has_else = False
        for position, (label, inner) in enumerate(stmt.branches):
            if label == "sinon":
                has_else = True
                exits += self.block(inner, current) if inner else current
                break
            gate = self.node([_clip(label, 40)], "gateway", tip=label)
            self.gateways += 1
            self.connect(current, gate)
            yes = t("oui") if stmt.kind == "if" else t("oui")
            exits += self.block(inner, [(gate, yes)]) if inner else [(gate, yes)]
            current = [(gate, t("non"))]
        if not has_else:
            exits += current
        return exits


def _event_lines(events: list[Event]) -> list[str]:
    lines = []
    for event in events:
        if event.kind in {"soql", "dml"}:
            lines.append(event.label)
        elif event.kind == "async":
            lines.append(f"{event.target} (asynchrone)")
        elif event.kind == "self":
            lines.append(event.label)
        else:
            lines.append(f"{event.target}.{event.label}")
    return lines


def _logigrams(classes: dict[str, ApexClass]) -> list[Graph]:
    candidates: list[tuple[int, int, Graph]] = []
    for model in classes.values():
        if model.kind == "trigger":
            continue
        for name, methods in model.methods.items():
            for method in methods[:1]:
                block = significant(statements(model, method))
                if not block:
                    continue
                builder = _Builder()
                start = builder.node([f"{name}()"], "start")
                exits = builder.block(block, [(start, "")])
                if exits:
                    builder.connect(exits, builder.terminal(False))
                size = len(builder.nodes)
                if builder.gateways < 1 or not 5 <= size <= MAX_GRAPH_NODES:
                    continue
                graph = Graph(
                    f"{t('Logigramme : ')}{model.name}.{name}()",
                    t("Enchaînement des décisions, boucles, appels, requêtes et écritures de la méthode. Losange : condition ou boucle, rectangle : appels et accès aux données, capsule : début ou fin. Survolez un losange pour lire la condition complète."),
                    builder.nodes,
                    builder.edges,
                )
                candidates.append((builder.gateways, size, graph))
    chosen: list[Graph] = []
    used: Counter[str] = Counter()
    for _gates, _size, graph in sorted(candidates, key=lambda row: (-row[0], -row[1])):
        owner = graph.title.split(" : ")[1].split(".")[0]
        if used[owner] >= 2:
            continue
        used[owner] += 1
        chosen.append(graph)
        if len(chosen) >= MAX_LOGIGRAMS:
            break
    return chosen


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------


def _flow_graph(flow: FlowModel) -> Graph:
    nodes: list[GNode] = [GNode("__start__", [_clip(flow.start_text or t("Début"), 34)], "start", "", flow.start_text)]
    known = {node.key for node in flow.nodes}
    for item in flow.nodes:
        if item.kind in {"decision", "loop"}:
            nodes.append(GNode(item.key, [_clip(item.label, 40)], "gateway", "", item.label))
        else:
            detail = item.detail or t(KIND_LABELS.get(item.kind, item.kind))
            nodes.append(GNode(item.key, [_clip(item.label, 38), _clip(f"{t(KIND_LABELS.get(item.kind, item.kind))} · {item.detail}" if item.detail else detail, 38)], "task", f"f-{item.kind}", item.label))
    edges = [
        GEdge(edge.source, edge.target, _clip(edge.label, 26), "fault" if edge.fault else "")
        for edge in flow.edges
        if edge.target in known and (edge.source in known or edge.source == "__start__")
    ]
    has_out = {edge.src for edge in edges}
    terminals = [node.key for node in nodes if node.key not in has_out]
    if terminals:
        nodes.append(GNode("__end__", [t("Fin")], "end"))
        edges.extend(GEdge(key, "__end__") for key in terminals)
    caption = (
        t(
            "Flow {name} · {process} · statut {status}. ",
            name=flow.name,
            process=flow.process_type or t("type inconnu"),
            status=flow.status or t("inconnu"),
        )
        + t("Losange : décision ou boucle, rectangle : élément du flow, capsule : début ou fin, tirets rouges : chemin d'erreur.")
    )
    return Graph(f"{t('BPMN du flow : ')}{flow.label}", caption, nodes, edges)
