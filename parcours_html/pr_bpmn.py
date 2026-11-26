"""Dessin SVG des graphes orientés (vue d'ensemble, logigrammes, flows) et des diagrammes de séquence.

Le placement est un dessin en couches de gauche à droite : retrait des arcs de retour, rang par plus long chemin,
nœuds intermédiaires pour les arcs longs, ordre par barycentre, puis ajustement vertical. Tout est calculé ici, sans bibliothèque.
"""

from __future__ import annotations

import textwrap

from parcours_html.behavior import GEdge, GNode, Graph, Sequence
from parcours_html.pr_legend import _clip, _e, framed

CHAR = 7.1
MARGIN = 24
GAP_X = 86
GAP_Y = 22
LINE = 16.5


def _wrap(value: str, width: int, maximum: int = 3) -> list[str]:
    lines = textwrap.wrap(" ".join(value.split()), width=width, break_long_words=True) or [""]
    if len(lines) > maximum:
        lines = lines[:maximum]
        lines[-1] = lines[-1][: max(1, width - 1)].rstrip() + "…"
    return lines


class _Box:
    def __init__(self, node: GNode | None, width: float, height: float, lines: list[str]) -> None:
        self.node = node
        self.w = width
        self.h = height
        self.lines = lines
        self.x = 0.0
        self.y = 0.0  # centre vertical


def _measure(node: GNode) -> _Box:
    if node.shape == "gateway":
        lines = _wrap(node.label[0], 18)
        width = 130 if len(lines) == 1 and len(lines[0]) <= 10 else 200
        return _Box(node, width, 42 + LINE * len(lines) + (14 if len(lines) > 1 else 0), lines)
    if node.shape in {"start", "end"}:
        text = _clip(node.label[0], 40)
        return _Box(node, max(64, len(text) * CHAR + 30), 34, [text])
    if node.shape in {"entry", "class"}:
        lines = [_clip(node.label[0], 40)] + [_clip(item, 44) for item in node.label[1:3]]
        return _Box(node, min(320, max(200, max(len(item) for item in lines) * CHAR + 28)), 14 + 18 * len(lines), lines)
    if node.shape == "db":
        lines = [_clip(item, 34) for item in node.label[:6]]
        return _Box(node, max(176, max(len(item) for item in lines) * CHAR + 28), 30 + 17 * len(lines), lines)
    lines = [_clip(item, 42) for item in node.label] or [""]
    return _Box(node, min(320, max(112, max(len(item) for item in lines) * CHAR + 24)), 16 + LINE * len(lines), lines)


def _cubic(p0: tuple[float, float], p3: tuple[float, float], vertical: bool = False) -> str:
    """Segment de Bézier entre deux points : tangentes horizontales (gauche-droite) ou verticales (haut-bas)."""

    if vertical:
        mid = (p0[1] + p3[1]) / 2
        return f"C{p0[0]:.0f},{mid:.0f} {p3[0]:.0f},{mid:.0f} {p3[0]:.0f},{p3[1]:.0f}"
    mid = (p0[0] + p3[0]) / 2
    return f"C{mid:.0f},{p0[1]:.0f} {mid:.0f},{p3[1]:.0f} {p3[0]:.0f},{p3[1]:.0f}"


def _label_point(p0: tuple[float, float], p1: tuple[float, float], vertical: bool) -> tuple[float, float]:
    """Point d'un libellé, à 30 % du premier segment d'un arc (même courbe que ``_cubic``)."""

    t = 0.3
    u = 1 - t
    if vertical:
        mid = (p0[1] + p1[1]) / 2
        return (
            u**3 * p0[0] + 3 * u * u * t * p0[0] + 3 * u * t * t * p1[0] + t**3 * p1[0],
            u**3 * p0[1] + 3 * u * u * t * mid + 3 * u * t * t * mid + t**3 * p1[1],
        )
    mid = (p0[0] + p1[0]) / 2
    return (
        u**3 * p0[0] + 3 * u * u * t * mid + 3 * u * t * t * mid + t**3 * p1[0],
        u**3 * p0[1] + 3 * u * u * t * p0[1] + 3 * u * t * t * p1[1] + t**3 * p1[1],
    )


