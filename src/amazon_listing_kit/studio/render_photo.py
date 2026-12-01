"""Photo-only composites: main (with A/B candidates), other angles, and detail crops.

Source: commerce-backup/backend/app/listing/render/photo.py
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageOps

from amazon_listing_kit.deps import require_numpy
from amazon_listing_kit.studio.layout import AngleLayout, DetailLayout, MainLayout
from amazon_listing_kit.studio.render_base import (
    WHITE,
    RenderContext,
    RenderError,
    Rendered,
    SourceImage,
    hex_rgb,
    white_composite,
)
from amazon_listing_kit.studio.typography import draw_lines, fit, line_height


def render_main(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(MainLayout)
    source = ctx.source(config.get("sourceId"))
    fill = float(config.get("fill") or layout.fill)
    shadow = bool(config.get("shadow", layout.shadow))

    def compose(
        item: SourceImage, item_fill: float, *, item_shadow: bool
    ) -> tuple[Image.Image, tuple[int, int, int, int]]:
        return white_composite(
            item,
            ctx.width,
            ctx.height,
            fill=item_fill,
            shadow=item_shadow,
            shadow_strength=layout.shadow_strength,
            background_color=hex_rgb(ctx.background_color) if ctx.background_color else WHITE,
        )

    image, box = compose(source, fill, item_shadow=shadow)
    candidates: list[tuple[str, Image.Image]] = []
    if abs(fill - layout.tight_fill) > 0.01:
        candidates.append(("TIGHT", compose(source, layout.tight_fill, item_shadow=shadow)[0]))
    angle = next((item for item in ctx.sources.values() if item.role == "ANGLE" and item.id != source.id), None)
    if angle is not None:
        candidates.append(("ANGLE", compose(angle, layout.fill, item_shadow=shadow)[0]))
    else:
        candidates.append(("NO_SHADOW", compose(source, fill, item_shadow=not shadow)[0]))
    return Rendered(image=image, candidates=candidates, qc={"productBox": list(box), "sourceId": source.id})


def render_angle(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(AngleLayout)
    source = ctx.source(config.get("sourceId"), roles=("ANGLE", "PACKAGE", "FRONT"))
    image, box = white_composite(
        source,
        ctx.width,
        ctx.height,
        fill=float(config.get("fill") or layout.fill),
        background_color=hex_rgb(ctx.background_color) if ctx.background_color else WHITE,
    )
    return Rendered(image=image, qc={"productBox": list(box), "sourceId": source.id})


def _fit_aspect(cw: float, ch: float, max_w: int, max_h: int) -> tuple[int, int]:
    ratio = min(1.0, max_w / cw, max_h / ch)
    return max(1, round(cw * ratio)), max(1, round(ch * ratio))


def auto_detail_crop(source: SourceImage, aspect: float = 1.0) -> tuple[int, int, int, int]:
    np = require_numpy()
    x, y, w, h = source.bbox
    image_w, image_h = source.image.size
    side = min(max(min(w, h) * 0.45, 1000), image_w, image_h)
    crop_w, crop_h = _fit_aspect(side * max(aspect, 1.0), side / min(aspect, 1.0), image_w, image_h)
    scale = min(1.0, 600 / max(source.image.size))
    gray = np.asarray(
        source.image.convert("L").resize(
            (
                max(1, round(source.image.width * scale)),
                max(1, round(source.image.height * scale)),
            )
        ),
        dtype=np.float32,
    )
    mask = np.asarray(source.mask.resize((gray.shape[1], gray.shape[0])), dtype=np.float32) / 255.0
    energy = np.abs(np.diff(gray, axis=0, append=gray[-1:])) + np.abs(np.diff(gray, axis=1, append=gray[:, -1:]))
    energy *= mask >= 0.9
    integral = np.pad(energy, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    sw = min(gray.shape[1], max(1, round(crop_w * scale)))
    sh = min(gray.shape[0], max(1, round(crop_h * scale)))
    gx0 = max(0, round((x + w / 2) * scale - max(w * scale, sw) / 2))
    gy0 = max(0, round((y + h / 2) * scale - max(h * scale, sh) / 2))
    bx0, by0 = min(gx0, gray.shape[1] - sw), min(gy0, gray.shape[0] - sh)
    bx1 = max(bx0, min(round((x + w) * scale), gray.shape[1]) - sw)
    by1 = max(by0, min(round((y + h) * scale), gray.shape[0]) - sh)
    bx0, by0 = max(0, bx0), max(0, by0)
    best, best_xy = -1.0, (bx0, by0)
    for cy in range(by0, by1 + 1, 4):
        for cx in range(bx0, bx1 + 1, 4):
            total = integral[cy + sh, cx + sw] - integral[cy, cx + sw] - integral[cy + sh, cx] + integral[cy, cx]
            if total > best:
                best, best_xy = total, (cx, cy)
    left = min(max(0, round(best_xy[0] / scale)), source.image.width - crop_w)
    top = min(max(0, round(best_xy[1] / scale)), source.image.height - crop_h)
    return left, top, crop_w, crop_h


def render_detail(ctx: RenderContext, config: dict) -> Rendered:
    layout = ctx.layout_as(DetailLayout)
    width, height, unit = ctx.width, ctx.height, ctx.unit
    aspect = width / height
    detail_source = next((item for item in ctx.sources.values() if item.role == "DETAIL"), None)
    source = ctx.source(config.get("sourceId")) if config.get("sourceId") else (detail_source or ctx.source(None))
    image_w, image_h = source.image.size
    crop = config.get("crop")
    if crop:
        left = round(float(crop[0]) * image_w)
        top = round(float(crop[1]) * image_h)
        side = max(float(crop[2]) * image_w, float(crop[3]) * image_h)
        crop_w, crop_h = (side, side) if aspect == 1 else (max(side, side * aspect), max(side, side / aspect))
        crop_w, crop_h = round(crop_w), round(crop_h)
    elif source.role == "DETAIL":
        crop_w, crop_h = _fit_aspect(
            min(image_w, image_h) * max(aspect, 1.0), min(image_w, image_h) / min(aspect, 1.0), image_w, image_h
        )
        left, top = (image_w - crop_w) // 2, (image_h - crop_h) // 2
    else:
        left, top, crop_w, crop_h = auto_detail_crop(source, aspect)
    crop_w, crop_h = _fit_aspect(crop_w, crop_h, image_w - left, image_h - top)
    if crop_w * layout.max_upscale < width * 0.7:
        raise RenderError(
            "DETAIL_TOO_SMALL",
            "The detail region is too small and would look soft when enlarged. Upload a sharper close-up.",
        )
    cropped = source.image.crop((left, top, left + crop_w, top + crop_h))
    zoom = min(width / crop_w, height / crop_h, layout.max_upscale)
    target_w, target_h = round(crop_w * zoom), round(crop_h * zoom)
    tile = cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, height), WHITE)
    canvas.paste(tile, ((width - target_w) // 2, (height - target_h) // 2))
    draw = ImageDraw.Draw(canvas)
    accent = hex_rgb(ctx.style.accent)

    caption = (config.get("caption") or "").strip()
    if caption:
        face, lines = fit(
            caption,
            "SemiBold",
            max_width=width * 0.84,
            max_lines=2,
            start=round(unit * 0.045),
            minimum=round(unit * 0.028),
        )
        bar_h = line_height(face) * len(lines) + round(unit * 0.05)
        bar = Image.new("RGBA", (width, bar_h), (*hex_rgb(ctx.style.ink), 205))
        canvas.paste(bar, (0, height - bar_h), bar)
        draw_lines(
            draw,
            lines,
            face,
            (width * 0.08, height - bar_h + unit * 0.025),
            WHITE,
            align="center",
            width=width * 0.84,
        )

    if source.role != "DETAIL" and config.get("inset", layout.inset):
        inset_size = round(unit * 0.24)
        margin = round(unit * 0.035)
        thumb = Image.new("RGB", (inset_size, inset_size), WHITE)
        product = source.image.copy()
        product.thumbnail((inset_size - 24, inset_size - 24), Image.Resampling.LANCZOS)
        ratio = product.width / image_w
        offset = ((inset_size - product.width) // 2, (inset_size - product.height) // 2)
        thumb.paste(product, offset)
        marker = ImageDraw.Draw(thumb)
        marker.rectangle(
            (
                offset[0] + left * ratio,
                offset[1] + top * ratio,
                offset[0] + (left + crop_w) * ratio,
                offset[1] + (top + crop_h) * ratio,
            ),
            outline=accent,
            width=max(3, inset_size // 60),
        )
        bordered = ImageOps.expand(thumb, border=max(2, inset_size // 90), fill=hex_rgb(ctx.style.background))
        canvas.paste(bordered, (width - bordered.width - margin, margin))
    return Rendered(
        image=canvas,
        qc={"crop": [left, top, crop_w, crop_h], "upscale": round(target_w / crop_w, 2), "sourceId": source.id},
    )
