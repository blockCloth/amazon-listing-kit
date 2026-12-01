"""Programmatic infographic, dimension, in-box and comparison layouts.

Source: commerce-backup/backend/app/listing/render/graphic.py
All type is set by the program; the product pixels come from the cutout.
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from amazon_listing_kit.studio.layout import ComparisonLayout, DimensionLayout, InBoxLayout, InfographicLayout
from amazon_listing_kit.studio.render_base import (
    WHITE,
    RenderContext,
    RenderError,
    Rendered,
    SourceImage,
    compose_on,
    hex_rgb,
    mix,
    product_layer,
    trimmed_alpha_box,
)
from amazon_listing_kit.studio.typography import draw_lines, fit, font, icon_char, icon_font, line_height

CM_PER_INCH = 2.54
LB_PER_KG = 2.20462
OZ_PER_LB = 16


def _palette(ctx: RenderContext) -> dict[str, tuple[int, int, int]]:
    accent = hex_rgb(ctx.style.accent)
    return {
        "accent": accent,
        "accent_soft": mix(accent, WHITE, 0.88),
        "tint": mix(accent, WHITE, 0.94),
        "ink": hex_rgb(ctx.style.ink),
        "muted": hex_rgb(ctx.style.muted),
        "line": mix(hex_rgb(ctx.style.muted), WHITE, 0.75),
    }


def _place(
    canvas: Image.Image,
    source: SourceImage,
    box: tuple[float, float, float, float],
    *,
    shadow: bool = True,
    align: str = "center",
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    left, top, width, height = box
    layer = product_layer(source, width, height)
    inner = trimmed_alpha_box(layer)
    pw, ph = inner[2] - inner[0], inner[3] - inner[1]
    x = left + (width - pw) / 2 if align == "center" else left
    y = top + (height - ph) / 2
    return compose_on(canvas, layer, (round(x - inner[0]), round(y - inner[1])), shadow=shadow)


def _headline(
    draw: ImageDraw.ImageDraw,
    text: str,
    ctx: RenderContext,
    colors: dict,
    *,
    top: float,
    align: str = "left",
    margin: float = 0.07,
    max_lines: int = 2,
    size_max: float = 0.058,
    size_min: float = 0.036,
) -> float:
    width, unit = ctx.width, ctx.unit
    text_width = width * (1 - 2 * margin)
    face, lines = fit(
        text,
        "ExtraBold",
        max_width=text_width,
        max_lines=max_lines,
        start=round(unit * size_max),
        minimum=round(unit * size_min),
    )
    return draw_lines(draw, lines, face, (width * margin, top), colors["ink"], ratio=1.1, align=align, width=text_width)


def _icon_badge(
    draw: ImageDraw.ImageDraw,
    center: tuple[float, float],
    radius: float,
    icon: str | None,
    colors: dict,
    *,
    style: str = "LINE",
) -> None:
    cx, cy = center
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=colors["accent"])
    face = icon_font(round(radius * 1.05))
    glyph = icon_char(icon)
    left, top, right, bottom = draw.textbbox((0, 0), glyph, font=face)
    draw.text(
        (cx - (left + right) / 2, cy - (top + bottom) / 2),
        glyph,
        font=face,
        fill=WHITE,
        stroke_width=max(1, round(radius * 0.05)) if style == "FILLED" else 0,
        stroke_fill=WHITE,
    )


def _points(ctx: RenderContext, config: dict, limit: int) -> list[dict]:
    points = config.get("points") or ctx.facts.get("sellingPoints") or []
    cleaned = [
        {
            "title": str(item.get("title") or "").strip(),
            "detail": str(item.get("detail") or "").strip(),
            "icon": item.get("icon"),
        }
        for item in points
        if isinstance(item, dict) and str(item.get("title") or "").strip()
    ]
    if len(cleaned) < 2:
        raise RenderError("MISSING_SELLING_POINTS", "An infographic needs at least 2 selling points.")
    return cleaned[:limit]


def render_infographic(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(InfographicLayout)
    width, height, unit = ctx.width, ctx.height, ctx.unit
    colors = _palette(ctx)
    points = _points(ctx, config, layout.max_points)
    headline = (config.get("headline") or ctx.facts.get("headline") or ctx.facts.get("title") or "").strip()
    source = ctx.source(config.get("sourceId"))
    canvas = Image.new(
        "RGB",
        (width, height),
        hex_rgb(ctx.background_color or ctx.style.background)
        if ctx.style.configured or ctx.background_color
        else colors["tint"],
    )
    draw = ImageDraw.Draw(canvas)
    body_top = height * 0.08
    if headline:
        body_top = (
            _headline(
                draw,
                headline,
                ctx,
                colors,
                top=height * 0.07,
                margin=layout.margin,
                max_lines=layout.headline_max_lines,
                size_max=layout.headline_size_max,
                size_min=layout.headline_size_min,
            )
            + unit * 0.03
        )
    _, _, w, h = source.bbox
    if layout.variant == "AUTO":
        wide = w / max(h, 1) > layout.wide_ratio or height > width * 1.15
    else:
        wide = layout.variant == "TOP"
    margin = width * layout.margin
    bottom_margin = height * layout.margin
    if wide:
        product_box = (margin, body_top, width - 2 * margin, (height - body_top) * 0.42)
        canvas, _ = _place(canvas, source, product_box)
        draw = ImageDraw.Draw(canvas)
        grid_top = body_top + product_box[3] + unit * 0.04
        columns = min(len(points), 2)
        rows = math.ceil(len(points) / columns)
        cell_w = (width - 2 * margin) / columns
        cell_h = (height - grid_top - bottom_margin) / rows
        for index, point in enumerate(points):
            col, row = index % columns, index // columns
            _point_block(
                draw,
                point,
                (margin + col * cell_w, grid_top + row * cell_h, cell_w - unit * 0.03, cell_h),
                ctx,
                colors,
                icons=layout.show_icons,
            )
    else:
        split = width * 0.5
        product_box = (margin, body_top, split - margin * 1.2, height - body_top - bottom_margin)
        canvas, _ = _place(canvas, source, product_box)
        draw = ImageDraw.Draw(canvas)
        list_left = split
        cell_h = (height - body_top - bottom_margin) / len(points)
        for index, point in enumerate(points):
            _point_block(
                draw,
                point,
                (list_left, body_top + index * cell_h, width - list_left - margin, cell_h),
                ctx,
                colors,
                icons=layout.show_icons,
            )
    return Rendered(image=canvas, qc={"points": len(points), "layout": "TOP" if wide else "SIDE"})


def _point_block(
    draw: ImageDraw.ImageDraw,
    point: dict,
    box: tuple[float, float, float, float],
    ctx: RenderContext,
    colors: dict,
    *,
    icons: bool = True,
) -> None:
    left, top, width, height = box
    unit = ctx.unit
    radius = unit * 0.036
    text_left = left + radius * 2 + unit * 0.025 if icons else left
    text_width = width - (text_left - left)
    title_face, title_lines = fit(
        point["title"], "Bold", max_width=text_width, max_lines=2, start=round(unit * 0.03), minimum=round(unit * 0.022)
    )
    detail_face, detail_lines = (None, [])
    if point["detail"]:
        detail_face, detail_lines = fit(
            point["detail"],
            "Regular",
            max_width=text_width,
            max_lines=3,
            start=round(unit * 0.022),
            minimum=round(unit * 0.017),
        )
    block_h = line_height(title_face, 1.12) * len(title_lines)
    if detail_face:
        block_h += unit * 0.008 + line_height(detail_face, 1.3) * len(detail_lines)
    y = top + max(0, (height - block_h) / 2)
    if icons:
        _icon_badge(
            draw,
            (left + radius, y + min(block_h, radius * 2) / 2),
            radius,
            point.get("icon"),
            colors,
            style=ctx.style.icon_style,
        )
    y = draw_lines(draw, title_lines, title_face, (text_left, y), colors["ink"], ratio=1.12)
    if detail_face:
        draw_lines(draw, detail_lines, detail_face, (text_left, y + unit * 0.008), colors["muted"], ratio=1.3)


def _length_label(value: float, unit: str) -> str:
    if unit == "cm":
        return f"{value:g} cm ({value / CM_PER_INCH:.1f} in)"
    return f"{value:g} in ({value * CM_PER_INCH:.1f} cm)"


def _weight_label(value: float, unit: str) -> str:
    if unit == "kg":
        return f"{value:g} kg ({value * LB_PER_KG:.2f} lb)"
    if unit == "g":
        return f"{value:g} g ({value / 1000 * LB_PER_KG * OZ_PER_LB:.1f} oz)"
    if unit == "oz":
        return f"{value:g} oz ({value / OZ_PER_LB / LB_PER_KG * 1000:.0f} g)"
    return f"{value:g} lb ({value / LB_PER_KG:.2f} kg)"


def _measure(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    color: tuple[int, int, int],
    width: int,
) -> None:
    draw.line((start, end), fill=color, width=width)
    tick = width * 5
    if start[1] == end[1]:
        for x in (start[0], end[0]):
            draw.line(((x, start[1] - tick), (x, start[1] + tick)), fill=color, width=width)
    else:
        for y in (start[1], end[1]):
            draw.line(((start[0] - tick, y), (start[0] + tick, y)), fill=color, width=width)


def render_dimension(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(DimensionLayout)
    dims = {**(ctx.facts.get("dimensions") or {}), **(config.get("dimensions") or {})}
    unit_name = dims.get("unit") if dims.get("unit") in {"in", "cm"} else layout.default_unit
    width_value = _number(dims.get("width"))
    height_value = _number(dims.get("height"))
    if not width_value or not height_value:
        raise RenderError("MISSING_DIMENSIONS", "A dimension image needs the product width and height.")
    depth_value = _number(dims.get("length"))
    weight_value = _number(dims.get("weight"))
    width, height, unit = ctx.width, ctx.height, ctx.unit
    colors = _palette(ctx)
    canvas = Image.new(
        "RGB",
        (width, height),
        hex_rgb(ctx.background_color or ctx.style.background)
        if ctx.style.configured or ctx.background_color
        else WHITE,
    )
    draw = ImageDraw.Draw(canvas)
    title = (config.get("headline") or ctx.labels.dimension_title).strip()
    title_bottom = _headline(draw, title, ctx, colors, top=height * 0.07)
    specs = []
    if layout.show_specs and depth_value:
        specs.append((ctx.labels.depth, _length_label(depth_value, unit_name)))
    if layout.show_specs and weight_value:
        specs.append(
            (
                ctx.labels.weight,
                _weight_label(weight_value, dims.get("weightUnit") or layout.default_weight_unit),
            )
        )
    spec_h = unit * 0.11 if specs else 0
    label_face = font("Bold", round(unit * 0.03))
    area_top = title_bottom + unit * 0.05
    area_bottom = height - height * 0.07 - spec_h - unit * 0.12
    area_left = width * 0.12
    area_right = width - width * 0.24
    source = ctx.source(config.get("sourceId"))
    canvas, box = _place(
        canvas, source, (area_left, area_top, area_right - area_left, area_bottom - area_top), shadow=False
    )
    draw = ImageDraw.Draw(canvas)
    stroke = max(3, unit // 400)
    left, top, right, bottom = box
    y = bottom + unit * 0.045
    _measure(draw, (left, y), (right, y), colors["accent"], stroke)
    label = _length_label(width_value, unit_name)
    draw.text(
        ((left + right) / 2 - label_face.getlength(label) / 2, y + unit * 0.02),
        label,
        font=label_face,
        fill=colors["ink"],
    )
    x = right + unit * 0.045
    _measure(draw, (x, top), (x, bottom), colors["accent"], stroke)
    vertical = _length_label(height_value, unit_name)
    text_img = Image.new("RGBA", (round(label_face.getlength(vertical)) + 8, line_height(label_face)), (0, 0, 0, 0))
    ImageDraw.Draw(text_img).text((4, 0), vertical, font=label_face, fill=colors["ink"])
    rotated = text_img.rotate(90, expand=True)
    canvas.paste(rotated, (round(x + unit * 0.02), round((top + bottom) / 2 - rotated.height / 2)), rotated)
    if specs:
        draw = ImageDraw.Draw(canvas)
        bar_top = height - height * 0.07 - spec_h
        draw.rounded_rectangle(
            (width * 0.07, bar_top, width * 0.93, bar_top + spec_h), radius=unit * 0.02, fill=colors["tint"]
        )
        cell = (width * 0.86) / len(specs)
        name_face = font("Medium", round(unit * 0.02), "".join(name for name, _ in specs))
        value_face = font("Bold", round(unit * 0.028))
        for index, (name, value) in enumerate(specs):
            cx = width * 0.07 + cell * index + cell / 2
            draw.text(
                (cx - name_face.getlength(name) / 2, bar_top + spec_h * 0.18),
                name,
                font=name_face,
                fill=colors["muted"],
            )
            draw.text(
                (cx - value_face.getlength(value) / 2, bar_top + spec_h * 0.48),
                value,
                font=value_face,
                fill=colors["ink"],
            )
    return Rendered(image=canvas, qc={"unit": unit_name})


def _number(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def render_in_box(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(InBoxLayout)
    entries = config.get("items") or ctx.facts.get("inBox") or []
    items: list[tuple[SourceImage, str, int]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        source = ctx.sources.get(str(entry.get("sourceId") or "")) or ctx.source(None)
        label = str(entry.get("label") or "").strip()
        if not label:
            continue
        items.append((source, label, max(1, int(entry.get("quantity") or 1))))
    if not items:
        items = [
            (source, source.label, source.quantity)
            for source in ctx.sources.values()
            if source.role in {"FRONT", "ACCESSORY", "PACKAGE"} and source.label
        ]
    if len(items) < 2:
        raise RenderError("MISSING_IN_BOX", "What" + "'" + "s-in-the-box needs at least 2 labelled items.")
    items = items[: layout.max_items]
    width, height, unit = ctx.width, ctx.height, ctx.unit
    colors = _palette(ctx)
    canvas = Image.new(
        "RGB",
        (width, height),
        hex_rgb(ctx.background_color or ctx.style.background)
        if ctx.style.configured or ctx.background_color
        else WHITE,
    )
    draw = ImageDraw.Draw(canvas)
    title_bottom = _headline(
        draw,
        (config.get("headline") or ctx.labels.in_box_title).strip(),
        ctx,
        colors,
        top=height * 0.07,
        margin=layout.margin,
    )
    layout_rows = {2: [2], 3: [1, 2], 4: [2, 2], 5: [2, 3], 6: [3, 3], 7: [3, 4], 8: [4, 4]}[len(items)]
    if height > width * 1.15:
        layout_rows = {2: [1, 1], 3: [1, 2], 4: [2, 2], 5: [1, 2, 2], 6: [2, 2, 2], 7: [1, 3, 3], 8: [2, 3, 3]}[
            len(items)
        ]
    margin = width * layout.margin
    top = title_bottom + unit * 0.04
    row_h = (height - top - height * layout.margin) / len(layout_rows)
    label_face = font("SemiBold", round(unit * 0.026))
    pad = unit * 0.01
    index = 0
    for row, columns in enumerate(layout_rows):
        cell_w = (width - 2 * margin) / columns
        for col in range(columns):
            source, label, quantity = items[index]
            index += 1
            x0 = margin + col * cell_w
            y0 = top + row * row_h
            ImageDraw.Draw(canvas).rounded_rectangle(
                (x0 + pad, y0 + pad, x0 + cell_w - pad, y0 + row_h - pad), radius=unit * 0.02, fill=colors["tint"]
            )
            caption = f"{quantity} × {label}" if quantity > 1 else label
            inner_w = cell_w - pad * 5
            caption_face, caption_lines = fit(
                caption, "SemiBold", max_width=inner_w, max_lines=2, start=label_face.size, minimum=round(unit * 0.018)
            )
            text_h = line_height(caption_face) * len(caption_lines)
            image_h = row_h - pad * 6 - text_h - unit * 0.02
            canvas, product_box = _place(canvas, source, (x0 + pad * 2.5, y0 + pad * 3, inner_w, image_h), shadow=False)
            draw = ImageDraw.Draw(canvas)
            draw_lines(
                draw,
                caption_lines,
                caption_face,
                (x0 + pad * 2.5, product_box[3] + unit * 0.02),
                colors["ink"],
                align="center",
                width=inner_w,
            )
    return Rendered(image=canvas, qc={"items": len(items)})


def render_comparison(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(ComparisonLayout)
    comparison = {**(ctx.facts.get("comparison") or {}), **(config.get("comparison") or {})}
    rows = [
        row for row in comparison.get("rows") or [] if isinstance(row, dict) and str(row.get("feature") or "").strip()
    ][: layout.max_rows]
    if len(rows) < 2:
        raise RenderError("MISSING_COMPARISON", "A comparison image needs at least 2 feature rows.")
    width, height, unit = ctx.width, ctx.height, ctx.unit
    colors = _palette(ctx)
    canvas = Image.new(
        "RGB",
        (width, height),
        hex_rgb(ctx.background_color or ctx.style.background)
        if ctx.style.configured or ctx.background_color
        else WHITE,
    )
    draw = ImageDraw.Draw(canvas)
    title_bottom = _headline(
        draw,
        (config.get("headline") or comparison.get("headline") or ctx.labels.comparison_title).strip(),
        ctx,
        colors,
        top=height * 0.07,
        margin=layout.margin,
    )
    margin = width * layout.margin
    feature_w = width * layout.feature_width
    col_w = (width - 2 * margin - feature_w) / 2
    ours_left = margin + feature_w
    others_left = ours_left + col_w
    header_top = title_bottom + unit * 0.03
    header_h = unit * 0.26
    table_bottom = height - height * layout.margin
    row_h = (table_bottom - header_top - header_h) / len(rows)
    draw.rounded_rectangle(
        (ours_left, header_top, ours_left + col_w, table_bottom), radius=unit * 0.025, fill=colors["accent_soft"]
    )
    source = ctx.source(config.get("sourceId"))
    canvas, _ = _place(
        canvas,
        source,
        (ours_left + unit * 0.03, header_top + unit * 0.02, col_w - unit * 0.06, header_h - unit * 0.09),
        shadow=False,
    )
    draw = ImageDraw.Draw(canvas)
    ours_label = (comparison.get("oursLabel") or ctx.labels.ours).strip()[:24]
    others_label = (comparison.get("othersLabel") or ctx.labels.others).strip()[:24]
    head_face = font("Bold", round(unit * 0.026), ours_label + others_label)
    draw.text(
        (ours_left + col_w / 2 - head_face.getlength(ours_label) / 2, header_top + header_h - unit * 0.06),
        ours_label,
        font=head_face,
        fill=colors["accent"],
    )
    draw.text(
        (others_left + col_w / 2 - head_face.getlength(others_label) / 2, header_top + header_h - unit * 0.06),
        others_label,
        font=head_face,
        fill=colors["muted"],
    )
    icon_face = icon_font(round(unit * 0.056))
    values_text = "".join(
        str(row.get(key)) for row in rows for key in ("ours", "others") if not isinstance(row.get(key), bool)
    )
    value_face = font("SemiBold", round(unit * 0.022), values_text)
    for index, row in enumerate(rows):
        y0 = header_top + header_h + index * row_h
        if index:
            draw.line(((margin, y0), (width - margin, y0)), fill=colors["line"], width=max(2, unit // 1000))
        feature_face, feature_lines = fit(
            str(row["feature"]).strip(),
            "SemiBold",
            max_width=feature_w - unit * 0.03,
            max_lines=2,
            start=round(unit * 0.026),
            minimum=round(unit * 0.019),
        )
        block = line_height(feature_face, 1.15) * len(feature_lines)
        draw_lines(draw, feature_lines, feature_face, (margin, y0 + (row_h - block) / 2), colors["ink"], ratio=1.15)
        for left, value, positive_color in (
            (ours_left, row.get("ours", True), colors["accent"]),
            (others_left, row.get("others", False), colors["muted"]),
        ):
            cx, cy = left + col_w / 2, y0 + row_h / 2
            if isinstance(value, bool):
                glyph = icon_char("circle-check" if value else "circle-x")
                color = positive_color if value else mix(colors["muted"], WHITE, 0.35)
                box = draw.textbbox((0, 0), glyph, font=icon_face)
                draw.text((cx - (box[0] + box[2]) / 2, cy - (box[1] + box[3]) / 2), glyph, font=icon_face, fill=color)
            else:
                text = str(value).strip()[:28]
                draw.text(
                    (cx - value_face.getlength(text) / 2, cy - line_height(value_face) / 2),
                    text,
                    font=value_face,
                    fill=positive_color,
                )
    return Rendered(image=canvas, qc={"rows": len(rows)})