def graph_svg(graph: Graph, marker: str, legend: str = "", vertical: bool = False) -> str:
    """SVG du graphe : de gauche à droite, ou de haut en bas si ``vertical``."""

    boxes = [_measure(node) for node in graph.nodes]
    # La mise en page se calcule toujours de gauche à droite. En vue verticale, chaque boîte est placée avec
    # largeur et hauteur échangées, puis toutes les positions sont échangées (x, y) -> (y, x).
    layout = [_Box(box.node, box.h, box.w, box.lines) if vertical else box for box in boxes]

    def place(x: float, y: float) -> tuple[float, float]:
        return (y, x) if vertical else (x, y)

    index = {node.key: position for position, node in enumerate(graph.nodes)}
    merged: dict[tuple[int, int], GEdge] = {}
    for edge in graph.edges:
        if edge.src not in index or edge.dst not in index or edge.src == edge.dst:
            continue
        pair = (index[edge.src], index[edge.dst])
        if pair in merged:
            previous = merged[pair]
            if edge.label and edge.label not in previous.label.split(" / "):
                previous.label = f"{previous.label} / {edge.label}" if previous.label else edge.label
        else:
            merged[pair] = GEdge(edge.src, edge.dst, edge.label, edge.style)
    count = len(boxes)
    out: list[list[int]] = [[] for _ in range(count)]
    incoming = [0] * count
    for source, target in merged:
        out[source].append(target)
        incoming[target] += 1

    state = [0] * count
    back: set[tuple[int, int]] = set()
    post: list[int] = []

    def visit(node: int) -> None:
        state[node] = 1
        for target in out[node]:
            if state[target] == 1:
                back.add((node, target))
            elif state[target] == 0:
                visit(target)
        state[node] = 2
        post.append(node)

    for node in sorted(range(count), key=lambda item: (incoming[item] > 0, item)):
        if state[node] == 0:
            visit(node)
    forward = {pair for pair in merged if pair not in back}
    layer = [0] * count
    for node in reversed(post):
        for target in out[node]:
            if (node, target) in forward:
                layer[target] = max(layer[target], layer[node] + 1)

    items: list[_Box] = list(layout)
    item_layer = list(layer)
    chains: dict[tuple[int, int], list[int]] = {}
    for pair in forward:
        source, target = pair
        chain = [source]
        for step in range(layer[source] + 1, layer[target]):
            items.append(_Box(None, 0, 14, []))
            item_layer.append(step)
            chain.append(len(items) - 1)
        chain.append(target)
        chains[pair] = chain

    total_layers = max(item_layer) + 1 if item_layer else 1
    layers: list[list[int]] = [[] for _ in range(total_layers)]
    for position, value in enumerate(item_layer):
        layers[value].append(position)
    preds: dict[int, list[int]] = {position: [] for position in range(len(items))}
    succs: dict[int, list[int]] = {position: [] for position in range(len(items))}
    for chain in chains.values():
        for first, second in zip(chain, chain[1:]):
            succs[first].append(second)
            preds[second].append(first)

    def order(depth: int, neighbours: dict[int, list[int]], reference: list[int]) -> None:
        rank = {value: place for place, value in enumerate(reference)}
        current = {value: place for place, value in enumerate(layers[depth])}
        layers[depth].sort(
            key=lambda value: (sum(rank[n] for n in neighbours[value]) / len(neighbours[value]) if neighbours[value] else current[value], current[value])
        )

    for _ in range(6):
        for depth in range(1, total_layers):
            order(depth, preds, layers[depth - 1])
        for depth in range(total_layers - 2, -1, -1):
            order(depth, succs, layers[depth + 1])

    heights = [sum(items[value].h for value in column) + GAP_Y * max(0, len(column) - 1) for column in layers]
    tallest = max(heights, default=0)
    for depth, column in enumerate(layers):
        cursor = (tallest - heights[depth]) / 2
        for value in column:
            items[value].y = cursor + items[value].h / 2
            cursor += items[value].h + GAP_Y

    def relax(depth: int, neighbours: dict[int, list[int]]) -> None:
        bottom = -1e9
        for value in layers[depth]:
            wanted = (
                sum(items[n].y for n in neighbours[value]) / len(neighbours[value]) if neighbours[value] else items[value].y
            )
            items[value].y = max(wanted, bottom + GAP_Y + items[value].h / 2)
            bottom = items[value].y + items[value].h / 2

    for _ in range(4):
        for depth in range(1, total_layers):
            relax(depth, preds)
        for depth in range(total_layers - 2, -1, -1):
            relax(depth, succs)
    top = min((box.y - box.h / 2 for box in items), default=0)
    for box in items:
        box.y += MARGIN - top

    widths = [max((items[value].w for value in column), default=0) for column in layers]
    gaps = [GAP_X] * total_layers
    for pair, chain in chains.items():
        text = merged[pair].label
        if text:
            gaps[item_layer[chain[0]]] = max(gaps[item_layer[chain[0]]], min(240, len(_clip(text, 30)) * 6.3 * 1.15 + 34))
    left = MARGIN
    for depth, column in enumerate(layers):
        center = left + max(widths[depth], 20) / 2
        for value in column:
            items[value].x = center
        left += max(widths[depth], 20) + gaps[depth]
    width = left - gaps[-1] + MARGIN
    bottom = max((box.y + box.h / 2 for box in items), default=0)

    body: list[str] = []
    labels: list[str] = []
    counter = 0
    for pair, chain in chains.items():
        counter += 1
        edge = merged[pair]
        first = items[chain[0]]
        points = [(first.x + first.w / 2, first.y)]
        for value in chain[1:-1]:
            points.append((items[value].x, items[value].y))
        last = items[chain[-1]]
        points.append((last.x - last.w / 2, last.y))
        points = [place(x, y) for x, y in points]
        path = f"M{points[0][0]:.0f},{points[0][1]:.0f} " + " ".join(_cubic(a, b, vertical) for a, b in zip(points, points[1:]))
        css = "s-w s-wd b-fault" if edge.style == "fault" else "s-w s-wd" if edge.style == "dash" else "s-w"
        body.append(
            f'<path class="edge {css}" data-i="{counter}" data-s="b{pair[0]}" data-t="b{pair[1]}" data-k="0" d="{path}" marker-end="url(#{marker})"/>'
        )
        if edge.label:
            px, py = _label_point(points[0], points[1], vertical)
            labels.append(f'<text x="{px + 3:.0f}" y="{py - 5:.0f}" data-i="{counter}" class="b-lbl">{_e(_clip(edge.label, 30))}</text>')
    lane = bottom + 26
    for pair in sorted(back):
        counter += 1
        edge = merged[pair]
        source, target = items[pair[0]], items[pair[1]]
        sx, sy = place(source.x, source.y + source.h / 2)
        tx, ty = place(target.x, target.y + target.h / 2)
        css = "s-w s-wd b-fault" if edge.style == "fault" else "s-w s-wd"
        if vertical:
            # Retour : sort et revient par le côté droit, dans la voie située à droite de la colonne.
            d = f"M{sx:.0f},{sy:.0f} C{lane:.0f},{sy:.0f} {lane:.0f},{ty:.0f} {tx:.0f},{ty:.0f}"
            label_x, label_y = 0.75 * lane + 0.125 * (sx + tx), (sy + ty) / 2 - 5
        else:
            d = f"M{sx:.0f},{sy:.0f} C{sx:.0f},{lane:.0f} {tx:.0f},{lane:.0f} {tx:.0f},{ty:.0f}"
            label_x, label_y = (sx + tx) / 2, 0.75 * lane + 0.125 * (sy + ty) - 5
        body.append(
            f'<path class="edge {css}" data-i="{counter}" data-s="b{pair[0]}" data-t="b{pair[1]}" data-k="1" d="{d}" marker-end="url(#{marker})"/>'
        )
        if edge.label:
            labels.append(
                f'<text x="{label_x:.0f}" y="{label_y:.0f}" text-anchor="middle" data-i="{counter}" class="b-lbl">{_e(_clip(edge.label, 30))}</text>'
            )
        lane += 12
    height = (lane if back else bottom) + MARGIN

    for position, box in enumerate(boxes):
        box.x, box.y = place(items[position].x, items[position].y)
        body.append(_node(box, f"b{position}"))
    body.extend(labels)
    if vertical:
        width, height = height, width
    return framed(int(width), int(height), graph.title, body, marker, legend, ' data-o="v"' if vertical else "")


