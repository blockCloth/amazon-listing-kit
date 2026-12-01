"""Fix a product photo into an Amazon-compliant white-background main image.

Two complementary techniques, both Pillow-only:

* A general backdrop flood-fill (from the edges, across similarly coloured
  pixels) so a light-grey desk or paper backdrop can be replaced with RGB 255.
* The near-white refinement from commerce-backup/backend/app/assets/white_background.py
  (adaptive luma floor, border-connected near-white, 99.5% pure-white test,
  reframe to a target fill). Used after compositing, and when the source is
  already almost white.

``cutout_fallback`` and all application-framework imports were left out.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

from amazon_listing_kit.check import analyse, check_main_image, is_pure_white

_LUMA_MIN = 235
_FLOOR_MARGIN = 3
_BORDER_STRIP = 16
_CHROMA_MAX = 16
_FEATHER = 3
_CLOSE_RADIUS = 2
_SPECK_RADIUS = 2
_PRODUCT_MIN = 0.05
_PRODUCT_MAX = 0.92
_CORNER_PATCH = 8
_CORNER_WHITE_MIN = 0.9
_CORNERS_REQUIRED = 3
PURE_WHITE_MIN = 0.995
_WHITE = (255, 255, 255)
# Fixer flood-fill: treat a uniform desk/paper colour (including mid grey) as backdrop.
_FIX_COLOR_STEP = 36
_FIX_EDGE_TOLERANCE = 48


@dataclass(frozen=True, slots=True)
class WhiteBackgroundSpec:
    min_fill: float = 0.85
    target_fill: float = 0.88


@dataclass(slots=True)
class _Detection:
    background: Image.Image
    product: Image.Image
    bbox: tuple[int, int, int, int] | None
    product_ratio: float


def _channel_min(rgb: Image.Image) -> Image.Image:
    red, green, blue = rgb.split()
    return ImageChops.darker(ImageChops.darker(red, green), blue)


def _count(mask: Image.Image) -> int:
    return mask.histogram()[255]


def _dilate(mask: Image.Image, radius: int) -> Image.Image:
    return mask.filter(ImageFilter.BoxBlur(radius)).point(lambda value: 255 if value else 0)


def _erode(mask: Image.Image, radius: int) -> Image.Image:
    return ImageChops.invert(_dilate(ImageChops.invert(mask), radius))


def _fill_ratio(bbox: tuple[int, int, int, int] | None, size: tuple[int, int]) -> float:
    if bbox is None:
        return 0.0
    left, top, right, bottom = bbox
    return max((right - left) / size[0], (bottom - top) / size[1])


def _has_transparency(image: Image.Image) -> bool:
    if image.mode in {"RGBA", "LA"}:
        return image.getchannel("A").getextrema()[0] < 255
    return image.mode == "P" and "transparency" in image.info


def _background_floor(rgb: Image.Image) -> int:
    width, height = rgb.size
    strip = max(1, min(_BORDER_STRIP, width // 4, height // 4))
    low = _channel_min(rgb)
    histogram = [0] * 256
    boxes = (
        (0, 0, width, strip),
        (0, height - strip, width, height),
        (0, 0, strip, height),
        (width - strip, 0, width, height),
    )
    for box in boxes:
        for value, count in enumerate(low.crop(box).histogram()):
            histogram[value] += count
    total = sum(histogram[_LUMA_MIN:])
    if not total:
        return _LUMA_MIN
    seen = 0
    for value in range(_LUMA_MIN, 256):
        seen += histogram[value]
        if seen >= total * 0.01:
            return max(_LUMA_MIN, value - _FLOOR_MARGIN)
    return _LUMA_MIN


def _near_white(rgb: Image.Image, floor: int = _LUMA_MIN) -> Image.Image:
    low = _channel_min(rgb)
    red, green, blue = rgb.split()
    high = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    bright = low.point(lambda value: 255 if value >= floor else 0)
    neutral = ImageChops.subtract(high, low).point(lambda value: 255 if value <= _CHROMA_MAX else 0)
    return ImageChops.darker(bright, neutral)


def _border_connected(candidate: Image.Image) -> Image.Image:
    import re
    from bisect import bisect_right

    run = re.compile(rb"\xff+")
    width, height = candidate.size
    data = candidate.tobytes()
    starts: list[list[int]] = []
    ends: list[list[int]] = []
    for y in range(height):
        offset = y * width
        spans = [match.span() for match in run.finditer(data, offset, offset + width)]
        starts.append([start - offset for start, _ in spans])
        ends.append([end - offset for _, end in spans])
    visited: list[set[int]] = [set() for _ in range(height)]
    stack: list[tuple[int, int]] = []
    for y in range(height):
        edge_row = y in {0, height - 1}
        for index, (start, end) in enumerate(zip(starts[y], ends[y], strict=True)):
            if edge_row or start == 0 or end == width:
                visited[y].add(index)
                stack.append((y, index))
    while stack:
        y, index = stack.pop()
        start, end = starts[y][index], ends[y][index]
        for ny in (y - 1, y + 1):
            if not 0 <= ny < height:
                continue
            row_starts, seen = starts[ny], visited[ny]
            neighbor = bisect_right(ends[ny], start)
            while neighbor < len(row_starts) and row_starts[neighbor] < end:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append((ny, neighbor))
                neighbor += 1
    output = bytearray(width * height)
    full = b"\xff" * width
    for y, indexes in enumerate(visited):
        offset = y * width
        for index in indexes:
            start, end = starts[y][index], ends[y][index]
            output[offset + start : offset + end] = full[: end - start]
    return Image.frombytes("L", (width, height), bytes(output))


def _corners_white(rgb: Image.Image) -> bool:
    width, height = rgb.size
    size = max(1, min(_CORNER_PATCH, width, height))
    candidate = _near_white(rgb)
    boxes = (
        (0, 0, size, size),
        (width - size, 0, width, size),
        (0, height - size, size, height),
        (width - size, height - size, width, height),
    )
    white = sum(_count(candidate.crop(box)) >= _CORNER_WHITE_MIN * size * size for box in boxes)
    return white >= _CORNERS_REQUIRED


def _detect(rgb: Image.Image) -> _Detection:
    candidate = _near_white(rgb, _background_floor(rgb))
    background = _border_connected(candidate)
    product = _erode(_dilate(ImageChops.invert(background), _CLOSE_RADIUS), _CLOSE_RADIUS)
    core = _dilate(_erode(product, _SPECK_RADIUS), _SPECK_RADIUS)
    width, height = rgb.size
    return _Detection(
        background=ImageChops.invert(product),
        product=product,
        bbox=core.getbbox(),
        product_ratio=_count(product) / (width * height),
    )


def _unreliable(rgb: Image.Image, detection: _Detection) -> str | None:
    if not _corners_white(rgb):
        return "corners_not_white"
    if detection.product_ratio > _PRODUCT_MAX:
        return "background_not_detected"
    if detection.product_ratio < _PRODUCT_MIN or detection.bbox is None:
        return "product_not_detected"
    return None


def _whiten(rgb: Image.Image, product: Image.Image) -> Image.Image:
    near = _dilate(product, 1)
    middle = _dilate(product, 2)
    far = _dilate(product, _FEATHER)
    weight = ImageChops.add(ImageChops.add(product, near, scale=2), ImageChops.add(middle, far, scale=2), scale=2)
    return Image.composite(rgb, Image.new("RGB", rgb.size, _WHITE), weight)


def _reframe(rgb: Image.Image, bbox: tuple[int, int, int, int], target: float) -> Image.Image:
    width, height = rgb.size
    left, top, right, bottom = bbox
    box_width, box_height = right - left, bottom - top
    scale = min(target * width / max(box_width, 1), target * height / max(box_height, 1))
    margin = _FEATHER + 1
    crop_box = (max(0, left - margin), max(0, top - margin), min(width, right + margin), min(height, bottom + margin))
    crop = rgb.crop(crop_box)
    resized = crop.resize(
        (max(1, round(crop.width * scale)), max(1, round(crop.height * scale))), Image.Resampling.LANCZOS
    )
    offset_x = round(width / 2 - box_width * scale / 2 - (left - crop_box[0]) * scale)
    offset_y = round(height / 2 - box_height * scale / 2 - (top - crop_box[1]) * scale)
    canvas = Image.new("RGB", (width, height), _WHITE)
    canvas.paste(resized, (offset_x, offset_y))
    return canvas


def whiten_background(image: Image.Image, spec: WhiteBackgroundSpec) -> tuple[Image.Image, dict]:
    """Replace a border-connected near-white backdrop with pure white and reframe if needed."""
    if _has_transparency(image):
        return image, {"status": "skipped", "reason": "transparent_background"}
    rgb = image.convert("RGB")
    detection = _detect(rgb)
    reason = _unreliable(rgb, detection)
    if reason:
        return image, {"status": "skipped", "reason": reason}
    fill_before = _fill_ratio(detection.bbox, rgb.size)
    outcome: dict = {"status": "applied", "fillBefore": round(fill_before, 4), "reframed": False}
    if detection.bbox is not None and fill_before < spec.min_fill:
        reframed = _reframe(rgb, detection.bbox, max(spec.target_fill, spec.min_fill))
        redetected = _detect(reframed)
        if not _unreliable(reframed, redetected):
            rgb, detection = reframed, redetected
            outcome["reframed"] = True
    result = _whiten(rgb, detection.product)
    if image.mode == "RGBA":
        result = result.convert("RGBA")
    return result, outcome


def measure_compliance(image: Image.Image, spec: WhiteBackgroundSpec | None = None) -> dict:
    min_fill = (spec or WhiteBackgroundSpec()).min_fill
    rgb = image.convert("RGB")
    detection = _detect(rgb)
    band = _dilate(detection.product, _FEATHER)
    core = ImageChops.darker(detection.background, ImageChops.invert(band))
    core_count = _count(core)
    pure = ImageChops.darker(core, _channel_min(rgb).point(lambda value: 255 if value == 255 else 0))
    pure_ratio = _count(pure) / core_count if core_count else 0.0
    fill_ratio = _fill_ratio(detection.bbox, rgb.size)
    reliable = not _has_transparency(image) and _unreliable(rgb, detection) is None
    return {
        "pureWhiteRatio": round(pure_ratio, 4),
        "fillRatio": round(fill_ratio, 4),
        "compliant": bool(reliable and pure_ratio >= PURE_WHITE_MIN and fill_ratio >= min_fill),
    }


def _flood_backdrop(rgba: Image.Image, *, color_step: int = _FIX_COLOR_STEP) -> Image.Image:
    """Mask (L) of backdrop pixels reachable from the edges with similar colour."""
    width, height = rgba.size
    data = rgba.tobytes()
    total = width * height
    background = bytearray(total)
    stack = [0] * total
    top = 0

    def color(p: int) -> tuple[int, int, int, int]:
        i = p * 4
        return data[i], data[i + 1], data[i + 2], data[i + 3]

    def similar(a: int, b: int) -> bool:
        ar, ag, ab, aa = color(a)
        br, bg, bb, ba = color(b)
        if aa < 128 or ba < 128:
            return ba < 128
        return abs(ar - br) + abs(ag - bg) + abs(ab - bb) <= color_step

    def mark(p: int) -> None:
        nonlocal top
        background[p] = 1
        stack[top] = p
        top += 1

    # Seed every edge pixel — the fixer must handle mid-grey paper, not only near-white.
    for x in range(width):
        mark(x)
        mark((height - 1) * width + x)
    for y in range(height):
        if not background[y * width]:
            mark(y * width)
        last = y * width + width - 1
        if not background[last]:
            mark(last)

    # Use the median edge colour as a second similarity anchor so a slightly
    # graded backdrop still fills, while a contrasting product stops the flood.
    edge_samples: list[tuple[int, int, int]] = []
    for x in range(0, width, max(1, width // 64)):
        for p in (x, (height - 1) * width + x):
            r, g, b, a = color(p)
            if a >= 128:
                edge_samples.append((r, g, b))
    for y in range(0, height, max(1, height // 64)):
        for p in (y * width, y * width + width - 1):
            r, g, b, a = color(p)
            if a >= 128:
                edge_samples.append((r, g, b))
    if edge_samples:
        sr = sorted(s[0] for s in edge_samples)[len(edge_samples) // 2]
        sg = sorted(s[1] for s in edge_samples)[len(edge_samples) // 2]
        sb = sorted(s[2] for s in edge_samples)[len(edge_samples) // 2]
    else:
        sr = sg = sb = 255

    def close_to_edge(p: int) -> bool:
        r, g, b, a = color(p)
        if a < 128:
            return True
        return abs(r - sr) + abs(g - sg) + abs(b - sb) <= _FIX_EDGE_TOLERANCE

    # Un-mark edge seeds that are clearly the product touching the frame.
    # We still need a starting set, so only drop seeds that are far from the edge colour.
    # (They stay marked if they already match.)

    while top > 0:
        top -= 1
        p = stack[top]
        x = p % width
        neighbors = []
        if x > 0:
            neighbors.append(p - 1)
        if x < width - 1:
            neighbors.append(p + 1)
        if p >= width:
            neighbors.append(p - width)
        if p < total - width:
            neighbors.append(p + width)
        for nxt in neighbors:
            if background[nxt]:
                continue
            if similar(p, nxt) and close_to_edge(nxt):
                mark(nxt)

    return Image.frombytes("L", (width, height), bytes(255 if pix else 0 for pix in background))


def extract_product_rgba(image: Image.Image) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Return an RGBA cutout of the product and its bounding box (left, top, right, bottom)."""
    if _has_transparency(image):
        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        box = alpha.point(lambda v: 255 if v >= 8 else 0).getbbox()
        if box:
            return rgba, box

    rgba = image.convert("RGBA")
    backdrop = _flood_backdrop(rgba)
    # Product = backdrop complement, with a small close to fill holes from compression noise.
    product = ImageChops.invert(backdrop)
    product = _erode(_dilate(product, 1), 1)
    # If the flood ate almost everything or almost nothing, fall back to the Amazon-style analyser.
    ratio = _count(product) / max(1, rgba.width * rgba.height)
    if ratio < 0.02 or ratio > 0.95:
        data = bytearray(rgba.tobytes())
        analysis = analyse(data, rgba.width, rgba.height)
        if analysis.box is not None:
            mask = Image.frombytes("L", (rgba.width, rgba.height), bytes(0 if v else 255 for v in analysis.background))
            product = _erode(_dilate(mask, 1), 1)
        elif ratio < 0.02 or ratio > 0.95:
            raise ValueError("Could not separate the product from the background. Try a plainer backdrop or a cutout PNG.")
    feathered = product.filter(ImageFilter.GaussianBlur(0.8))
    cut = rgba.copy()
    cut.putalpha(feathered)
    box = product.point(lambda v: 255 if v >= 128 else 0).getbbox()
    if box is None:
        raise ValueError("No product was found on the background.")
    return cut, box


