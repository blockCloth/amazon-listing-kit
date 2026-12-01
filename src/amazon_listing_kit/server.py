"""MCP server: Amazon main-image check/fix plus programmatic listing-set rendering."""

from __future__ import annotations

from pathlib import Path

from fastmcp import FastMCP

from amazon_listing_kit import __version__
from amazon_listing_kit.check import check_main_image as _check
from amazon_listing_kit.fix import fix_main_image as _fix

mcp = FastMCP(
    "amazon-listing-kit",
    instructions=(
        "Check and fix Amazon main images (pure white RGB 255, 85% fill, 2000×2000) "
        "and render a programmatic listing set (main, infographic, dimensions, detail, "
        "angle, in-box, comparison) without a generative-model API key. "
        "Cutout and listing-set tools need the [studio] extra."
    ),
)


@mcp.tool()
def check_main_image(image_path: str, platform: str = "amazon") -> dict:
    """Check a product photo against Amazon main-image rules.

    Measures six things: longest side (1,000 px min, 2,000 recommended), square
    ratio, file format and 10 MB limit, pure white RGB 255, 255, 255 background,
    85% product fill, and whether the product is cropped at the edge. The photo
    is read from disk only; nothing is uploaded. Other platforms still get the
    Amazon report plus a short note, because those marketplaces are more relaxed.
    """
    return _check(image_path, platform=platform)


@mcp.tool()
def fix_main_image(
    image_path: str,
    output_path: str,
    size: int = 2000,
    target_fill: float = 0.88,
) -> dict:
    """Replace the backdrop with pure white, reframe the product, and re-check.

    Writes a square JPEG (default 2000×2000) with the product filling about 88%
    of the frame on RGB 255, 255, 255, then returns a fresh compliance report
    for the written file. Works on light-grey or off-white backdrops; busy
    scenes may still need a manual cutout.
    """
    return _fix(image_path, output_path, size=size, target_fill=target_fill)


@mcp.tool()
def inspect_and_cutout(
    image_path: str,
    output_path: str | None = None,
    model: str = "isnet",
) -> dict:
    """Inspect a source photo and write an RGBA cutout using a local ONNX model.

    Requires the studio extra: pip install 'amazon-listing-kit[studio]'.
    `model` is isnet (default, Apache-2.0, ~180 MB, downloaded on first use),
    birefnet (MIT, ~220 MB), or fused (both). The inspection flags low
    resolution, blur, a product cut off at the edge, or a product that is too
    small in the frame. The cutout is written as a transparent PNG.
    """
    from amazon_listing_kit.studio.listing import inspect_and_cutout as _cutout

    return _cutout(image_path, output_path=output_path, model=model)


@mcp.tool()
def render_listing_set(
    cutout_path: str,
    output_dir: str,
    product_name: str,
    prefix: str = "ASIN",
    slots: list[str] | None = None,
    facts: dict | None = None,
    platform: str = "amazon",
) -> dict:
    """Render a marketplace listing set from one product cutout. No LLM API key.

    Requires the studio extra: pip install 'amazon-listing-kit[studio]'.
    By default renders Amazon slots MAIN, PT01 (infographic), PT03 (dimensions),
    PT04 (detail), PT05 (angle), PT07 (in-box) and PT08 (comparison), named
    `{prefix}.{code}.jpg`. Lifestyle slots are skipped — they need a generative
    model. Pass `facts` with sellingPoints, dimensions, inBox and comparison
    rows; slots that are missing copy are skipped rather than invented.
    `platform` may be amazon, shopify, etsy or ebay.
    """
    from amazon_listing_kit.studio.listing import render_listing_set as _render

    return _render(
        cutout_path,
        output_dir,
        product_name,
        prefix=prefix,
        slots=slots,
        facts=facts,
        platform=platform,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
