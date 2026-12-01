"""Source-photo inspection: resolution, blur, cut-off, product size.

Source: commerce-backup/backend/app/listing/vision/inspect.py
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from PIL import Image, ImageFilter

from amazon_listing_kit.deps import require_numpy
from amazon_listing_kit.studio.enums import SourceWarning

_MIN_IMAGE_EDGE = 1000
_MIN_PRODUCT_EDGE = 880
_BLUR_THRESHOLD = 25.0
_MIN_PRODUCT_AREA = 0.06
_MIN_COVERAGE = 0.005
_CUT_OFF_EDGE_RATIO = 0.04


@dataclass(slots=True)
class Inspection:
    width: int
    height: int
    product_edge: int = 0
    coverage: float = 0.0
    sharpness: float = 0.0
    quality: float | None = None
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _sharpness(image: Image.Image, bbox: tuple[int, int, int, int] | None) -> float:
    np = require_numpy()
    region = image.crop((bbox[0], bbox[1], bbox[0] + bbox[2], bbox[1] + bbox[3])) if bbox else image
    region = region.convert("L")
    region.thumbnail((1024, 1024))
    lap = region.filter(ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128))
    return float(np.asarray(lap, dtype=np.float32).var())


def _cut_off(mask: Image.Image) -> bool:
    np = require_numpy()
    array = np.asarray(mask) >= 128
    height, width = array.shape
    edges = (array[0, :], array[-1, :], array[:, 0], array[:, -1])
    lengths = (width, width, height, height)
    return any(edge.sum() > length * _CUT_OFF_EDGE_RATIO for edge, length in zip(edges, lengths, strict=True))


def inspect_source(
    image: Image.Image,
    mask: Image.Image,
    bbox: tuple[int, int, int, int] | None,
    quality: float | None = None,
    *,
    quality_warn: float = 0.65,
) -> Inspection:
    np = require_numpy()
    width, height = image.size
    result = Inspection(width=width, height=height, quality=quality)
    coverage = float((np.asarray(mask) >= 128).mean())
    result.coverage = round(coverage, 4)
    if bbox is None or coverage < _MIN_COVERAGE:
        result.warnings.append(SourceWarning.NO_PRODUCT_FOUND.value)
        return result
    result.product_edge = max(bbox[2], bbox[3])
    result.sharpness = round(_sharpness(image, bbox), 1)
    if max(width, height) < _MIN_IMAGE_EDGE or result.product_edge < _MIN_PRODUCT_EDGE:
        result.warnings.append(SourceWarning.LOW_RESOLUTION.value)
    if result.sharpness < _BLUR_THRESHOLD:
        result.warnings.append(SourceWarning.BLURRY.value)
    if _cut_off(mask):
        result.warnings.append(SourceWarning.PRODUCT_CUT_OFF.value)
    if bbox[2] * bbox[3] / (width * height) < _MIN_PRODUCT_AREA:
        result.warnings.append(SourceWarning.PRODUCT_TOO_SMALL.value)
    if quality is not None and quality < quality_warn:
        result.warnings.append(SourceWarning.COMPLEX_EDGES.value)
    return result
