"""Shared compositing: product layer, contact shadow, white composite, encode, main-image QC.

Source: commerce-backup/backend/app/listing/render/base.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import TypeVar

from PIL import Image, ImageDraw, ImageFilter

from amazon_listing_kit.deps import require_numpy
from amazon_listing_kit.studio.layout import Labels, Layout

WHITE = (255, 255, 255)
L = TypeVar("L", bound=Layout)


@dataclass(slots=True)
class SourceImage:
    id: str
    image: Image.Image
    mask: Image.Image
    bbox: tuple[int, int, int, int]
    role: str = "FRONT"
    label: str = ""
    quantity: int = 1


@dataclass(slots=True)
class Style:
    configured: bool = False
    accent: str = "#1F4E79"
    background: str = "#F4F6F8"
    scene_tone: str = ""
    title_font: str = "INTER"
    body_font: str = "INTER"
    icon_style: str = "LINE"
    ink: str = "#14181C"
    muted: str = "#5A6470"


@dataclass(slots=True)
class RenderContext:
    width: int
    height: int
    max_bytes: int
    style: Style
    language: str = "en-US"
    facts: dict = field(default_factory=dict)
    sources: dict[str, SourceImage] = field(default_factory=dict)
    background_color: str | None = None
    platform: str = "Amazon"
    layout: Layout | None = None
    labels: Labels = field(default_factory=Labels)

    @property
    def unit(self) -> int:
        return min(self.width, self.height)

    def layout_as(self, model: type[L]) -> L:
        return self.layout if isinstance(self.layout, model) else model()

    def source(self, source_id: str | None, *, roles: tuple[str, ...] = ("FRONT",)) -> SourceImage:
        if source_id and source_id in self.sources:
            return self.sources[source_id]
        for role in roles:
            for source in self.sources.values():
                if source.role == role:
                    return source
        if not self.sources:
            raise RenderError("NO_SOURCE", "This product has no usable photo yet.")
        return next(iter(self.sources.values()))


@dataclass(slots=True)
class Rendered:
    image: Image.Image
    candidates: list[tuple[str, Image.Image]] = field(default_factory=list)
    qc: dict = field(default_factory=dict)


class RenderError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def mix(color: tuple[int, int, int], other: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    return tuple(round(a * (1 - ratio) + b * ratio) for a, b in zip(color, other, strict=True))


def product_layer(source: SourceImage, max_width: float, max_height: float, *, max_upscale: float = 2.5) -> Image.Image:
    x, y, w, h = source.bbox
    pad = max(2, round(max(w, h) * 0.01))
    box = (
        max(0, x - pad),
        max(0, y - pad),
        min(source.image.width, x + w + pad),
        min(source.image.height, y + h + pad),
    )
    rgba = decontaminate(source.image.crop(box), source.mask.crop(box))
    scale = min(max_width / max(w, 1), max_height / max(h, 1), max_upscale)
    size = (max(1, round(rgba.width * scale)), max(1, round(rgba.height * scale)))
    layer = rgba.resize(size, Image.Resampling.LANCZOS)
    if scale > 1.2:
        rgb = layer.convert("RGB").filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
        rgb.putalpha(layer.getchannel("A"))
        layer = rgb
    return layer


def decontaminate(image: Image.Image, mask: Image.Image) -> Image.Image:
    np = require_numpy()
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    alpha = np.asarray(mask, dtype=np.float32) / 255.0
    edge = (alpha > 0.02) & (alpha < 0.98)
    alpha = np.clip((alpha - 0.15) / 0.85, 0.0, 1.0)
    if edge.any():
        weight = (np.asarray(mask, dtype=np.float32) < 10).astype(np.float32)
        radius = max(3, round(max(image.size) / 150))
        blur = ImageFilter.BoxBlur(radius)
        weight_blur = np.asarray(Image.fromarray((weight * 255).astype(np.uint8)).filter(blur), np.float32) / 255.0
        background = np.zeros_like(rgb)
        for channel in range(3):
            plane = Image.fromarray(np.clip(rgb[..., channel] * weight, 0, 255).astype(np.uint8))
            background[..., channel] = np.asarray(plane.filter(blur), np.float32)
        background /= np.maximum(weight_blur, 1e-3)[..., None]
        known = (weight_blur > 0.05)[..., None]
        a = np.maximum(alpha, 0.05)[..., None]
        foreground = np.clip((rgb - (1 - a) * background) / a, 0, 255)
        rgb = np.where(edge[..., None] & known, foreground, rgb)
    rgba = np.dstack([rgb, alpha * 255.0]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def trimmed_alpha_box(layer: Image.Image) -> tuple[int, int, int, int]:
    box = layer.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
    return box or (0, 0, layer.width, layer.height)


def contact_shadow(
    canvas_size: tuple[int, int],
    product_box: tuple[int, int, int, int],
    *,
    strength: float = 0.28,
    color: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    left, _top, right, bottom = product_box
    width = right - left
    ellipse_h = max(8, round(width * 0.06))
    core = Image.new("L", canvas_size, 0)
    draw = ImageDraw.Draw(core)
    room = max(4, (canvas_size[1] - bottom) / 2)
    below = min(ellipse_h * 0.4, room / 3)
    blur = max(4, min(ellipse_h * 0.6, room / 3))
    draw.ellipse(
        (left + width * 0.08, bottom - ellipse_h * 0.55, right - width * 0.08, bottom + below),
        fill=round(255 * strength),
    )
    shadow = core.filter(ImageFilter.GaussianBlur(blur))
    layer = Image.new("RGBA", canvas_size, (*color, 0))
    layer.putalpha(shadow)
    return layer


def compose_on(
    background: Image.Image,
    layer: Image.Image,
    position: tuple[int, int],
    *,
    shadow: bool = True,
    shadow_strength: float = 0.28,
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    canvas = background.convert("RGBA")
    inner = trimmed_alpha_box(layer)
    box = (position[0] + inner[0], position[1] + inner[1], position[0] + inner[2], position[1] + inner[3])
    if shadow:
        canvas.alpha_composite(contact_shadow(canvas.size, box, strength=shadow_strength))
    canvas.alpha_composite(layer, dest=position)
    return canvas.convert("RGB"), box


def white_composite(
    source: SourceImage,
    width: int,
    height: int,
    *,
    fill: float = 0.88,
    shadow: bool = True,
    shadow_strength: float = 0.18,
    background_color: tuple[int, int, int] = WHITE,
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    layer = product_layer(source, width * fill, height * fill)
    inner = trimmed_alpha_box(layer)
    product_w, product_h = inner[2] - inner[0], inner[3] - inner[1]
    x = round((width - product_w) / 2 - inner[0])
    y = round((height - product_h) / 2 - inner[1])
    background = Image.new("RGB", (width, height), background_color)
    image, box = compose_on(background, layer, (x, y), shadow=shadow, shadow_strength=shadow_strength)
    return (enforce_white_border(image) if background_color == WHITE else image), box


def enforce_white_border(image: Image.Image, ratio: float = 0.012) -> Image.Image:
    band = max(4, round(min(image.size) * ratio))
    draw = ImageDraw.Draw(image)
    width, height = image.size
    for rect in (
        (0, 0, width, band),
        (0, height - band, width, height),
        (0, 0, band, height),
        (width - band, 0, width, height),
    ):
        draw.rectangle((rect[0], rect[1], rect[2] - 1, rect[3] - 1), fill=WHITE)
    return image


def encode_jpeg(image: Image.Image, max_bytes: int) -> bytes:
    rgb = image.convert("RGB")
    for quality in (94, 90, 86, 82, 78, 72):
        buffer = BytesIO()
        try:
            rgb.save(buffer, format="JPEG", quality=quality, optimize=True, progressive=True, subsampling=0)
        except OSError:
            continue
        if buffer.tell() <= max_bytes:
            return buffer.getvalue()
    for quality in (86, 78, 72):
        buffer = BytesIO()
        rgb.save(buffer, format="JPEG", quality=quality, subsampling=0)
        if buffer.tell() <= max_bytes:
            return buffer.getvalue()
    raise RenderError("OUTPUT_TOO_LARGE", "The image is still over the file-size limit after compression.")


def main_compliance(
    content: bytes, product_box: tuple[int, int, int, int], *, min_fill: float = 0.85, min_edge: int = 1000
) -> dict:
    np = require_numpy()
    with Image.open(BytesIO(content)) as encoded:
        rgb = np.asarray(encoded.convert("RGB"))
    height, width, _ = rgb.shape
    band = max(4, min(width, height) // 100)
    border = np.concatenate(
        [
            rgb[:band].reshape(-1, 3),
            rgb[-band:].reshape(-1, 3),
            rgb[:, :band].reshape(-1, 3),
            rgb[:, -band:].reshape(-1, 3),
        ]
    )
    pure_white = float((border.min(axis=1) >= 255).mean())
    left, top, right, bottom = product_box
    fill = max((right - left) / width, (bottom - top) / height)
    checks = {
        "pureWhiteBorder": pure_white >= 0.995,
        "productFill": fill >= min_fill,
        "minEdge": min(width, height) >= min_edge,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "productFill": round(fill, 3),
        "whiteBorderRatio": round(pure_white, 4),
        "size": [width, height],
    }


def encode_output(image: Image.Image, max_bytes: int, image_format: str) -> bytes:
    if image_format == "jpeg":
        return encode_jpeg(image, max_bytes)
    rgb = image.convert("RGB")
    for quality in (94, 90, 86, 82, 78, 72) if image_format == "webp" else (100,):
        buffer = BytesIO()
        if image_format == "png":
            rgb.save(buffer, format="PNG", optimize=True)
        else:
            rgb.save(buffer, format="WEBP", quality=quality)
        if buffer.tell() <= max_bytes:
            return buffer.getvalue()
    raise RenderError("OUTPUT_TOO_LARGE", "The image is still over the file-size limit after compression.")
