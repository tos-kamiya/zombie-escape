"""One namespace for drawing: ``from ..engine import gfx`` then ``gfx.draw``.

Mirrors the subset of pygame's API the game used, so call sites read the
same: ``gfx.Surface``, ``gfx.Rect``, ``gfx.draw``, ``gfx.transform``,
``gfx.font``, ``gfx.image``, ``gfx.surfarray`` and ``gfx.mask``.
"""

from __future__ import annotations

from . import draw, font, image, mask, surfarray, transform
from .font import FontError
from .rect import Rect
from .surface import (
    BLEND_PREMULTIPLIED,
    BLEND_RGB_ADD,
    BLEND_RGB_MULT,
    BLEND_RGBA_ADD,
    BLEND_RGBA_MAX,
    BLEND_RGBA_MIN,
    BLEND_RGBA_MULT,
    SRCALPHA,
    Color,
    Surface,
)

# Errors raised while loading or rendering text and images.
error = (FontError, OSError, ValueError)

__all__ = [
    "BLEND_PREMULTIPLIED",
    "BLEND_RGBA_ADD",
    "BLEND_RGBA_MAX",
    "BLEND_RGBA_MIN",
    "BLEND_RGBA_MULT",
    "BLEND_RGB_ADD",
    "BLEND_RGB_MULT",
    "SRCALPHA",
    "Color",
    "Rect",
    "Surface",
    "draw",
    "error",
    "font",
    "image",
    "mask",
    "surfarray",
    "transform",
]
