"""Comparison and icon marks stay real Inter glyphs when lucide.ttf is absent.

Inter's .notdef is a black "NO GLYPH" box. U+2715 ✕ (the old circle-x fallback)
is not in the bundled Inter font; U+2713 ✓ and U+2717 ✗ are.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from tests.test_smoke import make_cutout_png


def _is_notdef(face: ImageFont.FreeTypeFont, char: str) -> bool:
    found = face.getmask(char, mode="L")
    missing = face.getmask("\uffff", mode="L")
    return found.size == missing.size and bytes(found) == bytes(missing)


def test_unicode_icon_fallbacks_are_supported_glyphs() -> None:
    from amazon_listing_kit.studio import typography

    assert not (typography.font_dir() / "lucide.ttf").is_file()
    face = typography.font("Bold", 72)
    expected = {
        "circle-check": "✓",
        "circle-x": "✗",
        "check": "✓",
        "x": "✗",
        "star": "★",
        "heart": "♥",
        "zap": "❖",
        "flame": "▲",
        "package": "▢",
        "shield-check": "✓",
    }
    for name, glyph in expected.items():
        assert typography.icon_char(name) == glyph
        assert not _is_notdef(face, glyph), f"{name} fallback {glyph!r} is .notdef"
    # The old cross is the bug: it must not be selected, and it is .notdef in Inter.
    assert typography.icon_char("circle-x") != "✕"
    assert _is_notdef(face, "✕")
    for name in ("sparkles", "coffee", "droplet"):
        assert not _is_notdef(face, typography.icon_char(name))


def test_missing_cross_stays_a_cross(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the mapped cross is absent from Inter, do not paint .notdef or a check."""
    from amazon_listing_kit.studio import typography

    monkeypatch.setitem(typography._UNICODE_ICONS, "circle-x", "✕")
    glyph = typography.icon_char("circle-x")
    face = typography.font("Bold", 72)
    assert glyph in {"✗", "×", "x"}
    assert not _is_notdef(face, glyph)


def test_render_listing_set_comparison_avoids_notdef(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numpy")
    from amazon_listing_kit.studio import typography
    from amazon_listing_kit.studio.listing import render_listing_set

    assert not (typography.font_dir() / "lucide.ttf").is_file()

    drawn: list[tuple[str, ImageFont.ImageFont | None]] = []
    original = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        face = kwargs.get("font")
        if face is None and len(args) >= 2:
            face = args[1]
        drawn.append((text if isinstance(text, str) else str(text), face))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)

    cutout = make_cutout_png(tmp_path / "mug-cutout.png")
    result = render_listing_set(
        cutout,
        tmp_path / "set",
        product_name="Sunrise Mug",
        prefix="B0GLYPH",
        facts={
            "headline": "A morning mug that smiles back",
            "sellingPoints": [
                {"title": "Fast heat", "detail": "Holds warmth through the commute", "icon": "zap"},
                {"title": "Gift-ready", "detail": "Packed in a sturdy box", "icon": "package"},
                {"title": "Chip resistant", "detail": "Glaze stays put", "icon": "shield-check"},
            ],
            "dimensions": {"width": 4.7, "height": 3.3, "length": 3.5, "weight": 0.7, "unit": "in", "weightUnit": "lb"},
            "inBox": [
                {"label": "Ceramic mug", "quantity": 1},
                {"label": "Gift box", "quantity": 2},
            ],
            "comparison": {
                "headline": "Why this mug",
                "rows": [
                    {"feature": "Hand-glazed finish", "ours": True, "others": False},
                    {"feature": "Dishwasher safe", "ours": True, "others": True},
                    {"feature": "Gift-ready box", "ours": True, "others": False},
                ],
            },
        },
    )
    for code in ("MAIN", "PT01", "PT03", "PT07", "PT08"):
        assert code in result["files"], result["skipped"]

    pt08 = Path(result["files"]["PT08"])
    assert pt08.name == "B0GLYPH.PT08.jpg"
    with Image.open(pt08) as image:
        assert image.size == (2000, 2000)
        image.load()

    blob = "".join(text for text, _ in drawn)
    # Positive cells and the shield icon use the check; negative cells use the ballot x.
    assert blob.count("✓") >= 4
    assert blob.count("✗") >= 2
    assert "✕" not in blob
    for missing in ("⚡", "▣", "☑"):
        assert missing not in blob

    for text, face in drawn:
        if not isinstance(face, ImageFont.FreeTypeFont):
            continue
        for char in text:
            if char.isspace():
                continue
            assert not _is_notdef(face, char), f"{char!r} (U+{ord(char):04X}) drew as .notdef"
