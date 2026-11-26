"""Mise en page SVG de la planche d'architecture."""

from __future__ import annotations

from dataclasses import dataclass

from parcours_html.assemble import Diagram, EtlBand, FlowModule
from parcours_html.textutil import xml_escape

MOD_H = 48
MOD_GAP = 10
FIRST_Y = 235
SF_X, SF_Y, SF_W = 240, 180, 450
MOD_X, MOD_W = 258, 414
APIM_X, APIM_W = 770, 230
TGT_X, TGT_W = 1060, 360
SF_RIGHT = MOD_X + MOD_W
APIM_RIGHT = APIM_X + APIM_W
TGT_RIGHT = TGT_X + TGT_W

CHIP_WIDTH = {
    "ADFS": 40,
    "CIAM": 40,
    "Bearer token": 104,
    "OAuth AM": 72,
    "appel OWEN": 104,
}
CHAR_W = {"tt": 8.0, "ts": 7.0, "th": 9.0, "lbl": 6.4, "lblb": 6.8, "t": 7.2}
LINE_H = {"tt": 16, "ts": 14, "th": 18, "lbl": 13, "lblb": 14, "t": 16}


@dataclass
class _Row:
    height: int
    title: list[str]
    subtitle: list[str]
    target_title: list[str]
    target_sub: list[str]
    chips: list[list[tuple[str, int]]]
    caption: list[str]
    future: list[str]


def render_svg(diagram: Diagram) -> str:
    identity_h = _identity_height(diagram)
    sf_y = 30 + identity_h + 50
    rows = [_row(module) for module in diagram.modules]
    head = max(
        _head_span(diagram.sf_title, diagram.sf_subtitle, SF_W - 36),
        _head_span(diagram.apim_title, diagram.apim_subtitle, APIM_W - 28),
    )
    first_y = sf_y + max(55, 16 + head)
    placed: list[tuple[FlowModule, _Row, int]] = []
    cursor = first_y
    for module, row in zip(diagram.modules, rows):
        placed.append((module, row, cursor))
        cursor += row.height + MOD_GAP
    positions = {module.key: top for module, _row_info, top in placed}
    heights = {module.key: row.height for module, row, _top in placed}
    last_bottom = (placed[-1][2] + placed[-1][1].height) if placed else first_y
    sf_h = last_bottom + 13 - sf_y
    sf_bottom = sf_y + sf_h
    flow = [(module, row, top) for module, row, top in placed if module.role == "flow"]
    apim_h = (flow[-1][2] + flow[-1][1].height + 9 - sf_y) if flow else 220
    etl_y = sf_bottom + 60 if diagram.etl else 0
    etl_h = _etl_height(diagram.etl) if diagram.etl else 0
    if diagram.etl:
        view_h = etl_y + etl_h + 36
    else:
        view_h = sf_bottom + 36

    parts = [
        f'<svg viewBox="0 0 1440 {view_h}" width="1440" height="{view_h}" data-zoom="1" data-base-width="1440" data-base-height="{view_h}" xmlns="http://www.w3.org/2000/svg" aria-label="{xml_escape(diagram.sf_title)}">',
        _defs(),
        _identity(diagram, identity_h, sf_y),
        _zone(SF_X, sf_y, SF_W, sf_h, "zone-sf"),
        _block(258, sf_y + 28, _wrap(diagram.sf_title, SF_W - 36, "th"), "th c-sf"),
        _block(258, sf_y + 28 + _line_span(diagram.sf_title, SF_W - 36, "th") + 4, _wrap(diagram.sf_subtitle, SF_W - 36, "ts"), "ts"),
        _linked(
            diagram.apim_href,
            [
                _zone(APIM_X, sf_y, APIM_W, apim_h, "zone-apim"),
                _block(786, sf_y + 28, _wrap(diagram.apim_title, APIM_W - 28, "th"), "th c-apim"),
                _block(786, sf_y + 28 + _line_span(diagram.apim_title, APIM_W - 28, "th") + 4, _wrap(diagram.apim_subtitle, APIM_W - 28, "ts"), "ts"),
            ],
            APIM_X + APIM_W - 14,
            sf_y + 20,
        ),
    ]
    for module, row, top in placed:
        parts.append(_module_block(module, row, top))
    if diagram.url_items:
        parts.append(_url_panel(diagram, sf_bottom))
    parts.append(_uses_wire(diagram, positions, heights, identity_h))
    if diagram.etl:
        parts.extend(_etl(diagram.etl, etl_y, sf_bottom, positions, heights, diagram))
    if diagram.fasst_loop and "fasst-maj" in positions and "fasst-out" in positions:
        parts.append(_fasst_loop(positions, heights))
    parts.append("</svg>")
    return "\n".join(parts)