def _node(box: _Box, ident: str) -> str:
    node = box.node
    assert node is not None
    x, y, w, h = box.x - box.w / 2, box.y - box.h / 2, box.w, box.h
    cx, cy = box.x, box.y
    tip = node.tip or " · ".join(node.label)
    css = node.css
    if node.shape == "gateway":
        shape = f'<polygon class="b-gate" points="{cx:.0f},{y:.0f} {x + w:.0f},{cy:.0f} {cx:.0f},{y + h:.0f} {x:.0f},{cy:.0f}"/>'
        styles = ["b-g"] * len(box.lines)
    elif node.shape == "start":
        shape = f'<rect class="b-start" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h / 2:.0f}"/>'
        styles = ["b-t"]
    elif node.shape == "end":
        shape = f'<rect class="b-end {css}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{h / 2:.0f}"/>'
        styles = ["b-t"]
    elif node.shape == "entry":
        shape = f'<rect class="b-entry {css}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="10"/>'
        styles = ["b-t"] + ["b-m"] * 5
    elif node.shape == "class":
        shape = f'<rect class="b-class {css}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6"/>'
        styles = ["b-t"] + ["b-m"] * 5
    elif node.shape == "db":
        ry = 9
        shape = (
            f'<path class="b-db" d="M{x:.0f},{y + ry:.0f} A{w / 2:.0f},{ry} 0 0 1 {x + w:.0f},{y + ry:.0f} V{y + h - ry:.0f} '
            f'A{w / 2:.0f},{ry} 0 0 1 {x:.0f},{y + h - ry:.0f} Z"/>'
            f'<path class="s-w" d="M{x:.0f},{y + ry:.0f} A{w / 2:.0f},{ry} 0 0 0 {x + w:.0f},{y + ry:.0f}"/>'
        )
        styles = ["b-t"] + ["b-c"] * 5
        cy += 6
    else:
        shape = f'<rect class="b-task {css}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="8"/>'
        styles = ["b-t", "b-m"] + ["b-m"] * 4 if css.startswith("f-") else ["b-c"] * len(box.lines)
    first = cy - (len(box.lines) - 1) * LINE / 2 + 4
    text = "".join(
        f'<text x="{box.x:.0f}" y="{first + position * LINE:.0f}" class="{styles[position]}">{_e(line)}</text>'
        for position, line in enumerate(box.lines)
    )
    return (
        f'<g class="node" data-id="{ident}" data-x="{box.x:.0f}" data-y="{box.y:.0f}" data-w="{box.w:.0f}" data-h="{box.h:.0f}">'
        f"<title>{_e(tip)}</title>{shape}{text}</g>"
    )


