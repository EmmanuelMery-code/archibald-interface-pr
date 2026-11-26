"""Placement des boîtes et tracé orthogonal des relations.

Les objets référencés sont au-dessus des objets qui les citent. Les flèches
d'un même étage passent dans des couloirs distincts, et celles qui sautent
plusieurs étages longent le bord du schéma. Deux boîtes ne partagent pas
la même surface, et une flèche ne traverse pas une boîte.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from parcours_html.model_graph import (
    OVERVIEW,
    ModelLink,
    ModelTab,
    OrgObject,
    _clip,
    body_lines,
    object_nature,
    split_lines,
)

BOX_MIN_W = 168
BOX_MAX_W = 280
GAP_X = 56
LANE = 22
MARGIN = 36
GUTTER = 28


@dataclass
class Box:
    name: str
    x: float
    y: float
    w: float
    h: float
    kind: str
    lines: list[str]
    extra: list[str] = field(default_factory=list)
    subtitle: str = ""
    squad: str = ""
    header: float = 28
    shared: bool = False

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass
class Arrow:
    source: str
    target: str
    label: str
    detail: str
    dashed: bool
    source_card: str
    target_card: str
    points: list[tuple[float, float]] = field(default_factory=list)
    label_x: float = 0
    label_y: float = 0
    label_w: float = 0


@dataclass
class Diagram:
    boxes: list[Box]
    arrows: list[Arrow]
    width: float
    height: float


@dataclass(frozen=True)
class Bundle:
    source: str
    target: str
    label: str
    detail: str
    dashed: bool
    source_card: str
    target_card: str


def layout_tab(tab: ModelTab, objects: dict[str, OrgObject]) -> Diagram:
    bundles = _bundles(tab.links)
    boxes = {
        name: _box(name, objects[name], tab, _foreign_keys(tab, name))
        for name in tab.object_names
        if name in objects
    }
    if not bundles:
        return _grid(list(boxes.values()))
    ranks = _ranks(list(boxes.values()), bundles)
    levels = _order(ranks, bundles)
    return _place(levels, boxes, bundles)


def _box(name: str, obj: OrgObject, tab: ModelTab, foreign_keys: list[str]) -> Box:
    shown, extra = split_lines(body_lines(obj, foreign_keys))
    squad = tab.squads.get(name, "")
    subtitle = _clip(squad, 48) if squad else ""
    name_width = 8.4 * len(name) + 24
    subtitle_width = 6.4 * len(subtitle) + 24 if subtitle else 0
    line_width = max(_line_width(line) for line in (*shown, *extra))
    width = max(BOX_MIN_W, name_width, subtitle_width, line_width)
    header = 44 if subtitle else 28
    height = header + 12 + 16 * len(shown)
    return Box(
        name=name,
        x=0,
        y=0,
        w=width,
        h=height,
        kind=object_nature(obj),
        lines=shown,
        extra=extra,
        subtitle=subtitle,
        squad=squad,
        header=header,
        shared=name in tab.hub_names and tab.kind != OVERVIEW,
    )


def _line_width(line) -> float:
    mark = 16 if line.required else 0
    return 7.1 * len(line.text) + 22 + mark


def _foreign_keys(tab: ModelTab, name: str) -> list[str]:
    keys: list[str] = []
    for link in tab.links:
        if link.source == name and link.field_name not in keys:
            keys.append(link.field_name)
    return keys


def _bundles(links: list[ModelLink]) -> list[Bundle]:
    grouped: dict[tuple[str, str], list[ModelLink]] = defaultdict(list)
    for link in links:
        grouped[(link.source, link.target)].append(link)
    bundles: list[Bundle] = []
    for (source, target), items in sorted(grouped.items()):
        names = [item.field_name for item in items]
        if len(names) == 1:
            label = _clip_label(names[0], 26)
        else:
            label = f"{_clip_label(names[0], 18)} +{len(names) - 1}"
        master = any(item.is_master_detail for item in items)
        required = all(item.required or item.is_master_detail for item in items)
        bundles.append(
            Bundle(
                source=source,
                target=target,
                label=label,
                detail=", ".join(names),
                dashed=not any(item.is_direct for item in items),
                source_card="0..*",
                target_card="1" if master or required else "0..1",
            )
        )
    return bundles


def _ranks(boxes: list[Box], bundles: list[Bundle]) -> dict[str, int]:
    parents: dict[str, set[str]] = defaultdict(set)
    for bundle in bundles:
        parents[bundle.source].add(bundle.target)
    removed: set[tuple[str, str]] = set()
    color: dict[str, int] = {}

    def visit(name: str) -> None:
        color[name] = 1
        for parent in sorted(parents[name], key=str.lower):
            state = color.get(parent, 0)
            if state == 1:
                removed.add((name, parent))
            elif state == 0:
                visit(parent)
        color[name] = 2

    for box in boxes:
        if color.get(box.name, 0) == 0:
            visit(box.name)

    memo: dict[str, int] = {}

    def rank(name: str, stack: set[str]) -> int:
        if name in memo:
            return memo[name]
        if name in stack:
            return 0
        stack.add(name)
        above = [parent for parent in parents[name] if (name, parent) not in removed]
        memo[name] = 0 if not above else 1 + max(rank(parent, stack) for parent in above)
        stack.remove(name)
        return memo[name]

    return {box.name: rank(box.name, set()) for box in boxes}


def _order(ranks: dict[str, int], bundles: list[Bundle]) -> dict[int, list[str]]:
    levels: dict[int, list[str]] = defaultdict(list)
    for name, rank in ranks.items():
        levels[rank].append(name)
    for rank in levels:
        levels[rank].sort(key=str.lower)
    parents: dict[str, list[str]] = defaultdict(list)
    children: dict[str, list[str]] = defaultdict(list)
    for bundle in bundles:
        parents[bundle.source].append(bundle.target)
        children[bundle.target].append(bundle.source)

    def bary(name: str, neighbours: list[str], index: dict[str, float]) -> float:
        known = [index[item] for item in neighbours if item in index]
        if not known:
            return index.get(name, 0)
        return sum(known) / len(known)

    for _ in range(8):
        index = {name: position for names in levels.values() for position, name in enumerate(names)}
        for rank in sorted(levels)[1:]:
            levels[rank].sort(key=lambda name: (bary(name, parents[name], index), name.lower()))
        index = {name: position for names in levels.values() for position, name in enumerate(names)}
        for rank in sorted(levels, reverse=True)[:-1]:
            levels[rank].sort(key=lambda name: (bary(name, children[name], index), name.lower()))
    return dict(levels)


def _place(levels: dict[int, list[str]], boxes: dict[str, Box], bundles: list[Bundle]) -> Diagram:
    ranks = _ranks(list(boxes.values()), bundles)
    row_w = {
        rank: sum(boxes[name].w for name in names) + GAP_X * (len(names) - 1)
        for rank, names in levels.items()
    }
    width = max(row_w.values(), default=BOX_MIN_W)
    cursor_x: dict[str, float] = {}
    for rank, names in levels.items():
        x = MARGIN + (width - row_w[rank]) / 2
        for name in names:
            boxes[name].x = x
            cursor_x[name] = x
            x += boxes[name].w + GAP_X

    classified = [_classify(bundle, ranks) for bundle in bundles]
    ports = _ports(classified, boxes)
    lane_of, lane_count = _lanes(classified, boxes, ports, ranks)
    rank_h = {rank: max(boxes[name].h for name in names) for rank, names in levels.items()}
    gap_h = {rank: 28 + LANE * lane_count.get(rank, 0) for rank in levels if rank < max(levels)}
    top_h = 28 + LANE * lane_count.get(-1, 0)

    y = MARGIN + top_h
    rank_y: dict[int, float] = {}
    for rank in sorted(levels):
        rank_y[rank] = y
        for name in levels[rank]:
            boxes[name].y = y
        y += rank_h[rank]
        if rank in gap_h:
            y += gap_h[rank]
    content_bottom = y

    right = max(box.right for box in boxes.values())
    left = min(box.x for box in boxes.values())
    long_edges = [item for item in classified if item[0] == "long"]
    back_edges = [item for item in classified if item[0] == "back"]
    right_slot = {id(item[1]): index for index, item in enumerate(long_edges)}
    left_slot = {id(item[1]): index for index, item in enumerate(back_edges)}
    gutter_right = right + GUTTER
    gutter_left = left - GUTTER - 16 * max(len(back_edges) - 1, 0)

    arrows: list[Arrow] = []
    for kind, bundle in classified:
        arrow = Arrow(
            source=bundle.source,
            target=bundle.target,
            label=bundle.label,
            detail=bundle.detail,
            dashed=bundle.dashed,
            source_card=bundle.source_card,
            target_card=bundle.target_card,
        )
        source = boxes[bundle.source]
        target = boxes[bundle.target]
        sx = ports[(id(bundle), bundle.source)]
        tx = ports[(id(bundle), bundle.target)]
        if kind == "back":
            gx = gutter_left - 16 * left_slot[id(bundle)]
            exit_lane = _lane_y(ranks[bundle.source], lane_of[("back", id(bundle))], rank_y, rank_h, gap_h, top_h)
            entry_gap = ranks[bundle.target] - 1
            entry_lane = exit_lane if entry_gap == ranks[bundle.source] else _lane_y(
                entry_gap, lane_of[("back-entry", id(bundle))], rank_y, rank_h, gap_h, top_h
            )
            arrow.points = _outside(
                [
                    (sx, source.bottom),
                    (sx, exit_lane),
                    (gx, exit_lane),
                    (gx, entry_lane),
                    (tx, entry_lane),
                    (tx, target.y),
                ],
                source,
                target,
            )
        elif kind == "long":
            gx = gutter_right + 16 * right_slot[id(bundle)]
            exit_lane = _lane_y(ranks[bundle.source] - 1, lane_of[("long", id(bundle))], rank_y, rank_h, gap_h, top_h)
            entry_lane = _lane_y(ranks[bundle.target], lane_of[("entry", id(bundle))], rank_y, rank_h, gap_h, top_h)
            arrow.points = _outside(
                [
                    (sx, source.y),
                    (sx, exit_lane),
                    (gx, exit_lane),
                    (gx, entry_lane),
                    (tx, entry_lane),
                    (tx, target.bottom),
                ],
                source,
                target,
            )
        else:
            gap = ranks[bundle.source] - 1 if kind == "same" else ranks[bundle.target]
            lane = _lane_y(gap, lane_of[(kind, id(bundle))], rank_y, rank_h, gap_h, top_h)
            end_y = target.y if kind == "same" else target.bottom
            arrow.points = _outside([(sx, source.y), (sx, lane), (tx, lane), (tx, end_y)], source, target)
        _place_label(arrow)
        arrows.append(arrow)

    _separate_labels(arrows)
    diagram = Diagram(boxes=list(boxes.values()), arrows=arrows, width=right + MARGIN, height=content_bottom + MARGIN)
    _shift(diagram, gutter_left, gutter_right)
    return diagram


def _classify(bundle: Bundle, ranks: dict[str, int]) -> tuple[str, Bundle]:
    if ranks[bundle.source] == ranks[bundle.target]:
        return "same", bundle
    if ranks[bundle.target] < ranks[bundle.source] - 1:
        return "long", bundle
    if ranks[bundle.target] < ranks[bundle.source]:
        return "forward", bundle
    return "back", bundle


def _ports(classified: list[tuple[str, Bundle]], boxes: dict[str, Box]) -> dict[tuple[int, str], float]:
    groups: dict[tuple[str, str], list[tuple[str, Bundle]]] = defaultdict(list)
    for kind, bundle in classified:
        groups[(bundle.source, "bottom" if kind == "back" else "top")].append((kind, bundle))
        target_side = "top" if kind in {"same", "back"} else "bottom"
        groups[(bundle.target, target_side)].append((kind, bundle))
    ports: dict[tuple[int, str], float] = {}
    for (name, side), items in groups.items():
        box = boxes[name]

        def other_x(item: tuple[str, Bundle]) -> float:
            bundle = item[1]
            other = bundle.target if bundle.source == name else bundle.source
            return boxes[other].x

        ordered = sorted(items, key=lambda item: (other_x(item), item[1].label.lower()))
        xs = _spread(len(ordered), box.x + 16, box.right - 16)
        for (kind, bundle), x in zip(ordered, xs):
            ports[(id(bundle), name)] = x
    return ports


def _spread(count: int, left: float, right: float) -> list[float]:
    if count <= 1 or right <= left:
        return [(left + right) / 2]
    step = (right - left) / (count - 1)
    return [left + index * step for index in range(count)]


def _lanes(
    classified: list[tuple[str, Bundle]],
    boxes: dict[str, Box],
    ports: dict[tuple[int, str], float],
    ranks: dict[str, int],
) -> tuple[dict[tuple[str, int], int], dict[int, int]]:
    spans: dict[int, list[tuple[float, float, tuple[str, int]]]] = defaultdict(list)
    for kind, bundle in classified:
        sx = ports[(id(bundle), bundle.source)]
        tx = ports[(id(bundle), bundle.target)]
        if kind == "forward":
            spans[ranks[bundle.target]].append((min(sx, tx), max(sx, tx), (kind, id(bundle))))
        elif kind == "same":
            spans[ranks[bundle.source] - 1].append((min(sx, tx), max(sx, tx), (kind, id(bundle))))
        elif kind == "long":
            spans[ranks[bundle.source] - 1].append((sx, sx + 2000, ("long", id(bundle))))
            spans[ranks[bundle.target]].append((tx, tx + 2000, ("entry", id(bundle))))
        else:
            spans[ranks[bundle.source]].append((sx - 2000, sx, ("back", id(bundle))))
            if ranks[bundle.target] - 1 != ranks[bundle.source]:
                spans[ranks[bundle.target] - 1].append((tx - 2000, tx, ("back-entry", id(bundle))))
    lane_of: dict[tuple[str, int], int] = {}
    counts: dict[int, int] = {}
    for gap, items in spans.items():
        lanes: list[float] = []
        for start, end, key in sorted(items, key=lambda item: (item[0], item[1])):
            chosen = next((index for index, lane_end in enumerate(lanes) if start >= lane_end + 12), None)
            if chosen is None:
                chosen = len(lanes)
                lanes.append(end)
            else:
                lanes[chosen] = end
            lane_of[key] = chosen
        counts[gap] = len(lanes)
    return lane_of, counts


def _lane_y(
    gap: int,
    index: int,
    rank_y: dict[int, float],
    rank_h: dict[int, float],
    gap_h: dict[int, float],
    top_h: float,
) -> float:
    if gap < 0:
        return MARGIN + 14 + index * LANE
    return rank_y[gap] + rank_h[gap] + 14 + index * LANE


def _outside(
    points: list[tuple[float, float]],
    source: Box,
    target: Box,
) -> list[tuple[float, float]]:
    cleaned = [points[0]]
    for point in points[1:]:
        if abs(point[0] - cleaned[-1][0]) < 0.5 and abs(point[1] - cleaned[-1][1]) < 0.5:
            continue
        cleaned.append(point)
    start = _pull(cleaned[0], cleaned[1], source, away=True)
    end = _pull(cleaned[-1], cleaned[-2], target, away=True)
    cleaned[0] = start
    cleaned[-1] = end
    return cleaned


def _pull(
    point: tuple[float, float],
    other: tuple[float, float],
    box: Box,
    away: bool,
) -> tuple[float, float]:
    x, y = point
    ox, oy = other
    if abs(ox - x) >= abs(oy - y):
        return (x + (6 if ox > x else -6), y)
    return (x, y + (6 if oy > y else -6))


def _clip_label(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def _place_label(arrow: Arrow) -> None:
    segments = _segments(arrow.points)
    horizontals = [item for item in segments if abs(item[2] - item[0]) >= abs(item[3] - item[1]) and abs(item[2] - item[0]) >= 16]
    best = min(horizontals or segments, key=lambda item: abs(item[2] - item[0]) or 1)
    x1, y1, x2, y2 = best
    span = x2 - x1
    if abs(span) > 220:
        arrow.label_x = x1 + (72 if span > 0 else -72)
    else:
        arrow.label_x = (x1 + x2) / 2
    arrow.label_y = (y1 + y2) / 2 + 11
    arrow.label_w = 6.6 * len(arrow.label) + 10


def _separate_labels(arrows: list[Arrow]) -> None:
    placed: list[tuple[float, float, float, float]] = []
    for arrow in arrows:
        left = arrow.label_x - arrow.label_w / 2
        top = arrow.label_y - 11
        for _ in range(12):
            rect = (left, top, left + arrow.label_w, top + 14)
            if not any(_rects_overlap(rect, other) for other in placed):
                break
            left += arrow.label_w + 6
            top = arrow.label_y - 11
        arrow.label_x = left + arrow.label_w / 2
        arrow.label_y = top + 11
        placed.append((left, top, left + arrow.label_w, top + 14))


def _segments(points: list[tuple[float, float]]) -> list[tuple[float, float, float, float]]:
    return [
        (points[index][0], points[index][1], points[index + 1][0], points[index + 1][1])
        for index in range(len(points) - 1)
    ]


def _rects_overlap(
    one: tuple[float, float, float, float],
    other: tuple[float, float, float, float],
) -> bool:
    return not (one[2] <= other[0] or other[2] <= one[0] or one[3] <= other[1] or other[3] <= one[1])


def _grid(boxes: list[Box]) -> Diagram:
    columns = 4 if len(boxes) > 4 else max(1, len(boxes))
    ordered = sorted(boxes, key=lambda box: box.name.lower())
    row_h: dict[int, float] = {}
    for index, box in enumerate(ordered):
        row_h[index // columns] = max(row_h.get(index // columns, 0), box.h)
    y = MARGIN
    tops: dict[int, float] = {}
    for row in sorted(row_h):
        tops[row] = y
        y += row_h[row] + 28
    for index, box in enumerate(ordered):
        column = index % columns
        row = index // columns
        box.x = MARGIN + column * (BOX_MAX_W + GAP_X)
        box.y = tops[row]
    width = MARGIN + columns * (BOX_MAX_W + GAP_X)
    return Diagram(boxes=ordered, arrows=[], width=width, height=y + MARGIN)


def _shift(diagram: Diagram, gutter_left: float, gutter_right: float) -> None:
    xs = [box.x for box in diagram.boxes]
    ys = [box.y for box in diagram.boxes]
    for arrow in diagram.arrows:
        xs.extend(point[0] for point in arrow.points)
        ys.extend(point[1] for point in arrow.points)
        xs.append(arrow.label_x - arrow.label_w / 2)
    min_x = min(xs)
    min_y = min(ys)
    dx = MARGIN - min_x
    dy = MARGIN - min_y
    for box in diagram.boxes:
        box.x += dx
        box.y += dy
    for arrow in diagram.arrows:
        arrow.points = [(x + dx, y + dy) for x, y in arrow.points]
        arrow.label_x += dx
        arrow.label_y += dy
    diagram.width = max(box.right for box in diagram.boxes) + MARGIN
    diagram.height = max(box.bottom for box in diagram.boxes) + MARGIN
    for arrow in diagram.arrows:
        diagram.width = max(diagram.width, max(point[0] for point in arrow.points) + MARGIN)
        diagram.height = max(diagram.height, max(point[1] for point in arrow.points) + MARGIN)
        diagram.width = max(diagram.width, arrow.label_x + arrow.label_w / 2 + MARGIN)
    if gutter_right:
        diagram.width = max(diagram.width, gutter_right + dx + MARGIN)


def overlaps(diagram: Diagram) -> list[str]:
    """Contrôles géométriques : boîtes disjointes, flèches hors des boîtes."""

    issues: list[str] = []
    boxes = diagram.boxes
    for index, box in enumerate(boxes):
        for other in boxes[index + 1 :]:
            if _rects_overlap(
                (box.x - 4, box.y - 4, box.right + 4, box.bottom + 4),
                (other.x, other.y, other.right, other.bottom),
            ):
                issues.append(f"boites {box.name} et {other.name}")
    for arrow in diagram.arrows:
        for x1, y1, x2, y2 in _segments(arrow.points):
            for box in boxes:
                if _segment_hits(x1, y1, x2, y2, box):
                    issues.append(f"fleche {arrow.source}->{arrow.target} traverse {box.name}")
    return issues


def _segment_hits(x1: float, y1: float, x2: float, y2: float, box: Box) -> bool:
    inset = 2
    left, right = box.x + inset, box.right - inset
    top, bottom = box.y + inset, box.bottom - inset
    if right <= left or bottom <= top:
        return False
    if abs(x1 - x2) < 0.5:
        x = x1
        if x <= left or x >= right:
            return False
        lo, hi = sorted((y1, y2))
        return hi > top and lo < bottom
    if abs(y1 - y2) < 0.5:
        y = y1
        if y <= top or y >= bottom:
            return False
        lo, hi = sorted((x1, x2))
        return hi > left and lo < right
    return False