def place_on_white(
    cut: Image.Image,
    box: tuple[int, int, int, int],
    size: int,
    target_fill: float,
) -> Image.Image:
    left, top, right, bottom = box
    product = cut.crop((left, top, right, bottom))
    pw, ph = product.size
    target = max(1, round(size * min(max(target_fill, 0.5), 0.95)))
    scale = min(target / max(pw, 1), target / max(ph, 1))
    new_size = (max(1, round(pw * scale)), max(1, round(ph * scale)))
    resized = product.resize(new_size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    x = (size - new_size[0]) // 2
    y = (size - new_size[1]) // 2
    canvas.alpha_composite(resized, (x, y))
    return canvas.convert("RGB")


def _encode_jpeg(image: Image.Image, dest: Path, max_bytes: int = 10 * 1024 * 1024) -> None:
    rgb = image.convert("RGB")
    last: bytes | None = None
    for quality in (94, 90, 86, 82, 78, 72):
        buffer = BytesIO()
        rgb.save(buffer, format="JPEG", quality=quality, optimize=True, progressive=True, subsampling=0)
        last = buffer.getvalue()
        if len(last) <= max_bytes:
            dest.write_bytes(last)
            return
    if last is not None:
        dest.write_bytes(last)
        return
    rgb.save(dest, format="JPEG", quality=90)


def fix_main_image(
    image_path: str | Path,
    output_path: str | Path,
    size: int = 2000,
    target_fill: float = 0.88,
) -> dict:
    """Whiten the backdrop, reframe onto a square RGB-255 canvas, and re-run compliance checks."""
    source = Path(image_path)
    dest = Path(output_path)
    if not source.is_file():
        raise FileNotFoundError(f"Image not found: {source}")
    if size < 1000:
        raise ValueError("size must be at least 1,000 px (Amazon’s minimum).")
    target_fill = min(max(float(target_fill), 0.6), 0.95)
    spec = WhiteBackgroundSpec(min_fill=0.85, target_fill=target_fill)

    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened)
        image = image.copy()

    # If the source is already a near-white studio shot, the original whitener is more precise.
    rgb = image.convert("RGB")
    used = "backdrop-flood"
    if _corners_white(rgb):
        whitened, outcome = whiten_background(rgb, spec)
        if outcome.get("status") == "applied":
            image = whitened
            used = "near-white-refine"

    cut, box = extract_product_rgba(image)
    canvas = place_on_white(cut, box, size, target_fill)
    # Final pass: force leftover near-white fringe to exact 255.
    polished, polish_outcome = whiten_background(canvas, spec)
    if polish_outcome.get("status") == "applied":
        canvas = polished.convert("RGB")

    dest.parent.mkdir(parents=True, exist_ok=True)
    suffix = dest.suffix.lower()
    if suffix in {".png"}:
        canvas.save(dest, format="PNG", optimize=True)
    else:
        if suffix not in {".jpg", ".jpeg"}:
            dest = dest.with_suffix(".jpg")
        _encode_jpeg(canvas, dest)

    report = check_main_image(dest, platform="amazon")
    report["output"] = str(dest.resolve())
    report["output_path"] = str(dest.resolve())
    report["source"] = str(source.resolve())
    report["method"] = used
    report["canvas"] = size
    report["targetFill"] = target_fill
    report["compliance"] = measure_compliance(canvas, spec)
    return report
