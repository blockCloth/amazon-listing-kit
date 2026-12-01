"""High-level studio tools: inspect+cutout and programmatic listing-set rendering."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

from amazon_listing_kit.deps import require_numpy
from amazon_listing_kit.studio.enums import DEFAULT_SLOT_PLAN, COMPOSITE_KINDS, SlotKind
from amazon_listing_kit.studio.inspect import inspect_source
from amazon_listing_kit.studio.layout import resolve_labels, resolve_layout
from amazon_listing_kit.studio.platforms import platform_spec
from amazon_listing_kit.studio.render_base import (
    RenderContext,
    RenderError,
    SourceImage,
    Style,
    encode_output,
    main_compliance,
)
from amazon_listing_kit.studio.render_graphic import (
    render_comparison,
    render_dimension,
    render_in_box,
    render_infographic,
)
from amazon_listing_kit.studio.render_photo import render_angle, render_detail, render_main
from amazon_listing_kit.studio.rules import slot_missing
from amazon_listing_kit.studio.typography import text_language

_RENDERERS = {
    SlotKind.MAIN_WHITE: render_main,
    SlotKind.ANGLE: render_angle,
    SlotKind.DETAIL: render_detail,
    SlotKind.INFOGRAPHIC: render_infographic,
    SlotKind.DIMENSION: render_dimension,
    SlotKind.IN_BOX: render_in_box,
    SlotKind.COMPARISON: render_comparison,
}

_ENGINE = {"isnet": "ISNET", "birefnet": "BIREFNET", "fused": "FUSED"}


def load_source(path: str | Path, *, source_id: str = "product", role: str = "FRONT", label: str = "") -> SourceImage:
    """Load a cutout PNG (preferred) or a flat photo plus an inferred mask."""
    from amazon_listing_kit.fix import extract_product_rgba
    from amazon_listing_kit.studio.cutout import mask_bbox

    path = Path(path)
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened)
        image = image.copy()

    if "A" in image.getbands() and image.getchannel("A").getextrema()[0] < 255:
        rgba = image.convert("RGBA")
        mask = rgba.getchannel("A")
        rgb = Image.new("RGB", rgba.size, (255, 255, 255))
        rgb.paste(rgba, mask=mask)
        box = mask_bbox(mask)
    else:
        cut, box_lr = extract_product_rgba(image)
        mask = cut.getchannel("A")
        rgb = Image.new("RGB", cut.size, (255, 255, 255))
        rgb.paste(cut, mask=mask)
        left, top, right, bottom = box_lr
        box = (left, top, right - left, bottom - top)

    if box is None:
        raise ValueError(f"No product was found in {path}")
    return SourceImage(id=source_id, image=rgb, mask=mask, bbox=box, role=role, label=label or path.stem)


def inspect_and_cutout(
    image_path: str | Path,
    output_path: str | Path | None = None,
    model: str = "isnet",
) -> dict:
    """Inspect a source photo and write an RGBA cutout using a local ONNX model."""
    require_numpy()
    from amazon_listing_kit.studio.cutout import cutout_bytes, mask_bbox, open_rgb

    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    engine = _ENGINE.get((model or "isnet").lower())
    if engine is None:
        raise ValueError(f"Unknown cutout model {model!r}. Use isnet, birefnet, or fused.")
    content = path.read_bytes()
    rgb = open_rgb(content)
    result = cutout_bytes(content, engine=engine)
    inspection = inspect_source(rgb, result.mask, result.bbox, result.quality)

    dest = Path(output_path) if output_path else path.with_name(path.stem + "-cutout.png")
    dest.parent.mkdir(parents=True, exist_ok=True)
    rgba = rgb.convert("RGBA")
    rgba.putalpha(result.mask)
    # Tight crop with a small pad so the file is easy to reuse.
    box = result.bbox
    if box:
        x, y, w, h = box
        pad = max(4, round(max(w, h) * 0.04))
        crop = (
            max(0, x - pad),
            max(0, y - pad),
            min(rgba.width, x + w + pad),
            min(rgba.height, y + h + pad),
        )
        rgba.crop(crop).save(dest, format="PNG")
    else:
        rgba.save(dest, format="PNG")

    return {
        "output": str(dest.resolve()),
        "output_path": str(dest.resolve()),
        "engine": result.engine,
        "bbox": list(result.bbox) if result.bbox else None,
        "quality": result.quality,
        "inspection": inspection.as_dict(),
        "warnings": inspection.warnings,
    }


def render_listing_set(
    cutout_path: str | Path,
    output_dir: str | Path,
    product_name: str,
    prefix: str = "ASIN",
    slots: list[str] | None = None,
    facts: dict | None = None,
    platform: str = "amazon",
    size: int | None = None,
) -> dict:
    """Render a programmatic listing set (no generative model, no API key)."""
    require_numpy()
    facts = dict(facts or {})
    facts.setdefault("title", product_name)
    facts.setdefault("headline", product_name)
    spec = platform_spec(platform, size=size)
    source = load_source(cutout_path, source_id="product", role="FRONT", label=product_name)

    requested: list[tuple[str, SlotKind]]
    if slots:
        requested = []
        for raw in slots:
            token = raw.strip().upper()
            if token in SlotKind._value2member_map_:
                kind = SlotKind(token)
                code = "MAIN" if kind == SlotKind.MAIN_WHITE else token
                requested.append((code, kind))
            else:
                # Allow slot codes (MAIN, PT01, …) from the default Amazon plan.
                match = next((pair for pair in DEFAULT_SLOT_PLAN if pair[0].value == token), None)
                if match is None:
                    raise ValueError(f"Unknown slot or kind {raw!r}.")
                requested.append((match[0].value, match[1]))
    else:
        requested = [(code.value, kind) for code, kind in DEFAULT_SLOT_PLAN if kind in COMPOSITE_KINDS]

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sources = {"product": source}
    # Extra labelled copies so in-box layouts can show more than one item from a single cutout.
    for index, item in enumerate(facts.get("inBox") or [], start=1):
        if isinstance(item, dict) and item.get("label"):
            sid = str(item.get("sourceId") or f"item-{index}")
            sources[sid] = SourceImage(
                id=sid,
                image=source.image,
                mask=source.mask,
                bbox=source.bbox,
                role="ACCESSORY" if index > 1 else "FRONT",
                label=str(item["label"]),
                quantity=max(1, int(item.get("quantity") or 1)),
            )
            item.setdefault("sourceId", sid)

    ctx = RenderContext(
        width=spec.width,
        height=spec.height,
        max_bytes=spec.max_bytes,
        style=Style(),
        language=str(facts.get("language") or "en-US"),
        facts=facts,
        sources=sources,
        background_color=spec.background_color,
        platform=spec.name,
        labels=resolve_labels(facts.get("labels")),
    )

    files: dict[str, str] = {}
    skipped: list[dict] = []
    qc: dict[str, dict] = {}
    export_index = 0

    for code, kind in requested:
        if kind not in COMPOSITE_KINDS:
            skipped.append({"code": code, "kind": kind.value, "reason": "LIFESTYLE_REQUIRES_MODEL"})
            continue
        missing = slot_missing(kind.value, {}, facts, len(sources))
        if missing:
            skipped.append({"code": code, "kind": kind.value, "reason": missing[0]})
            continue
        ctx.layout = resolve_layout(kind.value, None)
        try:
            with text_language(ctx.language, title_font=ctx.style.title_font, body_font=ctx.style.body_font):
                rendered = _RENDERERS[kind](ctx, {})
        except RenderError as exc:
            skipped.append({"code": code, "kind": kind.value, "reason": exc.code, "message": exc.message})
            continue
        export_index += 1
        filename = spec.file_name_for(prefix, code, export_index)
        payload = encode_output(rendered.image, spec.max_bytes, "jpeg")
        dest = out_dir / filename
        dest.write_bytes(payload)
        files[code] = str(dest.resolve())
        slot_qc = dict(rendered.qc)
        if kind == SlotKind.MAIN_WHITE and slot_qc.get("productBox"):
            slot_qc["compliance"] = main_compliance(
                payload, tuple(slot_qc["productBox"]), min_fill=spec.min_fill, min_edge=min(1000, spec.width, spec.height)
            )
        qc[code] = slot_qc

    return {
        "platform": spec.code,
        "canvas": [spec.width, spec.height],
        "productName": product_name,
        "prefix": prefix,
        "outputDir": str(out_dir.resolve()),
        "files": files,
        "skipped": skipped,
        "qc": qc,
    }
