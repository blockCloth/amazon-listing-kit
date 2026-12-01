"""Smoke tests for the checker, fixer, listing-set renderer, and MCP server."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from amazon_listing_kit.check import check_main_image
from amazon_listing_kit.deps import STUDIO_INSTALL, require_numpy, require_onnxruntime
from amazon_listing_kit.fix import fix_main_image


def _draw_mug(draw: ImageDraw.ImageDraw, size: int, product: int, *, fill, outline=None) -> None:
    """Draw a simple mug (body + handle + highlight) centered in a square canvas."""
    body_w = product
    body_h = int(product * 0.72)
    x0 = (size - body_w) // 2
    y0 = (size - body_h) // 2 + size // 30
    x1, y1 = x0 + body_w, y0 + body_h
    rim = max(8, product // 18)
    draw.rounded_rectangle((x0, y0, x1, y1), radius=max(16, product // 16), fill=fill, outline=outline, width=3)
    # Handle on the right, detached from the body interior.
    hx0, hy0 = x1 - rim, y0 + body_h * 0.18
    hx1, hy1 = x1 + product // 4, y1 - body_h * 0.18
    draw.arc((hx0, hy0, hx1, hy1), start=270, end=90, fill=outline or fill, width=max(16, product // 14))
    # Rim and highlight so the shape is not a flat rectangle (helps fill/detail).
    draw.ellipse((x0 + rim, y0 - rim // 2, x1 - rim, y0 + rim * 2), outline=outline or (255, 220, 220), width=4)
    hx = x0 + body_w // 6
    hy = y0 + body_h // 5
    draw.ellipse((hx, hy, hx + body_w // 5, hy + body_h // 3), fill=(255, 170, 160))


def make_studio_photo(path: Path, *, size: int = 1600, product: int = 880, bg=(198, 198, 202)) -> Path:
    """Colored mug on a light-grey backdrop — fails Amazon white / fill checks."""
    image = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(image)
    _draw_mug(draw, size, product, fill=(196, 48, 52), outline=(120, 24, 28))
    image.save(path, format="JPEG", quality=92, subsampling=0)
    return path


def make_cutout_png(path: Path, *, size: int = 1600, product: int = 1400) -> Path:
    """Transparent-background mug large enough for a detail crop on a 2000 px canvas."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    _draw_mug(draw, size, product, fill=(196, 48, 52), outline=(120, 24, 28))
    image.save(path, format="PNG")
    return path


def _check_status(report: dict, check_id: str) -> str:
    return next(item["status"] for item in report["checks"] if item["id"] == check_id)


def test_check_then_fix_main_image(tmp_path: Path) -> None:
    source = make_studio_photo(tmp_path / "mug-raw.jpg")
    before = check_main_image(source, platform="amazon")
    assert before["status"] == "fail"
    assert _check_status(before, "background") == "fail"
    # Product is ~55% of the frame on a grey desk, so fill should not pass either.
    assert _check_status(before, "fill") in {"fail", "warn"}

    dest = tmp_path / "mug.MAIN.jpg"
    after = fix_main_image(source, dest, size=2000, target_fill=0.88)
    assert dest.is_file()
    assert after["output_path"] == str(dest.resolve())
    with Image.open(dest) as written:
        assert written.size == (2000, 2000)
        assert written.mode in {"RGB", "L"}

    # Re-run the public checker on the written file (same report is also returned).
    report = check_main_image(dest)
    assert report["status"] in {"pass", "warn"}
    assert _check_status(report, "background") != "fail"
    assert _check_status(report, "fill") == "pass"
    assert _check_status(report, "square") == "pass"
    assert _check_status(report, "size") == "pass"
    assert _check_status(report, "format") == "pass"
    assert _check_status(report, "edges") in {"pass", "warn"}


