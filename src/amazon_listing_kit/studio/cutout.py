"""Local product cutout with ISNet or BiRefNet (ONNX Runtime).

Source: commerce-backup/backend/app/listing/vision/cutout.py
Photoroom / paid-API paths were removed. Output is a same-size L mask (0–255).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageFilter, ImageOps

from amazon_listing_kit.deps import require_numpy, require_onnxruntime
from amazon_listing_kit.studio.models import BIREFNET, ISNET, MODELS, CutoutModelSpec, ensure_model

_INPUT_SIZE = 1024
_REFINE_MAX_EDGE = 2048


@dataclass(slots=True)
class CutoutResult:
    mask: Image.Image
    engine: str
    quality: float | None
    bbox: tuple[int, int, int, int] | None

    def mask_png(self) -> bytes:
        buffer = BytesIO()
        self.mask.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def open_rgb(content: bytes) -> Image.Image:
    with Image.open(BytesIO(content)) as source:
        image = ImageOps.exif_transpose(source)
        if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
            rgba = image.convert("RGBA")
            flat = Image.new("RGB", rgba.size, "white")
            flat.paste(rgba, mask=rgba.getchannel("A"))
            return flat
        return image.convert("RGB")


def _box(array, radius: int):
    np = require_numpy()
    padded = np.pad(array, ((1, 0), (1, 0)), mode="constant").cumsum(0).cumsum(1)
    height, width = array.shape
    y0 = np.clip(np.arange(height) - radius, 0, height)
    y1 = np.clip(np.arange(height) + radius + 1, 0, height)
    x0 = np.clip(np.arange(width) - radius, 0, width)
    x1 = np.clip(np.arange(width) + radius + 1, 0, width)
    total = padded[y1][:, x1] - padded[y0][:, x1] - padded[y1][:, x0] + padded[y0][:, x0]
    area = (y1 - y0)[:, None] * (x1 - x0)[None, :]
    return total / area


def guided_filter(guide, src, radius: int, eps: float):
    mean_i = _box(guide, radius)
    mean_p = _box(src, radius)
    cov_ip = _box(guide * src, radius) - mean_i * mean_p
    var_i = _box(guide * guide, radius) - mean_i * mean_i
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i
    return _box(a, radius) * guide + _box(b, radius)


class LocalCutoutEngine:
    def __init__(self) -> None:
        self._sessions: dict[str, object] = {}
        self._load_lock = threading.Lock()
        self._gate = threading.BoundedSemaphore(1)

    def _session(self, spec: CutoutModelSpec):
        session = self._sessions.get(spec.name)
        if session is not None:
            return session
        ort = require_onnxruntime()
        with self._load_lock:
            session = self._sessions.get(spec.name)
            if session is None:
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                options.inter_op_num_threads = 1
                options.enable_cpu_mem_arena = False
                options.enable_mem_pattern = False
                session = ort.InferenceSession(
                    str(ensure_model(spec)), sess_options=options, providers=["CPUExecutionProvider"]
                )
                self._sessions[spec.name] = session
        return session

    def _predict(self, spec: CutoutModelSpec, image: Image.Image):
        np = require_numpy()
        array = np.asarray(image.resize((_INPUT_SIZE, _INPUT_SIZE), Image.Resampling.BILINEAR), dtype=np.float32)
        array = (array / 255.0 - np.asarray(spec.mean, np.float32)) / np.asarray(spec.std, np.float32)
        session = self._session(spec)
        output = session.run(None, {session.get_inputs()[0].name: array.transpose(2, 0, 1)[None]})[0][0, 0]
        if spec.sigmoid:
            output = 1.0 / (1.0 + np.exp(-output))
        low, high = float(output.min()), float(output.max())
        return (output - low) / max(high - low, 1e-6)

    def segment(self, image: Image.Image, engine: str) -> CutoutResult:
        np = require_numpy()
        names = ["ISNET", "BIREFNET"] if engine == "FUSED" else [engine]
        with self._gate:
            predictions = [self._predict(MODELS[name], image) for name in names]
        quality = None
        if len(predictions) == 2:
            a, b = (prediction > 0.5 for prediction in predictions)
            union = int((a | b).sum())
            quality = float((a & b).sum() / union) if union else 0.0
        fused = np.maximum.reduce(predictions) if len(predictions) > 1 else predictions[0]
        mask = self._refine(image, fused)
        return CutoutResult(mask=mask, engine=engine, quality=quality, bbox=mask_bbox(mask))

    @staticmethod
    def _refine(image: Image.Image, probability) -> Image.Image:
        np = require_numpy()
        work = image
        if max(image.size) > _REFINE_MAX_EDGE:
            work = image.copy()
            work.thumbnail((_REFINE_MAX_EDGE, _REFINE_MAX_EDGE), Image.Resampling.LANCZOS)
        coarse = Image.fromarray((probability * 255).astype(np.uint8)).resize(work.size, Image.Resampling.BILINEAR)
        guide = np.asarray(work.convert("L"), dtype=np.float32) / 255.0
        src = np.asarray(coarse, dtype=np.float32) / 255.0
        radius = max(2, round(max(work.size) / 512))
        refined = guided_filter(guide, src, radius, 1e-4)
        band = 4 * radius + 1
        binary = coarse.point(lambda value: 255 if value >= 128 else 0)
        interior = np.asarray(binary.filter(ImageFilter.MinFilter(band))) > 0
        exterior = np.asarray(binary.filter(ImageFilter.MaxFilter(band))) == 0
        refined = np.where(interior, 1.0, np.where(exterior, 0.0, refined))
        refined = np.clip((refined - 0.04) / 0.92, 0.0, 1.0)
        mask = Image.fromarray((refined * 255).astype(np.uint8))
        if mask.size != image.size:
            mask = mask.resize(image.size, Image.Resampling.BILINEAR)
        return mask


def mask_bbox(mask: Image.Image, threshold: int = 128) -> tuple[int, int, int, int] | None:
    binary = mask.point(lambda value: 255 if value >= threshold else 0)
    cleaned = binary.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
    box = cleaned.getbbox() or binary.getbbox()
    if box is None:
        return None
    left, top, right, bottom = box
    return left, top, right - left, bottom - top


local_cutout = LocalCutoutEngine()


def cutout_bytes(content: bytes, *, engine: str = "ISNET") -> CutoutResult:
    return local_cutout.segment(open_rgb(content), engine)


__all__ = ["BIREFNET", "ISNET", "CutoutResult", "cutout_bytes", "guided_filter", "mask_bbox", "open_rgb", "local_cutout"]
