"""Marketplace canvas sizes and export file-name templates.

Amazon defaults match commerce-backup/backend/app/listing/platforms.py
(`builtin_plan`, `{prefix}.{code}.jpg`, 85% fill, 2000×2000).
Shopify / Etsy / eBay sizes come from commerce-front/apps/web-site/src/content/use-cases.ts.
These are static presets — no database.
"""

from __future__ import annotations

from dataclasses import dataclass

PRESETS: dict[str, dict] = {
    "amazon": {
        "name": "Amazon",
        "width": 2000,
        "height": 2000,
        "min_fill": 0.85,
        "max_bytes": 10 * 1024 * 1024,
        "file_name": "{prefix}.{code}.jpg",
        "background": "SOLID",
        "background_color": "#FFFFFF",
    },
    "shopify": {
        "name": "Shopify",
        "width": 2048,
        "height": 2048,
        "min_fill": 0.85,
        "max_bytes": 20 * 1024 * 1024,
        "file_name": "{prefix}-{index}.jpg",
        "background": "ANY",
        "background_color": "#FFFFFF",
    },
    "etsy": {
        "name": "Etsy",
        # 2000 px on the shortest side; a 2000×2500 4:5 canvas matches the search crop.
        "width": 2000,
        "height": 2500,
        "min_fill": 0.7,
        "max_bytes": 20 * 1024 * 1024,
        "file_name": "{prefix}-{index}.jpg",
        "background": "ANY",
        "background_color": None,
    },
    "ebay": {
        "name": "eBay",
        "width": 1600,
        "height": 1600,
        "min_fill": 0.8,
        "max_bytes": 12 * 1024 * 1024,
        "file_name": "{prefix}-{index}.jpg",
        "background": "ANY",
        "background_color": "#FFFFFF",
    },
}


@dataclass(frozen=True, slots=True)
class PlatformSpec:
    code: str
    name: str
    width: int
    height: int
    min_fill: float
    max_bytes: int
    file_name: str
    background: str
    background_color: str | None

    def file_name_for(self, prefix: str, code: str, index: int) -> str:
        values = {"prefix": prefix, "code": code, "index": f"{index:02d}"}
        name = self.file_name
        for key, value in values.items():
            name = name.replace("{" + key + "}", value)
        return name


def platform_spec(code: str | None, *, size: int | None = None) -> PlatformSpec:
    key = (code or "amazon").lower()
    if key not in PRESETS:
        raise ValueError(f"Unknown platform {code!r}. Use amazon, shopify, etsy or ebay.")
    raw = dict(PRESETS[key])
    if size is not None:
        # Keep the preset aspect ratio, scale the long side to `size`.
        w, h = raw["width"], raw["height"]
        if w >= h:
            raw["width"], raw["height"] = size, max(1, round(size * h / w))
        else:
            raw["height"], raw["width"] = size, max(1, round(size * w / h))
    return PlatformSpec(code=key, **raw)
