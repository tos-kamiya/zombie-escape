"""TrueType text rendering with Pillow, laid out like SDL_ttf.

Metrics follow SDL_ttf (FreeType): ascent and height come from the font's
``hhea`` table scaled to the pixel size and rounded up, and each glyph
advances by its own rounded width. Text is drawn without anti-aliasing
when ``antialias`` is false, so pixel fonts stay crisp.
"""

from __future__ import annotations

import struct
from collections import OrderedDict
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .surface import Surface, rgba

DEFAULT_FONT = "assets/fonts/Silkscreen-Regular.ttf"
_RENDER_CACHE_SIZE = 512


def _default_font_path() -> str:
    return str(resources.files("zombie_escape").joinpath(DEFAULT_FONT))


@lru_cache(maxsize=16)
def _vertical_metrics(path: str) -> tuple[int, int, int, int]:
    """(unitsPerEm, ascender, descender, lineGap) from the head/hhea tables."""
    data = Path(path).read_bytes()
    count = struct.unpack(">H", data[4:6])[0]
    tables = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack(
            ">4sIII", data[12 + 16 * i : 28 + 16 * i]
        )
        tables[tag] = data[offset : offset + length]
    units_per_em = struct.unpack(">H", tables[b"head"][18:20])[0]
    ascender, descender, line_gap = struct.unpack(">hhh", tables[b"hhea"][4:10])
    return units_per_em, ascender, descender, line_gap


def _scaled_ceil(value: int, size: int, units_per_em: int) -> int:
    """FT_CEIL(FT_MulFix(value, y_scale)) in FreeType's fixed-point math."""
    y_scale = (size * 64 * 65536 + units_per_em // 2) // units_per_em
    magnitude = (abs(value) * y_scale + (1 << 15)) >> 16
    scaled = magnitude if value >= 0 else -magnitude
    return (scaled + 63) >> 6


class Font:
    """A font file at a pixel size."""

    def __init__(self, path: str | Path | None, size: int) -> None:
        self.path = str(path) if path else _default_font_path()
        self.size_px = max(1, int(size))
        try:
            self._font = ImageFont.truetype(self.path, self.size_px)
        except OSError as exc:
            raise FontError(f"cannot load font {self.path}: {exc}") from exc
        units, ascender, descender, gap = _vertical_metrics(self.path)
        self._ascent = _scaled_ceil(ascender, self.size_px, units)
        self._height = _scaled_ceil(ascender - descender, self.size_px, units)
        self._linesize = _scaled_ceil(ascender - descender + gap, self.size_px, units)
        self._advances: dict[str, int] = {}
        self._renders: OrderedDict[tuple[str, bool, Any, Any], Surface] = OrderedDict()

    # Metrics.

    def get_height(self) -> int:
        return self._height

    def get_linesize(self) -> int:
        return self._linesize

    def get_ascent(self) -> int:
        return self._ascent

    def get_descent(self) -> int:
        return self._ascent - self._height

    def _advance(self, char: str) -> int:
        width = self._advances.get(char)
        if width is None:
            width = round(self._font.getlength(char))
            self._advances[char] = width
        return width

    def size(self, text: str) -> tuple[int, int]:
        return sum(self._advance(c) for c in text), self._height

    # Rendering.

    def render(
        self, text: str, antialias: bool, color: Any, background: Any = None
    ) -> Surface:
        key = (
            text,
            bool(antialias),
            rgba(color),
            None if background is None else rgba(background),
        )
        cached = self._renders.get(key)
        if cached is not None:
            self._renders.move_to_end(key)
            return cached.copy()
        surface = self._render(text, bool(antialias), key[2], key[3])
        self._renders[key] = surface
        if len(self._renders) > _RENDER_CACHE_SIZE:
            self._renders.popitem(last=False)
        return surface.copy()

    def _render(
        self,
        text: str,
        antialias: bool,
        color: tuple[int, int, int, int],
        background: tuple[int, int, int, int] | None,
    ) -> Surface:
        width, height = self.size(text)
        width = max(width, 1 if text else 0)
        if background is None:
            image = Image.new("RGBA", (width, height), (*color[:3], 0))
        else:
            image = Image.new("RGB", (width, height), background[:3])
        if text:
            draw = ImageDraw.Draw(image)
            draw.fontmode = "L" if antialias else "1"
            ink = color if background is None else color[:3]
            x = 0
            for char in text:
                if not char.isspace():
                    draw.text(
                        (x, self._ascent), char, font=self._font, fill=ink, anchor="ls"
                    )
                x += self._advance(char)
        return Surface.from_image(image)


class FontError(RuntimeError):
    """A font could not be loaded or used."""


def init() -> None:
    """Fonts need no initialization; kept for symmetry with the screens."""
