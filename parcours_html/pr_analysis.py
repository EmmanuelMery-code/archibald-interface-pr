"""Analyse d'une pull request par règles, sans IA : types de fichiers, dépendances Apex, signaux, chronologie."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from datetime import datetime

from parcours_html.i18n import t
from parcours_html.behavior import Behavior, build_behavior
from parcours_html.github_pr import PrFile, PullRequest

CATEGORIES = (
    ("apex", "Classes Apex"),
    ("apex_test", "Tests Apex"),
    ("trigger", "Triggers"),
    ("flow", "Flows"),
    ("lwc", "Composants LWC"),
    ("aura", "Composants Aura"),
    ("object", "Objets, champs et règles"),
    ("perm", "Permissions et profils"),
    ("cmdt", "Métadonnées personnalisées"),
    ("values", "Listes de valeurs et libellés"),
    ("ui", "Pages, actions et applications"),
    ("omni", "OmniStudio"),
    ("doc", "Documentation et configuration"),
    ("other", "Autres fichiers"),
)
CATEGORY_LABELS = dict(CATEGORIES)

_SEGMENTS = {
    "lwc": "lwc",
    "aura": "aura",
    "objects": "object",
    "permissionsets": "perm",
    "permissionsetgroups": "perm",
    "profiles": "perm",
    "custommetadata": "cmdt",
    "globalvaluesets": "values",
    "standardvaluesets": "values",
    "labels": "values",
    "layouts": "ui",
    "flexipages": "ui",
    "quickactions": "ui",
    "tabs": "ui",
    "applications": "ui",
    "omniscripts": "omni",
    "omniintegrationprocedures": "omni",
    "omnidatatransforms": "omni",
    "omniuicard": "omni",
    "flows": "flow",
}
_TEST_NAME = re.compile(r"(?i)(^test|test$|tests$|_test$|_tst$|mock|testdata|testutil)")
_DOC_EXT = (".md", ".txt", ".json", ".yml", ".yaml", ".csv", ".rst")
_ID_RE = re.compile(r"""['"]((?=[0-9a-zA-Z]*\d)(?=[0-9a-zA-Z]*[A-Z])[0-9a-zA-Z]{3}0[0-9a-zA-Z]{11}(?:[0-9a-zA-Z]{3})?)['"]""")
_APEX_NODE_EXT = (".cls", ".trigger")


@dataclass
class FileInfo:
    file: PrFile
    category: str
    name: str
    added: list[str]
    removed: list[str]

    @property
    def is_node(self) -> bool:
        return self.file.path.endswith(_APEX_NODE_EXT)


@dataclass
class CategoryStat:
    key: str
    label: str
    files: list[FileInfo] = field(default_factory=list)

    @property
    def additions(self) -> int:
        return sum(item.file.additions for item in self.files)

    @property
    def deletions(self) -> int:
        return sum(item.file.deletions for item in self.files)


@dataclass
class Node:
    name: str
    path: str
    status: str
    test: bool
    additions: int
    deletions: int


@dataclass
class Signal:
    level: str  # hi, mid, lo, info, ok
    title: str
    detail: str


@dataclass
class Event:
    when: datetime | None
    kind: str  # open, commit, review, comment, merge, close
    who: str
    text: str


@dataclass
class Analysis:
    files: list[FileInfo]
    categories: list[CategoryStat]
    folders: list[tuple[str, int, int]]
    nodes: list[Node]
    edges: list[tuple[str, str]]
    signals: list[Signal]
    events: list[Event]
    behavior: Behavior | None = None
    behavior_error: str = ""


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def diff_lines(patch: str) -> tuple[list[str], list[str]]:
    added: list[str] = []
    removed: list[str] = []
    for line in patch.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:])
    return added, removed


