"""Local cutout model files: download-on-demand from rembg releases, SHA-256 checked.

Source: commerce-backup/backend/app/listing/vision/models.py

Both models are commercially usable: ISNet (DIS, Apache-2.0) and BiRefNet (MIT).
BRIA RMBG is not used. Files are cached under ~/.cache/amazon-listing-kit/models
(or $AMAZON_LISTING_KIT_MODEL_DIR).
"""

from __future__ import annotations

import fcntl
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from amazon_listing_kit.studio.typography import cache_dir

_RELEASE = "https://github.com/danielgatis/rembg/releases/download/v0.0.0"


@dataclass(frozen=True, slots=True)
class CutoutModelSpec:
    name: str
    filename: str
    sha256: str
    size: int
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    sigmoid: bool
    license: str

    @property
    def url(self) -> str:
        return f"{_RELEASE}/{self.filename}"


ISNET = CutoutModelSpec(
    name="ISNET",
    filename="isnet-general-use.onnx",
    sha256="60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
    size=178_648_008,
    mean=(0.5, 0.5, 0.5),
    std=(1.0, 1.0, 1.0),
    sigmoid=False,
    license="Apache-2.0",
)
BIREFNET = CutoutModelSpec(
    name="BIREFNET",
    filename="BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx",
    sha256="5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333",
    size=224_005_088,
    mean=(0.485, 0.456, 0.406),
    std=(0.229, 0.224, 0.225),
    sigmoid=True,
    license="MIT",
)
MODELS = {spec.name: spec for spec in (ISNET, BIREFNET)}


def model_dir() -> Path:
    override = os.environ.get("AMAZON_LISTING_KIT_MODEL_DIR")
    if override:
        return Path(override)
    return cache_dir() / "models"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_model(spec: CutoutModelSpec, *, download: bool | None = None) -> Path:
    directory = model_dir()
    path = directory / spec.filename
    if path.is_file() and path.stat().st_size == spec.size:
        return path
    auto = os.environ.get("AMAZON_LISTING_KIT_AUTO_DOWNLOAD", "1") not in {"0", "false", "False"}
    if not (auto if download is None else download):
        raise FileNotFoundError(
            f"Cutout model {spec.filename} is not cached at {path}. "
            "Set AMAZON_LISTING_KIT_AUTO_DOWNLOAD=1 or download it from "
            f"{spec.url} ({spec.license})."
        )
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / f".{spec.filename}.lock"
    with lock_path.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.is_file() and path.stat().st_size == spec.size:
            return path
        partial = directory / f"{spec.filename}.part"
        import urllib.request

        request = urllib.request.Request(spec.url, headers={"User-Agent": "amazon-listing-kit"})
        with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as file:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                file.write(chunk)
        if partial.stat().st_size != spec.size or _sha256(partial) != spec.sha256:
            partial.unlink(missing_ok=True)
            raise RuntimeError(f"Downloaded model {spec.filename} failed the size or SHA-256 check.")
        os.replace(partial, path)
    return path
