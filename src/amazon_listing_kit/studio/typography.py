"""On-image typography: Inter + optional Noto Sans SC (OFL) and Lucide icons (ISC).

Source: commerce-backup/backend/app/listing/render/typography.py

Inter Variable is bundled under ``amazon_listing_kit/fonts/``. Noto Sans SC
(~18 MB) is downloaded into a user cache on first CJK use. If a Lucide font is
not bundled, icons fall back to simple Unicode glyphs.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from pathlib import Path

from PIL import ImageDraw, ImageFont

_PACKAGE_FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
_FILES = {"latin": "Inter.ttf", "cjk": "NotoSansSC.ttf"}
_CJK_RANGES = "\u2e80-\u2fdf\u3000-\u303f\u3040-\u30ff\u3100-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef"
_CJK = re.compile(f"[{_CJK_RANGES}]")
_CLOSING = set("，。、！？：；）」』》〉】〕…—,.!?:;)%”’")
_OPENING = set("（「『《〈【〔“‘(")
_title_font: ContextVar[str | None] = ContextVar("listing_title_font", default=None)
_body_font: ContextVar[str | None] = ContextVar("listing_body_font", default=None)
_family: ContextVar[str] = ContextVar("listing_text_family", default="latin")

# Official Noto Sans SC variable font (SIL OFL 1.1), used only when CJK text appears.
_NOTO_URL = (
    "https://github.com/notofonts/noto-cjk/raw/main/Sans/Variable/TTF/Subset/NotoSansSC-VF.ttf"
)

# Used only when lucide.ttf is absent. Every character is in the bundled Inter
# font. Inter paints a missing codepoint as a black "NO GLYPH" .notdef box, and
# these dingbats are not in Inter: ✕ U+2715, ⚡ U+26A1, ▣ U+25A3, ☑ U+2611.
# ✓ U+2713 and ✗ U+2717 are Inter's check / ballot-x pair (same width and alignment).
_UNICODE_ICONS = {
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


def font_dir() -> Path:
    override = os.environ.get("AMAZON_LISTING_KIT_FONT_DIR")
    return Path(override) if override else _PACKAGE_FONT_DIR


def cache_dir() -> Path:
    override = os.environ.get("AMAZON_LISTING_KIT_CACHE_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "amazon-listing-kit"


def family_for(language: str | None) -> str:
    return "cjk" if (language or "").lower().startswith(("zh", "ja")) else "latin"


@contextmanager
def text_language(
    language: str | None, *, title_font: str | None = None, body_font: str | None = None
) -> Iterator[None]:
    token = _family.set(family_for(language))
    title_token = _title_font.set(title_font)
    body_token = _body_font.set(body_font)
    try:
        yield
    finally:
        _family.reset(token)
        _title_font.reset(title_token)
        _body_font.reset(body_token)


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text))


def _cjk_path() -> Path:
    bundled = font_dir() / _FILES["cjk"]
    if bundled.is_file():
        return bundled
    dest = cache_dir() / "fonts" / _FILES["cjk"]
    if dest.is_file() and dest.stat().st_size > 1_000_000:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    try:
        urllib.request.urlretrieve(_NOTO_URL, tmp)
        tmp.replace(dest)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise FileNotFoundError(
            "Noto Sans SC is required for Chinese/Japanese text. "
            f"Download the OFL font and place it at {bundled} or {dest}. ({exc})"
        ) from exc
    return dest


def _font_path(family: str) -> Path:
    if family == "cjk":
        return _cjk_path()
    path = font_dir() / _FILES["latin"]
    if not path.is_file():
        raise FileNotFoundError(f"Bundled Inter font is missing: {path}")
    return path


@cache
def _load(family: str, weight: str, size: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(_font_path(family)), size)
    try:
        face.set_variation_by_name(weight)
    except (OSError, ValueError, AttributeError):
        # Some builds expose variation names as bytes.
        try:
            face.set_variation_by_name(weight.encode())  # type: ignore[arg-type]
        except Exception:
            pass
    return face


def font(weight: str, size: int, text: str = "") -> ImageFont.FreeTypeFont:
    family = "cjk" if _family.get() == "cjk" or (text and has_cjk(text)) else "latin"
    selected = _title_font.get() if weight in {"Bold", "ExtraBold", "SemiBold"} else _body_font.get()
    if selected == "NOTO_SANS_SC":
        family = "cjk"
    return _load(family, weight, size)


@cache
def icon_font(size: int) -> ImageFont.FreeTypeFont:
    lucide = font_dir() / "lucide.ttf"
    if lucide.is_file():
        return ImageFont.truetype(str(lucide), size)
    return font("Bold", size)


@cache
def icon_codes() -> dict[str, int]:
    path = font_dir() / "icons.json"
    if path.is_file():
        return json.loads(path.read_text())
    return {}


def _mask_matches(found: object, missing: object) -> bool:
    return found.size == missing.size and bytes(found) == bytes(missing)  # type: ignore[attr-defined]


@cache
def _inter_glyph_supported(codepoint: int) -> bool:
    """False when Inter draws this codepoint as the .notdef box."""
    face = _load("latin", "Regular", 72)
    found = face.getmask(chr(codepoint), mode="L")
    missing = face.getmask("\uffff", mode="L")
    return not _mask_matches(found, missing)


def _unicode_icon(name: str | None, fallback: str) -> str:
    """Pick a fallback glyph Inter can draw. Never substitute a check for a cross."""
    glyph = _UNICODE_ICONS.get(name or "") or _UNICODE_ICONS.get(fallback, "•")
    if len(glyph) == 1 and _inter_glyph_supported(ord(glyph)):
        return glyph
    # A cross that is missing from the face must stay a cross (×, then Latin x).
    if (name or fallback) in {"circle-x", "x"}:
        for candidate in ("✗", "×", "x"):
            if _inter_glyph_supported(ord(candidate)):
                return candidate
    fallback_glyph = _UNICODE_ICONS.get(fallback, "•")
    if len(fallback_glyph) == 1 and _inter_glyph_supported(ord(fallback_glyph)):
        return fallback_glyph
    if _inter_glyph_supported(ord("•")):
        return "•"
    return "+"


def icon_char(name: str | None, fallback: str = "circle-check") -> str:
    codes = icon_codes()
    lucide = font_dir() / "lucide.ttf"
    if lucide.is_file() and codes:
        return chr(codes.get(name or "", codes.get(fallback, next(iter(codes.values())))))
    return _unicode_icon(name, fallback)


def text_width(text: str, face: ImageFont.FreeTypeFont) -> float:
    return face.getlength(text)


def _cjk_tokens(paragraph: str) -> list[str]:
    tokens: list[str] = []
    pending_open = ""
    for chunk in re.findall(f"[{_CJK_RANGES}]|[^\\s{_CJK_RANGES}]+|\\s+", paragraph):
        if chunk.isspace():
            tokens.append(" ")
            continue
        if chunk in _CLOSING and tokens and tokens[-1] != " ":
            tokens[-1] += chunk
            continue
        if chunk in _OPENING:
            pending_open += chunk
            continue
        tokens.append(pending_open + chunk)
        pending_open = ""
    if pending_open:
        tokens.append(pending_open)
    return tokens


def _wrap_cjk(paragraph: str, face: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    lines: list[str] = []
    current = ""
    for token in _cjk_tokens(paragraph):
        if token == " ":
            if current and not current.endswith(" "):
                current += " "
            continue
        candidate = current + token
        if face.getlength(candidate.rstrip()) <= max_width or not current.strip():
            current = candidate
            continue
        lines.append(current.rstrip())
        current = token
    lines.append(current.rstrip())
    return lines


def wrap(text: str, face: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    if has_cjk(text):
        lines = [line for paragraph in text.splitlines() or [""] for line in _wrap_cjk(paragraph, face, max_width)]
        return [line for line in lines if line] or [""]
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if face.getlength(candidate) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
            if face.getlength(word) <= max_width:
                current = word
                continue
            chunk = ""
            for char in word:
                if face.getlength(chunk + char) > max_width and chunk:
                    lines.append(chunk)
                    chunk = char
                else:
                    chunk += char
            current = chunk
        lines.append(current)
    return [line for line in lines if line] or [""]


def fit(
    text: str,
    weight: str,
    *,
    max_width: float,
    max_lines: int,
    start: int,
    minimum: int,
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    size = start
    while True:
        face = font(weight, size, text)
        lines = wrap(text, face, max_width)
        if len(lines) <= max_lines or size <= minimum:
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1] = _ellipsize(lines[-1], face, max_width)
            return face, lines
        size = max(minimum, round(size * 0.92))


def _ellipsize(line: str, face: ImageFont.FreeTypeFont, max_width: float) -> str:
    while line and face.getlength(line + "…") > max_width:
        line = line[:-1].rstrip()
    return f"{line}…"


def line_height(face: ImageFont.FreeTypeFont, ratio: float = 1.18) -> int:
    ascent, descent = face.getmetrics()
    return round((ascent + descent) * ratio)


def draw_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    face: ImageFont.FreeTypeFont,
    origin: tuple[float, float],
    fill: tuple[int, int, int] | str,
    *,
    ratio: float = 1.18,
    align: str = "left",
    width: float | None = None,
) -> float:
    x, y = origin
    step = line_height(face, ratio)
    for line in lines:
        dx = 0.0
        if align == "center" and width is not None:
            dx = (width - face.getlength(line)) / 2
        elif align == "right" and width is not None:
            dx = width - face.getlength(line)
        draw.text((x + dx, y), line, font=face, fill=fill)
        y += step
    return y
