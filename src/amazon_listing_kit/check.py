"""Amazon main-image checks, ported from Eluvana's browser tool.

Source: commerce-front/apps/web-site/src/scripts/main-image-check.ts

Pure functions over an RGBA pixel buffer so the same logic can run in an MCP
tool or a test. Background is found by flooding in from every edge pixel
across light pixels that barely differ from their neighbour. Whatever the
fill reaches is background; everything else (including white parts of the
product that never touch the edge) is the product.
"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image

Status = Literal["fail", "pass", "warn"]

LIGHT = 232
BELOW_EDGE = 8
STEP = 9
NEAR = 250
SPECK = 0.004
ACCEPTED_TYPES = frozenset({"image/gif", "image/jpeg", "image/png", "image/tiff"})
MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Box:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True, slots=True)
class Check:
    id: Literal["background", "edges", "fill", "format", "size", "square"]
    label: str
    status: Status
    value: str
    detail: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "status": self.status,
            "value": self.value,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class Analysis:
    width: int
    height: int
    background: bytes  # 1 = background reached from the edge, 0 = product
    box: Box | None
    pure_share: float
    near_share: float
    edge_background: float
    off_white: tuple[int, int, int] | None
    fill: float
    has_transparency: bool


def is_pure_white(data: bytes | bytearray, i: int) -> bool:
    return data[i] == 255 and data[i + 1] == 255 and data[i + 2] == 255 and data[i + 3] == 255


def _darkest(data: bytes | bytearray, i: int) -> int:
    return min(data[i], data[i + 1], data[i + 2]) if data[i + 3] == 255 else 0


def _light_floor(data: bytes | bytearray, width: int, height: int) -> int:
    histogram = [0] * 256
    for x in range(width):
        histogram[_darkest(data, x * 4)] += 1
        histogram[_darkest(data, ((height - 1) * width + x) * 4)] += 1
    for y in range(height):
        histogram[_darkest(data, y * width * 4)] += 1
        histogram[_darkest(data, (y * width + width - 1) * 4)] += 1
    seen = 0
    half = width + height
    for value in range(256):
        seen += histogram[value]
        if seen >= half:
            return max(LIGHT, value - BELOW_EDGE)
    return LIGHT


def analyse(data: bytes | bytearray, width: int, height: int) -> Analysis:
    total = width * height
    background = bytearray(total)
    stack = [0] * total
    top = 0
    has_transparency = False
    floor = _light_floor(data, width, height)

    def is_light(i: int) -> bool:
        return _darkest(data, i) >= floor

    def mark(p: int) -> None:
        nonlocal top
        background[p] = 1
        stack[top] = p
        top += 1

    def spread(frm: int, to: int) -> None:
        if background[to] or not is_light(to * 4):
            return
        a, b = frm * 4, to * 4
        step = abs(data[a] - data[b]) + abs(data[a + 1] - data[b + 1]) + abs(data[a + 2] - data[b + 2])
        if step <= STEP:
            mark(to)

    def seed(p: int) -> None:
        if not background[p] and is_light(p * 4):
            mark(p)

    for x in range(width):
        seed(x)
        seed((height - 1) * width + x)
    for y in range(height):
        seed(y * width)
        seed(y * width + width - 1)
    while top > 0:
        top -= 1
        p = stack[top]
        x = p % width
        if x > 0:
            spread(p, p - 1)
        if x < width - 1:
            spread(p, p + 1)
        if p >= width:
            spread(p, p - width)
        if p < total - width:
            spread(p, p + width)

    row_product = [0] * height
    col_product = [0] * width
    for p in range(total):
        if data[p * 4 + 3] < 255:
            has_transparency = True
        if not background[p]:
            row_product[p // width] += 1
            col_product[p % width] += 1

    band = max(2, round(min(width, height) * 0.015))
    edge_count = bg_count = pure_count = near_count = 0
    off_r = off_g = off_b = 0
    for y in range(height):
        in_row_band = y < band or y >= height - band
        x = 0
        while x < width:
            if not in_row_band and band <= x < width - band:
                x = width - band
                continue
            edge_count += 1
            p = y * width + x
            x += 1
            if not background[p]:
                continue
            bg_count += 1
            i = p * 4
            if is_pure_white(data, i):
                pure_count += 1
                near_count += 1
                continue
            if data[i] >= NEAR and data[i + 1] >= NEAR and data[i + 2] >= NEAR:
                near_count += 1
            off_r += data[i]
            off_g += data[i + 1]
            off_b += data[i + 2]

    def span(counts: list[int], across: int) -> tuple[int, int] | None:
        minimum = max(2, round(across * SPECK))
        first = last = -1
        for k, count in enumerate(counts):
            if count >= minimum:
                if first < 0:
                    first = k
                last = k
        return None if first < 0 else (first, last)

    rows = span(row_product, width)
    cols = span(col_product, height)
    box = Box(x=cols[0], y=rows[0], w=cols[1] - cols[0] + 1, h=rows[1] - rows[0] + 1) if rows and cols else None
    off_count = bg_count - pure_count
    return Analysis(
        width=width,
        height=height,
        background=bytes(background),
        box=box,
        pure_share=pure_count / bg_count if bg_count else 0.0,
        near_share=near_count / bg_count if bg_count else 0.0,
        edge_background=bg_count / edge_count if edge_count else 0.0,
        off_white=(round(off_r / off_count), round(off_g / off_count), round(off_b / off_count))
        if off_count
        else None,
        fill=max(box.w / width, box.h / height) if box else 0.0,
        has_transparency=has_transparency,
    )


def _pct(n: float) -> str:
    return f"{round(n * 100)}%"


def _px(n: int) -> str:
    return f"{n:,}"


@dataclass(frozen=True, slots=True)
class FileFacts:
    type: str
    bytes: int
    width: int
    height: int


def checks(file: FileFacts, analysis: Analysis) -> list[Check]:
    out: list[Check] = []
    longest = max(file.width, file.height)
    dims = f"{_px(file.width)} × {_px(file.height)} px"

    if longest < 1000:
        out.append(
            Check(
                "size",
                "Image size",
                "fail",
                dims,
                "Under Amazon’s 1,000 px minimum on the longest side. Shoppers can’t zoom, and the image may be rejected.",
            )
        )
    elif longest < 1600:
        out.append(
            Check(
                "size",
                "Image size",
                "warn",
                dims,
                "Meets Amazon’s 1,000 px minimum, so zoom works, but the zoomed view looks soft. Aim for 2,000 × 2,000.",
            )
        )
    else:
        out.append(Check("size", "Image size", "pass", dims, "Large enough for a sharp zoomed view."))

    ratio = file.width / file.height
    if abs(ratio - 1) <= 0.02:
        out.append(
            Check("square", "Aspect ratio", "pass", "1:1", "Square, so search results and the gallery show it uncropped.")
        )
    else:
        out.append(
            Check(
                "square",
                "Aspect ratio",
                "warn",
                f"{ratio:.2f}:1",
                "Not square. Amazon accepts it, but pads or crops it in search results and the image block.",
            )
        )

    kind = (file.type.replace("image/", "").upper() if file.type else "Unknown") or "Unknown"
    mb = f"{file.bytes / 1024 / 1024:.1f}"
    if file.type not in ACCEPTED_TYPES:
        out.append(
            Check(
                "format",
                "File format",
                "fail",
                kind,
                "Amazon accepts JPEG, PNG, TIFF and GIF. Convert to JPEG before uploading.",
            )
        )
    elif file.bytes > MAX_BYTES:
        out.append(
            Check(
                "format",
                "File format",
                "fail",
                f"{kind} · {mb} MB",
                "Over Amazon’s 10 MB limit. Re-save as JPEG at around 90% quality.",
            )
        )
    elif analysis.has_transparency:
        out.append(
            Check(
                "format",
                "File format",
                "warn",
                f"{kind} · transparent",
                "The image has transparent pixels. Flatten it onto pure white, or Amazon decides what shows through.",
            )
        )
    else:
        out.append(
            Check("format", "File format", "pass", f"{kind} · {mb} MB", "An accepted format, under the 10 MB limit.")
        )

    white_backdrop = analysis.edge_background >= 0.5
    off = f"RGB {', '.join(str(c) for c in analysis.off_white)}" if analysis.off_white else ""
    if not white_backdrop:
        out.append(
            Check(
                "background",
                "Pure white background",
                "fail",
                f"{_pct(1 - analysis.edge_background)} of edge is not white",
                "This looks like a photo on a coloured or busy surface. The main image needs the product cut out onto RGB 255, 255, 255.",
            )
        )
    elif analysis.pure_share >= 0.97:
        out.append(
            Check(
                "background",
                "Pure white background",
                "pass",
                f"{_pct(analysis.pure_share)} pure white",
                "The background is true RGB 255, 255, 255.",
            )
        )
    elif analysis.near_share >= 0.97:
        out.append(
            Check(
                "background",
                "Pure white background",
                "warn",
                f"{_pct(analysis.pure_share)} pure white",
                f"White to the eye, but much of it is {off} rather than 255 — usually JPEG compression or a colour correction. Set it to exactly 255 to be safe.",
            )
        )
    else:
        out.append(
            Check(
                "background",
                "Pure white background",
                "fail",
                f"{_pct(analysis.pure_share)} pure white",
                f"The background is off-white (around {off}). It can pass for white on screen but fails Amazon’s RGB 255, 255, 255 rule.",
            )
        )

    if not white_backdrop or analysis.box is None:
        why = (
            "Fix the background first: the product can’t be told apart from it."
            if analysis.box
            else "No product was found on the background."
        )
        out.append(Check("fill", "Product fills 85% of frame", "fail", "Not measurable", why))
        out.append(Check("edges", "Whole product in frame", "fail", "Not measurable", why))
        return out

    if analysis.fill >= 0.85:
        out.append(
            Check(
                "fill",
                "Product fills 85% of frame",
                "pass",
                f"{_pct(analysis.fill)} fill",
                "The product dominates the frame, as Amazon asks.",
            )
        )
    elif analysis.fill >= 0.7:
        out.append(
            Check(
                "fill",
                "Product fills 85% of frame",
                "warn",
                f"{_pct(analysis.fill)} fill",
                "A little small. Crop tighter so the product reaches 85% of the frame.",
            )
        )
    else:
        out.append(
            Check(
                "fill",
                "Product fills 85% of frame",
                "fail",
                f"{_pct(analysis.fill)} fill",
                "The product floats in empty white space. It will look tiny next to competitors in search.",
            )
        )

    box = analysis.box
    touches = box.x <= 0 or box.y <= 0 or box.x + box.w >= analysis.width or box.y + box.h >= analysis.height
    if touches:
        out.append(
            Check(
                "edges",
                "Whole product in frame",
                "warn",
                "Touches the edge",
                "The product runs into the edge of the image. Make sure nothing is cut off, and leave a small margin.",
            )
        )
    else:
        out.append(
            Check(
                "edges",
                "Whole product in frame",
                "pass",
                "Margin on all sides",
                "Nothing is cropped at the edges.",
            )
        )
    return out


def _guess_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
    }.get(suffix) or (mimetypes.guess_type(path.name)[0] or "")


def load_rgba(path: Path) -> tuple[Image.Image, bytearray, int, int]:
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        # Work on a copy so the file handle can close.
        rgba = rgba.copy()
    width, height = rgba.size
    return rgba, bytearray(rgba.tobytes()), width, height


def analyse_image(path: str | Path, *, max_pixels: int = 4_000_000) -> tuple[FileFacts, Analysis]:
    """Load a file and run analysis, downsampling very large photos the same way the web tool does."""
    path = Path(path)
    raw_size = path.stat().st_size
    with Image.open(path) as source:
        orig_w, orig_h = source.size
        rgba = source.convert("RGBA")
        scale = min(1.0, (max_pixels / max(orig_w * orig_h, 1)) ** 0.5)
        if scale < 1:
            work = rgba.resize((max(1, round(orig_w * scale)), max(1, round(orig_h * scale))), Image.Resampling.NEAREST)
        else:
            work = rgba
        work = work.copy()
    data = bytearray(work.tobytes())
    analysis = analyse(data, work.width, work.height)
    facts = FileFacts(type=_guess_type(path), bytes=raw_size, width=orig_w, height=orig_h)
    # Scale the box / fill back is unnecessary: fill is a ratio, and size checks use original dimensions.
    # Edge/background shares were measured on the (possibly downsampled) buffer, which matches the web tool.
    if scale < 1 and analysis.box is not None:
        inv = 1 / scale
        box = analysis.box
        analysis = Analysis(
            width=orig_w,
            height=orig_h,
            background=analysis.background,
            box=Box(
                x=round(box.x * inv),
                y=round(box.y * inv),
                w=round(box.w * inv),
                h=round(box.h * inv),
            ),
            pure_share=analysis.pure_share,
            near_share=analysis.near_share,
            edge_background=analysis.edge_background,
            off_white=analysis.off_white,
            fill=analysis.fill,
            has_transparency=analysis.has_transparency,
        )
    elif scale < 1:
        analysis = Analysis(
            width=orig_w,
            height=orig_h,
            background=analysis.background,
            box=None,
            pure_share=analysis.pure_share,
            near_share=analysis.near_share,
            edge_background=analysis.edge_background,
            off_white=analysis.off_white,
            fill=analysis.fill,
            has_transparency=analysis.has_transparency,
        )
    return facts, analysis


def verdict(found: list[Check]) -> dict:
    fails = sum(1 for item in found if item.status == "fail")
    warns = sum(1 for item in found if item.status == "warn")
    tone: Status = "fail" if fails else "warn" if warns else "pass"
    titles = {
        "fail": "Likely to be flagged",
        "warn": "Should pass, with fixes worth making",
        "pass": "Ready for Seller Central",
    }
    passed = len(found) - fails - warns
    return {
        "status": tone,
        "title": titles[tone],
        "score": f"{passed} of {len(found)} checks passed",
        "passed": passed,
        "failed": fails,
        "warnings": warns,
        "checks": [item.as_dict() for item in found],
    }


def check_main_image(image_path: str | Path, platform: str = "amazon") -> dict:
    """Run the six measurable Amazon main-image checks (other platforms reuse the same report, with notes)."""
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    facts, analysis = analyse_image(path)
    found = checks(facts, analysis)
    result = verdict(found)
    result["image"] = str(path.resolve())
    result["platform"] = (platform or "amazon").lower()
    result["fill"] = round(analysis.fill, 4)
    result["size"] = [facts.width, facts.height]
    if result["platform"] != "amazon":
        result["note"] = (
            "Pixel checks follow Amazon’s main-image rules (RGB 255, 85% fill, 1,000 px minimum). "
            "Shopify, Etsy and eBay are more relaxed — see the skill for those specs."
        )
    return result
