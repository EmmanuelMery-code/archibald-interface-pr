"""Graphes de nœuds propres à la pull request : répartition par type de fichier et dépendances entre classes."""

from __future__ import annotations

from parcours_html.i18n import t
from parcours_html.behavior import GEdge, GNode, Graph
from parcours_html.github_pr import PullRequest
from parcours_html.pr_analysis import Analysis


def types_graph(pr: PullRequest, analysis: Analysis) -> Graph:
    cats = analysis.categories
    commits = len(pr.commits) or pr.commit_count
    added = pr.additions or sum(item.additions for item in cats)
    removed = pr.deletions or sum(item.deletions for item in cats)
    nodes = [
        GNode(
            "pr",
            [f"PR #{pr.ref.number}", f"{pr.head} → {pr.base}", f"{commits} commit(s) · {len(analysis.files)} fichier(s) · +{added} −{removed}"],
            "entry",
            "",
            f"{pr.title}\npar {pr.author or '?'}",
        )
    ]
    edges: list[GEdge] = []
    for stat in cats:
        names = [item.name for item in stat.files]
        shown = ", ".join(names[:2]) + (f" … +{len(names) - 2}" if len(names) > 2 else "")
        key = f"t-{stat.key}"
        nodes.append(
            GNode(key, [t(stat.label), t("{count} fichier(s) · +{additions} −{deletions}", count=len(stat.files), additions=stat.additions, deletions=stat.deletions), shown], "class", "", "\n".join(names))
        )
        edges.append(GEdge("pr", key))
    return Graph(
        t("Répartition par type"),
        t("Les fichiers sont regroupés par type de métadonnée Salesforce d'après leur chemin. Survolez un type pour lister ses fichiers."),
        nodes,
        edges,
    )


def dependency_graph(analysis: Analysis) -> Graph:
    nodes = []
    for node in analysis.nodes:
        state = node.status if node.status in {"added", "removed"} else "modified"
        stats = f"+{node.additions} −{node.deletions}"
        nodes.append(
            GNode(
                node.name,
                [node.name, (t("test · ") if node.test else "") + stats],
                "class",
                f"n-{state}" + (" n-test" if node.test else ""),
                node.path,
            )
        )
    known = {node.key for node in nodes}
    edges = [GEdge(source, target) for source, target in analysis.edges if source in known and target in known]
    return Graph(
        t("Dépendances entre classes Apex modifiées"),
        t("Une flèche va d'une classe vers une autre lorsque son nom apparaît dans les lignes ajoutées de la première. Les appels vers des classes non modifiées par la PR ne sont pas représentés."),
        nodes,
        edges,
    )