def test_render_listing_set_writes_valid_images(tmp_path: Path) -> None:
    pytest.importorskip("numpy")
    from amazon_listing_kit.studio.listing import render_listing_set

    cutout = make_cutout_png(tmp_path / "mug-cutout.png")
    out_dir = tmp_path / "set"
    result = render_listing_set(
        cutout,
        out_dir,
        product_name="Sunrise Mug",
        prefix="B0TESTMUG",
        facts={
            "headline": "A morning mug that smiles back",
            "sellingPoints": [
                {"title": "Hand-glazed ceramic", "detail": "Unique glaze on every mug", "icon": "sparkles"},
                {"title": "12 oz capacity", "detail": "Comfortable everyday size", "icon": "coffee"},
                {"title": "Dishwasher safe", "detail": "Everyday cleanup, no fuss", "icon": "droplet"},
            ],
            "dimensions": {
                "width": 4.7,
                "height": 3.3,
                "length": 3.5,
                "weight": 0.7,
                "unit": "in",
                "weightUnit": "lb",
            },
            "inBox": [
                {"label": "Ceramic mug", "quantity": 1},
                {"label": "Gift box", "quantity": 1},
            ],
            "comparison": {
                "rows": [
                    {"feature": "Hand-glazed finish", "ours": True, "others": False},
                    {"feature": "Dishwasher safe", "ours": True, "others": True},
                    {"feature": "Gift-ready box", "ours": True, "others": False},
                ]
            },
        },
    )

    expected = {
        "MAIN": "B0TESTMUG.MAIN.jpg",
        "PT01": "B0TESTMUG.PT01.jpg",  # infographic
        "PT03": "B0TESTMUG.PT03.jpg",  # dimensions
        "PT07": "B0TESTMUG.PT07.jpg",  # in_box
        "PT08": "B0TESTMUG.PT08.jpg",  # comparison
    }
    skipped = {item["code"]: item.get("reason") for item in result["skipped"]}
    missing = [code for code in expected if code not in result["files"]]
    assert not missing, f"missing slots {missing}; skipped={result['skipped']}"

    for code, filename in expected.items():
        path = Path(result["files"][code])
        assert path.name == filename
        assert path.is_file() and path.stat().st_size > 1000
        with Image.open(path) as image:
            assert image.format in {"JPEG", "PNG"}
            assert image.size == (2000, 2000)
            # File is a real, decodable raster — not an empty or truncated write.
            image.load()


def test_server_registers_four_tools() -> None:
    from amazon_listing_kit.server import mcp

    names = _tool_names(mcp)
    assert names == {
        "check_main_image",
        "fix_main_image",
        "inspect_and_cutout",
        "render_listing_set",
    }


def _tool_names(mcp) -> set[str]:
    # FastMCP versions expose tools slightly differently; try the stable public paths first.
    if hasattr(mcp, "list_tools"):
        listed = mcp.list_tools()
        if hasattr(listed, "__await__"):
            import asyncio

            listed = asyncio.run(listed)
        if listed:
            return {getattr(item, "name", item) for item in listed}

    manager = getattr(mcp, "_tool_manager", None) or getattr(mcp, "tool_manager", None)
    if manager is not None:
        tools = getattr(manager, "_tools", None) or getattr(manager, "tools", None) or {}
        if isinstance(tools, dict):
            return set(tools)
        return {getattr(item, "name", str(item)) for item in tools}

    raise AssertionError("Could not list tools from the FastMCP instance")


def test_studio_import_error_points_at_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Calling studio guards without numpy / onnxruntime mentions the [studio] extra."""
    import builtins
    import sys

    hidden = {"numpy", "onnxruntime"}
    real_import = builtins.__import__

    def blocked(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".", 1)[0]
        if root in hidden:
            raise ImportError(f"No module named {name!r}")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", blocked)
    for name in list(sys.modules):
        if name == "numpy" or name.startswith("numpy.") or name == "onnxruntime" or name.startswith("onnxruntime."):
            monkeypatch.setitem(sys.modules, name, None)  # type: ignore[arg-type]
            monkeypatch.delitem(sys.modules, name, raising=False)

    with pytest.raises(ImportError, match=r"amazon-listing-kit\[studio\]"):
        require_numpy()
    with pytest.raises(ImportError, match=r"amazon-listing-kit\[studio\]"):
        require_onnxruntime()
    assert "amazon-listing-kit[studio]" in STUDIO_INSTALL


def test_readme_showcase_main_passes_six_of_six() -> None:
    """The hero asset is the 2000×2000 master the README describes as 6 of 6."""
    path = Path(__file__).resolve().parents[1] / "docs" / "assets" / "showcase-main.jpg"
    report = check_main_image(path)
    assert report["size"] == [2000, 2000]
    assert report["status"] == "pass"
    assert report["passed"] == 6
    assert report["failed"] == 0
    assert report["warnings"] == 0
    assert report["score"] == "6 of 6 checks passed"
    for check_id in ("size", "square", "format", "background", "fill", "edges"):
        assert _check_status(report, check_id) == "pass"


def test_bundled_inter_has_named_weights() -> None:
    from amazon_listing_kit.studio.typography import font

    face = font("Bold", 48, "Sunrise Mug")
    # A real Inter Variable face, not the bitmap fallback.
    assert isinstance(face, ImageFont.FreeTypeFont)
    width = face.getlength("Sunrise Mug")
    assert width > 40
