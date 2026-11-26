"""Texte Mermaid des graphiques (flowchart et sequenceDiagram), à coller dans mermaid.live ou un fichier Markdown."""

from __future__ import annotations

from parcours_html.behavior import Graph, Sequence


def _text(value: str) -> str:
    """Texte sûr dans un libellé entre guillemets : les caractères spéciaux deviennent des entités Mermaid."""

    out = " ".join(value.split())
    for char, code in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;"), (";", "#59;"), ("|", "#124;"), ("`", "#96;")):
        out = out.replace(char, code)
    return out


def graph_text(graph: Graph, direction: str = "LR") -> str:
    """Texte Mermaid du graphe ; ``direction`` : LR (gauche-droite) ou TD (haut-bas)."""

    ids = {node.key: f"n{position}" for position, node in enumerate(graph.nodes)}
    lines = [f"%% {graph.title}", f"flowchart {direction}"]
    for node in graph.nodes:
        label = "<br/>".join(_text(item) for item in node.label if item) or " "
        key = ids[node.key]
        if node.shape == "gateway":
            lines.append(f'  {key}{{"{label}"}}')
        elif node.shape in {"start", "end"}:
            lines.append(f'  {key}(["{label}"])')
        elif node.shape == "db":
            lines.append(f'  {key}[("{label}")]')
        else:
            lines.append(f'  {key}["{label}"]')
    for edge in graph.edges:
        if edge.src not in ids or edge.dst not in ids:
            continue
        arrow = "-.->" if edge.style in {"dash", "fault"} else "-->"
        label = f'|"{_text(edge.label)}"|' if edge.label else ""
        lines.append(f"  {ids[edge.src]} {arrow}{label} {ids[edge.dst]}")
    return "\n".join(lines) + "\n"


def sequence_text(sequence: Sequence) -> str:
    ids = {key: f"p{position}" for position, (key, _label, _css) in enumerate(sequence.participants)}
    lines = [f"%% {sequence.title}", "sequenceDiagram"]
    for key, label, _css in sequence.participants:
        lines.append(f"  participant {ids[key]} as {'<br/>'.join(_text(item) for item in label if item)}")
    for item in sequence.items:
        if item.kind == "msg" and item.src in ids and item.dst in ids:
            arrow = "-->>" if item.style == "async" else "->>"
            lines.append(f"  {ids[item.src]}{arrow}{ids[item.dst]}: {_text(item.label)}")
        elif item.kind == "frame":
            word = {"loop": "loop", "opt": "opt"}.get(item.style, "alt")
            lines.append(f"  {word} {_text(item.label)}")
        elif item.kind == "else":
            lines.append(f"  else {_text(item.label)}")
        elif item.kind == "end":
            lines.append("  end")
    return "\n".join(lines) + "\n"