def _stem(path: str) -> str:
    name = posixpath.basename(path)
    for suffix in (".cls-meta.xml", ".trigger-meta.xml", ".cls", ".trigger"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def classify(files: list[PrFile]) -> list[FileInfo]:
    tests: set[str] = set()
    for item in files:
        if item.path.endswith(".cls") and (_TEST_NAME.search(_stem(item.path)) or "@istest" in item.patch.casefold()):
            tests.add(_stem(item.path))
    infos: list[FileInfo] = []
    for item in files:
        lower = item.path.casefold()
        name = posixpath.basename(item.path)
        segments = set(lower.split("/")[:-1])
        if lower.endswith((".cls", ".cls-meta.xml")):
            category = "apex_test" if _stem(item.path) in tests else "apex"
        elif lower.endswith((".trigger", ".trigger-meta.xml")):
            category = "trigger"
        elif lower.endswith(".flow-meta.xml"):
            category = "flow"
        elif lower.endswith((".permissionset-meta.xml", ".profile-meta.xml", ".permissionsetgroup-meta.xml")):
            category = "perm"
        else:
            category = next((value for key, value in _SEGMENTS.items() if key in segments), "")
            if not category:
                category = "doc" if lower.endswith(_DOC_EXT) or lower.startswith((".github/", "docs/")) else "other"
        added, removed = diff_lines(item.patch)
        infos.append(FileInfo(item, category, name, added, removed))
    return infos


def analyze(pr: PullRequest) -> Analysis:
    infos = classify(pr.files)
    order = {key: index for index, (key, _label) in enumerate(CATEGORIES)}
    infos.sort(key=lambda item: (order[item.category], item.file.path.casefold()))
    categories = [CategoryStat(key, label) for key, label in CATEGORIES]
    by_key = {item.key: item for item in categories}
    for info in infos:
        by_key[info.category].files.append(info)
    categories = [item for item in categories if item.files]

    folders: dict[str, list[int]] = {}
    for info in infos:
        folder = posixpath.dirname(info.file.path) or "(racine)"
        total = folders.setdefault(folder, [0, 0])
        total[0] += info.file.additions
        total[1] += info.file.deletions
    folder_rows = sorted(((name, a, d) for name, (a, d) in folders.items()), key=lambda row: (-(row[1] + row[2]), row[0]))

    nodes = [
        Node(
            name=_stem(info.file.path),
            path=info.file.path,
            status=info.file.status,
            test=info.category == "apex_test",
            additions=info.file.additions,
            deletions=info.file.deletions,
        )
        for info in infos
        if info.is_node
    ]
    nodes.sort(key=lambda node: -(node.additions + node.deletions))
    nodes = nodes[:40]
    behavior: Behavior | None = None
    failure = ""
    if any(info.file.content for info in infos):
        try:
            behavior = build_behavior(infos)
        except Exception as exc:  # une analyse de code ne doit jamais empêcher le rapport
            failure = f"{type(exc).__name__}: {exc}"
    return Analysis(
        files=infos,
        categories=categories,
        folders=folder_rows,
        nodes=nodes,
        edges=_edges(infos, nodes),
        signals=_signals(pr, infos, categories),
        events=_events(pr),
        behavior=behavior,
        behavior_error=failure,
    )


def _edges(infos: list[FileInfo], nodes: list[Node]) -> list[tuple[str, str]]:
    names = [node.name for node in nodes if len(node.name) >= 3]
    if len(names) < 2:
        return []
    pattern = re.compile(r"\b(" + "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)) + r")\b")
    paths = {node.path for node in nodes}
    edges: list[tuple[str, str]] = []
    for info in infos:
        if info.file.path not in paths:
            continue
        source = _stem(info.file.path)
        text = "\n".join(info.added)
        for target in dict.fromkeys(pattern.findall(text)):
            if target != source and (source, target) not in edges:
                edges.append((source, target))
    return edges


def _files_text(items: list[FileInfo], limit: int = 6) -> str:
    names = [item.name for item in items]
    shown = ", ".join(names[:limit])
    return shown + (t(" et {count} autre(s)", count=len(names) - limit) if len(names) > limit else "")


def _signals(pr: PullRequest, infos: list[FileInfo], categories: list[CategoryStat]) -> list[Signal]:
    signals: list[Signal] = []
    apex = [info for info in infos if info.file.path.endswith(".cls")]
    non_test_apex = [info for info in apex if info.category == "apex"]

    stale = [info for info in infos if info.category == "apex_test" and any("seealldata=true" in line.replace(" ", "").casefold() for line in info.added)]
    if stale:
        signals.append(Signal("hi", t("SeeAllData=true dans un test"), t("Ajouté dans : {files}. Le test dépend des données de l'org.", files=_files_text(stale))))

    state = pr.mergeable_state.casefold()
    if state == "dirty":
        signals.append(Signal("hi", t("Conflits avec la branche de base"), t("GitHub indique des conflits avec {base}.", base=pr.base or t("la branche de base"))))
    elif state == "behind":
        signals.append(Signal("lo", t("Branche en retard"), t("La branche {head} est en retard sur {base}.", head=pr.head, base=pr.base)))

    latest: dict[str, str] = {}
    for review in sorted(pr.reviews, key=lambda item: item.date):
        if review.state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            latest[review.author] = review.state
    asked = [who for who, value in latest.items() if value == "CHANGES_REQUESTED"]
    if asked and not pr.merged:
        signals.append(Signal("hi", t("Modifications demandées en revue"), t("Revue défavorable de ") + ", ".join(asked) + t(" non levée.")))
    failed = [check.name for check in pr.checks if check.conclusion in {"failure", "timed_out", "cancelled", "action_required"}]
    if failed:
        signals.append(Signal("hi", t("Contrôles en échec"), ", ".join(failed[:8]) + (t(" et {count} autre(s)", count=len(failed) - 8) if len(failed) > 8 else "")))
    running = [check.name for check in pr.checks if check.status != "completed"]
    if running:
        signals.append(Signal("lo", t("Contrôles en cours"), ", ".join(running[:8])))

    broad = [
        info
        for info in infos
        if info.category == "perm"
        and any(re.search(r"<(modifyAllData|viewAllData)>\s*true", line, re.IGNORECASE) for line in info.added)
    ]
    if broad:
        signals.append(Signal("hi", t("Droit ModifyAllData ou ViewAllData ajouté"), t("Dans : {files}.", files=_files_text(broad))))

    without = [info for info in non_test_apex if any(re.search(r"\bwithout\s+sharing\b", line, re.IGNORECASE) for line in info.added)]
    if without:
        signals.append(Signal("mid", t("without sharing ajouté"), t("Dans : {files}. À justifier : le code ignore le partage des enregistrements.", files=_files_text(without))))

    ids = [info for info in apex if any(_ID_RE.search(line) for line in info.added)]
    if ids:
        signals.append(
            Signal(
                "mid",
                t("Identifiant Salesforce en dur (heuristique)"),
                t("Chaîne qui ressemble à un Id dans : {files}. À vérifier : un Id change d'une org à l'autre.", files=_files_text(ids)),
            )
        )

    tests = [info for info in infos if info.category == "apex_test"]
    test_text = "\n".join("\n".join(info.added) for info in tests)
    untested = [
        info
        for info in non_test_apex
        if info.file.status == "added" and not re.search(r"\b" + re.escape(_stem(info.file.path)) + r"\b", test_text)
    ]
    if untested:
        signals.append(
            Signal(
                "mid",
                t("Nouvelle classe sans test qui la cite"),
                t(
                    "Aucun test de la PR ne mentionne : {files}. Le test existe peut-être dans un fichier hors PR.",
                    files=_files_text(untested),
                ),
            )
        )

    total = pr.additions + pr.deletions or sum(item.file.additions + item.file.deletions for item in infos)
    if total > 1000 or len(infos) > 40:
        signals.append(
            Signal(
                "mid",
                t("PR volumineuse"),
                t("{count} fichiers, {total} lignes modifiées : la relecture est plus difficile, un découpage est à envisager.", count=len(infos), total=total),
            )
        )
    if pr.changed_files and pr.changed_files > len(infos):
        signals.append(
            Signal(
                "mid",
                t("Liste de fichiers incomplète"),
                t("GitHub annonce {announced} fichiers, {read} sont lus : l'analyse est partielle.", announced=pr.changed_files, read=len(infos)),
            )
        )
    nodiff = [info for info in infos if not info.file.patch and (info.file.additions or info.file.deletions)]
    if nodiff:
        signals.append(
            Signal(
                "lo",
                t("Diff non fourni par GitHub"),
                t("Trop gros ou binaire : {files}. Les signaux ne portent pas sur ces fichiers.", files=_files_text(nodiff)),
            )
        )

    debug = [info for info in non_test_apex if any("system.debug" in line.casefold() for line in info.added)]
    if debug:
        signals.append(Signal("lo", t("System.debug ajouté"), f"Dans : {_files_text(debug)}."))
    todo = [info for info in infos if any(re.search(r"\b(TODO|FIXME|HACK|XXX)\b", line) for line in info.added)]
    if todo:
        signals.append(Signal("lo", t("TODO ou FIXME ajouté"), f"Dans : {_files_text(todo)}."))
    if not pr.body.strip():
        signals.append(Signal("lo", t("Description vide"), t("La pull request n'a pas de description.")))
    if pr.draft:
        signals.append(Signal("lo", t("Brouillon"), t("La pull request est un brouillon.")))

    for key, text in (("perm", t("À relire : droits modifiés.")), ("flow", t("À relire : un flow se relit dans l'outil, pas dans le diff XML."))):
        stat = next((item for item in categories if item.key == key), None)
        if stat:
            signals.append(
                Signal("info", t("{count} fichier(s) : {label}", count=len(stat.files), label=t(stat.label).lower()), f"{text} {_files_text(stat.files)}.")
            )
    if tests:
        signals.append(
            Signal("ok", t("Tests modifiés dans la PR"), t("{count} classe(s) de test : {files}.", count=len(tests), files=_files_text(tests)))
        )
    if any(review.state == "APPROVED" for review in pr.reviews):
        who = sorted({review.author for review in pr.reviews if review.state == "APPROVED"})
        signals.append(Signal("ok", t("Revue approuvée"), t("Approuvée par ") + ", ".join(who) + "."))
    return signals


def _plain(value: str) -> str:
    return " ".join(re.sub(r"[`*]", "", value).split())


def _events(pr: PullRequest) -> list[Event]:
    events = [Event(parse_date(pr.created), "open", pr.author, t("Pull request ouverte"))]
    for commit in pr.commits:
        first = commit.message.strip().splitlines()[0] if commit.message.strip() else "(sans message)"
        events.append(Event(parse_date(commit.date), "commit", commit.author, f"{commit.sha} {first}"))
    for review in pr.reviews:
        if review.state == "PENDING":
            continue
        labels = {"APPROVED": t("approuvée"), "CHANGES_REQUESTED": t("modifications demandées"), "COMMENTED": t("commentaire de revue"), "DISMISSED": t("revue rejetée")}
        text = "Revue " + labels.get(review.state, review.state.casefold())
        if review.body.strip():
            text += " : " + _plain(review.body)
        events.append(Event(parse_date(review.date), "review", review.author, text))
    for comment in pr.comments:
        where = f" ({posixpath.basename(comment.path)})" if comment.path else ""
        events.append(Event(parse_date(comment.date), "comment", comment.author, t("Commentaire") + where + " : " + _plain(comment.body)))
    if pr.merged_at:
        events.append(Event(parse_date(pr.merged_at), "merge", "", t("Fusionnée")))
    elif pr.state == "closed" and pr.closed:
        events.append(Event(parse_date(pr.closed), "close", "", t("Fermée sans fusion")))
    floor = datetime.fromtimestamp(0).astimezone()
    events.sort(key=lambda item: item.when or floor)
    return events