# ---------------------------------------------------------------------------
# Diagramme de séquence
# ---------------------------------------------------------------------------

ROW = 34


def sequence_svg(sequence: Sequence, marker: str) -> str:
    people = sequence.participants
    index = {key: position for position, (key, _l, _c) in enumerate(people)}
    widths = [max(120, min(230, max(len(line) for line in label) * CHAR + 28)) for _key, label, _css in people]
    gaps = [max(30, (widths[i] + widths[i + 1]) / 2 + 24) for i in range(len(people) - 1)]
    needs: list[tuple[int, int, float]] = []
    for item in sequence.items:
        if item.kind != "msg" or item.src not in index or item.dst not in index:
            continue
        a, b = index[item.src], index[item.dst]
        text = len(_clip(item.label, 56)) * 6.4 + 36
        if a == b:
            if a < len(people) - 1:
                needs.append((a, a + 1, text + 40))
        else:
            needs.append((min(a, b), max(a, b), text))
    for a, b, need in sorted(needs, key=lambda row: row[1] - row[0]):
        have = sum(gaps[a:b])
        if have < need:
            extra = (need - have) / (b - a)
            for position in range(a, b):
                gaps[position] += extra
    centers = [MARGIN + widths[0] / 2]
    for gap in gaps:
        centers.append(centers[-1] + gap)
    last_label = max((len(_clip(item.label, 56)) for item in sequence.items if item.kind == "msg" and item.src == item.dst), default=0)
    total_width = int(centers[-1] + widths[-1] / 2 + MARGIN + (last_label * 6.4 + 50 if last_label else 0))

    header = 18 + max(len(label) for _key, label, _css in people) * 17
    y = header + 28
    frames: list[str] = []
    messages: list[str] = []
    stack: list[dict] = []
    for item in sequence.items:
        if item.kind == "msg" and item.src in index and item.dst in index:
            a, b = centers[index[item.src]], centers[index[item.dst]]
            for frame in stack:
                frame["min"] = min(frame["min"], a, b)
                frame["max"] = max(frame["max"], a, b + (46 if a == b else 0))
            css = {"db": "s-w b-db-line", "async": "s-w s-wd"}.get(item.style, "s-w")
            label = _e(_clip(item.label, 56))
            if item.src == item.dst:
                messages.append(
                    f'<path class="{css}" d="M{a:.0f},{y:.0f} h30 v18 h-30" marker-end="url(#{marker})"/>'
                    f'<text x="{a + 38:.0f}" y="{y + 9:.0f}" class="b-lbl">{label}</text>'
                )
                y += ROW + 8
            else:
                messages.append(
                    f'<path class="{css}" d="M{a:.0f},{y:.0f} L{b:.0f},{y:.0f}" marker-end="url(#{marker})"/>'
                    f'<text x="{(a + b) / 2:.0f}" y="{y - 6:.0f}" text-anchor="middle" class="b-lbl">{label}</text>'
                )
                y += ROW
        elif item.kind == "frame":
            stack.append({"y": y - 6, "min": 1e9, "max": -1e9, "tag": item.style, "label": item.label, "dividers": []})
            y += 26
        elif item.kind == "else" and stack:
            stack[-1]["dividers"].append((y - 4, item.label))
            y += 24
        elif item.kind == "end" and stack:
            frame = stack.pop()
            if frame["min"] > frame["max"]:
                continue
            x0, x1 = frame["min"] - 22, frame["max"] + 22
            top, bottom = frame["y"], y - 8
            tag = {"alt": "alt", "opt": "si", "loop": "boucle"}.get(frame["tag"], frame["tag"])
            frames.append(
                f'<rect class="b-frame" x="{x0:.0f}" y="{top:.0f}" width="{x1 - x0:.0f}" height="{bottom - top:.0f}" rx="3"/>'
                f'<rect class="b-tag" x="{x0:.0f}" y="{top:.0f}" width="{len(tag) * 7.4 + 14:.0f}" height="18" rx="3"/>'
                f'<text x="{x0 + 7:.0f}" y="{top + 13:.0f}" class="b-tagt">{_e(tag)}</text>'
                f'<text x="{x0 + len(tag) * 7.4 + 20:.0f}" y="{top + 14:.0f}" class="b-lbl">[{_e(frame["label"])}]</text>'
            )
            for divider_y, label in frame["dividers"]:
                frames.append(
                    f'<path class="s-w s-wd" d="M{x0:.0f},{divider_y:.0f} L{x1:.0f},{divider_y:.0f}"/>'
                    f'<text x="{x0 + 8:.0f}" y="{divider_y + 14:.0f}" class="b-lbl">[{_e(label)}]</text>'
                )
            for parent in stack:
                parent["min"] = min(parent["min"], x0 - 6)
                parent["max"] = max(parent["max"], x1 + 6)
            y += 6
    height = int(y + 24)
    body: list[str] = []
    for position, (key, label, css) in enumerate(people):
        body.append(f'<path class="b-life" d="M{centers[position]:.0f},{header:.0f} L{centers[position]:.0f},{height - 12}"/>')
    body.extend(frames)
    body.extend(messages)
    for position, (key, label, css) in enumerate(people):
        w = widths[position]
        box_h = 18 + len(label) * 17
        x = centers[position] - w / 2
        lines = "".join(
            f'<text x="{centers[position]:.0f}" y="{16 + line * 17 + 8:.0f}" class="{"b-t" if line == 0 else "b-m"}">{_e(_clip(text, 30))}</text>'
            for line, text in enumerate(label)
            if text
        )
        body.append(
            f'<g><title>{_e(" · ".join(label))}</title>'
            f'<rect class="b-part {css}" x="{x:.0f}" y="4" width="{w:.0f}" height="{box_h:.0f}" rx="6"/>{lines}</g>'
        )
    return framed(max(total_width, 420), height, sequence.title, body, marker, "sequence")