def _defs() -> str:
    markers = []
    for marker_id, css in (("a", "mk"), ("af", "mk-f"), ("aa", "mk-a"), ("ac", "mk-c")):
        markers.append(
            f'<marker id="{marker_id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path class="{css}" d="M0,0 L10,5 L0,10 z"/></marker>'
        )
    return "<defs>" + "".join(markers) + "</defs>"


def _identity(diagram: Diagram, height: int, sf_y: int) -> str:
    users, adfs, ciam = diagram.users, diagram.adfs, diagram.ciam
    labels = diagram.auth_labels
    bottom = 30 + height
    mid = 30 + height // 2
    chunks = [
        *_card(20, 30, 180, height, "ext", users.title, users.lines, "tt"),
        _linked(adfs.href, _card(240, 30, 450, height, "zone-id", adfs.title, adfs.lines, "th c-ad"), 240 + 450 - 16, 50),
        _linked(ciam.href, _card(770, 30, 390, height, "zone-ciam", ciam.title, ciam.lines, "th c-ci"), 770 + 390 - 16, 50),
        f'<path class="w-auth" d="M200,{mid} L238,{mid}" marker-end="url(#aa)"/>',
        _text(206, mid - 7, labels["login"], "lbl"),
        f'<path class="w-auth" d="M420,{bottom + 2} L420,{sf_y - 2}" marker-start="url(#aa)" marker-end="url(#aa)"/>',
        _block(428, bottom + 18, _wrap(labels["sso"], 200, "lblb"), "lblb halo"),
    ]
    if labels.get("sso_sub"):
        chunks.append(_block(428, bottom + 34, _wrap(labels["sso_sub"], 200, "lbl"), "lbl halo"))
    join = bottom + min(40, max(24, (sf_y - bottom) // 2))
    chunks.extend(
        [
            f'<path class="w-authc" d="M640,{sf_y} L640,{join} L840,{join} L840,{bottom + 2}" marker-end="url(#ac)"/>',
            _text(660, join - 7, labels["ciam"], "lbl halo"),
            f'<path class="w-authc" d="M960,{sf_y} L960,{bottom + 2}" stroke-dasharray="3 3" marker-end="url(#ac)"/>',
            _block(968, join, _wrap(labels["validation"], 180, "lbl"), "lbl halo"),
        ]
    )
    return "\n".join(chunks)


def _identity_height(diagram: Diagram) -> int:
    return max(
        _card_height(diagram.users.title, diagram.users.lines, 180),
        _card_height(diagram.adfs.title, diagram.adfs.lines, 450),
        _card_height(diagram.ciam.title, diagram.ciam.lines, 390),
        90,
    )


def _module_block(module: FlowModule, row: _Row, top: int) -> str:
    css = "fw" if module.role == "socle" else "mod"
    title_css = "tt c-sf" if module.role == "socle" else "tt"
    chunks = [
        _linked(
            module.href,
            [
                _box(MOD_X, top, MOD_W, row.height, css, radius=6),
                _block(MOD_X + 12, top + 20, row.title, title_css),
                _block(MOD_X + 12, top + 20 + len(row.title) * LINE_H["tt"] + 1, row.subtitle, "ts"),
            ],
            MOD_X + MOD_W - 10,
            top + 17,
        )
    ]
    if module.target:
        chunks.append(
            _linked(
                module.target.href,
                [
                    _box(TGT_X, top, TGT_W, row.height, "ext", radius=6),
                    _block(TGT_X + 14, top + 20, row.target_title, "tt"),
                    _block(TGT_X + 14, top + 20 + len(row.target_title) * LINE_H["tt"] + 1, row.target_sub, "ts"),
                ],
                TGT_X + TGT_W - 10,
                top + 17,
            )
        )
    wires = set(module.wires)
    main_y = top + 16 if "redir" in wires and "future" in wires else top + row.height // 2
    if "inbound" in wires:
        chunks.append(_path("w", f"M{APIM_X},{main_y} L{SF_RIGHT},{main_y}", "#a"))
        if module.target:
            chunks.append(_path("w", f"M{TGT_X - 2},{main_y} L{APIM_RIGHT},{main_y}"))
    elif "outbound" in wires and module.target:
        chunks.append(_path("w", f"M{SF_RIGHT},{main_y} L{APIM_X},{main_y}"))
        chunks.append(_path("w", f"M{APIM_RIGHT},{main_y} L{TGT_X - 2},{main_y}", "#a"))
    elif "redir" in wires and module.target:
        chunks.append(_path("w-redir", f"M{SF_RIGHT},{main_y} L{TGT_X - 2},{main_y}", "#a"))
    if "future" in wires and module.target:
        future_y = top + row.height - 20 - max(0, len(row.future) - 1) * LINE_H["lbl"]
        chunks.append(_path("w-fut", f"M{SF_RIGHT},{future_y} L{TGT_X - 2},{future_y}"))
        if row.future:
            chunks.append(_block(SF_RIGHT + 8, future_y + 14, row.future, "lbl halo"))
    if module.role == "flow" and (row.chips or row.caption):
        chunks.append(_apim_row(row, top))
    return "\n".join(chunks)


def _apim_row(row: _Row, top: int) -> str:
    chunks: list[str] = []
    chip_y = top + 7
    for line in row.chips:
        x = APIM_X + 12
        for label, width in line:
            css = "c-adfs" if label == "ADFS" else "c-ciam" if label == "CIAM" else "c-oth"
            chunks.append(
                f'<g class="chip {css}"><rect x="{x}" y="{chip_y}" width="{width}" height="16" rx="8"/>'
                f'<text x="{x + 7}" y="{chip_y + 12}">{xml_escape(label)}</text></g>'
            )
            x += width + 4
        chip_y += 20
    if row.caption:
        caption_y = chip_y + 12 if row.chips else top + 28
        chunks.append(_block(APIM_X + 12, caption_y, row.caption, "ts"))
    return "\n".join(chunks)


def _url_panel(diagram: Diagram, sf_bottom: int) -> str:
    subtitle = _wrap(diagram.url_subtitle, 162, "ts")
    labels: list[str] = []
    for label in diagram.url_items:
        labels.extend(_wrap(label, 162, "t"))
    height = 58 + len(subtitle) * 14 + len(labels) * 16
    top = max(140, sf_bottom - height)
    start = top + 44 + len(subtitle) * 14 + 16
    return _linked(
        diagram.url_href,
        [
            _box(20, top, 190, height, "ext"),
            _text(34, top + 26, "Débranchements URL", "tt"),
            _block(34, top + 44, subtitle, "ts"),
            _block(34, start, labels, "t"),
        ],
        20 + 190 - 10,
        top + 22,
    )


def _uses_wire(diagram: Diagram, positions: dict[str, int], heights: dict[str, int], identity_h: int) -> str:
    module_key = "fasst-out" if "fasst-out" in positions else next(iter(positions), "")
    if not module_key:
        return ""
    cy = positions[module_key] + heights[module_key] // 2
    start = 30 + identity_h
    return "\n".join(
        [
            _path("w", f"M110,{start} L110,{cy} L238,{cy}", "#a"),
            _text(118, cy - 10, diagram.auth_labels["uses"], "lbl"),
        ]
    )


def _fasst_loop(positions: dict[str, int], heights: dict[str, int]) -> str:
    y_out = positions["fasst-out"] + heights["fasst-out"] // 2
    y_maj = positions["fasst-maj"] + heights["fasst-maj"] // 2
    x = TGT_RIGHT
    return _path("w", f"M{x},{y_out} L{x + 12},{y_out} L{x + 12},{y_maj} L{x + 2},{y_maj}", "#a")


def _etl(
    band: EtlBand,
    etl_y: int,
    sf_bottom: int,
    positions: dict[str, int],
    heights: dict[str, int],
    diagram: Diagram,
) -> list[str]:
    band_h = _etl_height(band)
    engine = (260, etl_y, 260, band_h)
    transport = (580, etl_y, 220, band_h)
    slots = [(880, 200), (1160, 240), (1420, 180)]
    placed = []
    for index, consumer in enumerate(band.consumers):
        x, width = slots[index] if index < len(slots) else (880 + index * 200, 180)
        placed.append((consumer, x, width))
    mid = etl_y + band_h // 2
    bulk = _wrap(band.bulk_label, 160, "lblb")
    chunks = [
        _linked(band.href, [_stack(*engine, band.title, band.lines)], engine[0] + engine[2] - 10, etl_y + 20),
        _stack(*transport, band.transport_title, band.transport_lines),
        _path("w-etl", f"M{engine[0] + engine[2] // 2},{sf_bottom + 2} L{engine[0] + engine[2] // 2},{etl_y - 4}", "#a"),
        _block(engine[0] + engine[2] // 2 + 10, sf_bottom + 28, bulk, "lblb halo"),
        _path("w-etl", f"M{engine[0] + engine[2]},{mid} L{transport[0] - 4},{mid}", "#a"),
    ]
    for consumer, x, width in placed:
        chunks.append(_linked(consumer.href, [_stack(x, etl_y, width, band_h, consumer.title, consumer.lines)], x + width - 10, etl_y + 20))
    if placed:
        first, fx, _fw = placed[0]
        chunks.append(_path("w-etl", f"M{transport[0] + transport[2]},{mid} L{fx - 4},{mid}", "#a"))
        if first.arrow_label:
            chunks.append(_block(transport[0] + transport[2] + 12, etl_y + 22, _wrap(first.arrow_label, 120, "lbl"), "lbl"))
    if len(placed) > 1:
        bus_y = etl_y + band_h + 28
        _, fx, fw = placed[1]
        center = fx + fw // 2
        transport_center = transport[0] + transport[2] // 2
        chunks.append(
            _path(
                "w-etl",
                f"M{transport_center},{etl_y + band_h} L{transport_center},{bus_y} L{center},{bus_y} L{center},{etl_y + band_h + 2}",
                "#a",
            )
        )
        if placed[1][0].arrow_label:
            chunks.append(
                _block((transport_center + center) // 2, bus_y - 8, _wrap(placed[1][0].arrow_label, 160, "lbl"), "lbl halo")
            )
    if diagram.get_hook and "owen-api" in positions:
        owen = next(((consumer, x, width) for consumer, x, width in placed if consumer.key == "etl-owen"), None)
        if owen:
            _, x, width = owen
            cx = x + width // 2
            module_y = positions["owen-api"] + heights["owen-api"] // 2
            up = etl_y - 30
            chunks.append(_path("w", f"M{cx},{etl_y - 2} L{cx},{up} L{APIM_RIGHT + 30},{up} L{APIM_RIGHT + 30},{module_y} L{APIM_RIGHT + 2},{module_y}", "#a"))
            label_y = int((module_y + up) / 2)
            for offset, line in enumerate(diagram.get_hook_lines):
                css = "lblb halo" if offset == 0 else "lbl halo"
                chunks.append(_block(APIM_RIGHT + 38, label_y + offset * 14, _wrap(line, 180, "lblb" if offset == 0 else "lbl"), css))
    return chunks


def _etl_height(band: EtlBand) -> int:
    heights = [
        _card_height(band.title, band.lines, 260),
        _card_height(band.transport_title, band.transport_lines, 220),
    ]
    slots = (200, 240, 180)
    for index, consumer in enumerate(band.consumers):
        width = slots[index] if index < len(slots) else 180
        heights.append(_card_height(consumer.title, consumer.lines, width))
    return max([70, *heights])


def _stack(x: int, y: int, width: int, height: int, title: str, lines: list[str]) -> str:
    return "\n".join(_card(x, y, width, height, "ext", title, lines[:2], "tt"))


def _linked(href: str, inner: list[str], arrow_x: int, arrow_y: int) -> str:
    """Rend un bloc cliquable ; sans adresse, le bloc est dessiné tel quel."""

    body = "\n".join(inner)
    if not href:
        return body
    return (
        f'<a class="lk" href="{xml_escape(href)}" target="_blank" rel="noopener">\n{body}\n'
        f'<text x="{arrow_x}" y="{arrow_y}" class="go" text-anchor="end">doc ↗</text>\n</a>'
    )


def _zone(x: int, y: int, width: int, height: int, css: str) -> str:
    return _box(x, y, width, height, css, radius=10)


def _box(x: int, y: int, width: int, height: int, css: str, radius: int = 8) -> str:
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" class="{css}"/>'


def _text(x: int, y: int, value: str, css: str, size: float | None = None) -> str:
    size_attr = f' font-size="{size}"' if size else ""
    return f'<text x="{x}" y="{y}" class="{css}"{size_attr}>{xml_escape(value)}</text>'


def _path(css: str, draw: str, marker: str = "") -> str:
    end = f' marker-end="url({marker})"' if marker else ""
    return f'<path class="{css}" d="{draw}"{end}/>'


def _row(module: FlowModule) -> _Row:
    title = _wrap(module.title, MOD_W - 24, "tt") or [module.title]
    subtitle = _wrap(module.subtitle, MOD_W - 24, "ts") if module.subtitle else []
    target_title: list[str] = []
    target_sub: list[str] = []
    if module.target:
        target_title = _wrap(module.target.title, TGT_W - 28, "tt") or [module.target.title]
        raw = module.target.lines[0] if module.target.lines else ""
        target_sub = _wrap(raw, TGT_W - 28, "ts") if raw else []
    chips = _pack_chips(module.chips, APIM_W - 24) if module.role == "flow" else []
    caption = _wrap(module.caption, APIM_W - 24, "ts") if module.role == "flow" and module.caption else []
    future = _wrap(module.future_note, TGT_X - SF_RIGHT - 24, "lbl") if "future" in module.wires and module.future_note else []
    left = 16 + len(title) * LINE_H["tt"] + (6 + len(subtitle) * LINE_H["ts"] if subtitle else 12)
    right = 16 + len(target_title) * LINE_H["tt"] + (6 + len(target_sub) * LINE_H["ts"] if target_sub else 12) if module.target else 0
    apim = 24 + len(chips) * 20 + len(caption) * LINE_H["ts"]
    future_h = 28 + len(future) * LINE_H["lbl"] if future else 0
    return _Row(
        height=max(MOD_H, left, right, apim, future_h),
        title=title,
        subtitle=subtitle,
        target_title=target_title,
        target_sub=target_sub,
        chips=chips,
        caption=caption,
        future=future,
    )


def _pack_chips(labels: list[str], width: int) -> list[list[tuple[str, int]]]:
    rows: list[list[tuple[str, int]]] = []
    current: list[tuple[str, int]] = []
    used = 0
    for label in labels:
        chip = CHIP_WIDTH.get(label, 16 + int(len(label) * 6.6))
        if current and used + chip > width:
            rows.append(current)
            current = []
            used = 0
        current.append((label, chip))
        used += chip + 4
    if current:
        rows.append(current)
    return rows


def _card(x: int, y: int, width: int, height: int, css: str, title: str, lines: list[str], title_css: str) -> list[str]:
    title_lines = _wrap(title, width - 28, "tt" if title_css.startswith("tt") or title_css.startswith("th") else "tt")
    if title_css.startswith("th"):
        title_lines = _wrap(title, width - 28, "th")
    body: list[str] = []
    for line in lines:
        body.extend(_wrap(line, width - 28, "ts"))
    title_step = LINE_H["th"] if title_css.startswith("th") else LINE_H["tt"]
    chunks = [_box(x, y, width, height, css), _block(x + 16, y + 26, title_lines, title_css)]
    chunks.append(_block(x + 16, y + 26 + len(title_lines) * title_step + 4, body, "ts"))
    return chunks


def _card_height(title: str, lines: list[str], width: int) -> int:
    title_n = max(1, len(_wrap(title, width - 28, "tt")))
    line_n = sum(len(_wrap(line, width - 28, "ts")) or 1 for line in lines)
    return 24 + title_n * LINE_H["tt"] + 4 + line_n * LINE_H["ts"] + 12


def _head_span(title: str, subtitle: str, width: int) -> int:
    return _line_span(title, width, "th") + 4 + _line_span(subtitle, width, "ts")


def _line_span(value: str, width: int, css: str) -> int:
    count = max(1, len(_wrap(value, width, css)))
    return count * LINE_H[css]


def _wrap(value: str, width: float, css: str) -> list[str]:
    text = " ".join(value.split())
    if not text:
        return []
    limit = max(6, int(width / CHAR_W.get(css, 7)))
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        pieces = [word[index : index + limit] for index in range(0, len(word), limit)]
        for piece in pieces:
            trial = piece if not current else f"{current} {piece}"
            if len(trial) <= limit:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return lines


def _block(x: int, y: int, lines: list[str], css: str, size: float | None = None) -> str:
    step = LINE_H.get(css.split()[0], 14)
    return "\n".join(_text(x, y + index * step, line, css, size) for index, line in enumerate(lines) if line)
