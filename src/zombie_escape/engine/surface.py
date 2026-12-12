"""Software surfaces backed by Pillow images.

A surface is either opaque (``RGB``) or has per-pixel alpha (``RGBA``,
created with :data:`SRCALPHA`). Blitting an alpha surface blends it over the
destination; drawing and filling write pixels, alpha included, without
blending. ``set_alpha`` adds a constant opacity used when the surface is
blitted.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw

from .rect import Rect, RectLike

SRCALPHA = 0x00010000

BLEND_RGB_ADD = 0x1
BLEND_RGB_MULT = 0x3
BLEND_RGBA_ADD = 0x6
BLEND_RGBA_MULT = 0x8
BLEND_RGBA_MIN = 0x9
BLEND_RGBA_MAX = 0x10
BLEND_PREMULTIPLIED = 0x11

ColorLike = Sequence[int]


class Color(tuple):
    """An RGBA tuple that also reads as ``.r``, ``.g``, ``.b`` and ``.a``."""

    __slots__ = ()

    def __new__(cls, *values: Any) -> Color:  # noqa: PYI034 (3.10 lacks Self)
        return super().__new__(cls, rgba(values[0] if len(values) == 1 else values))

    r = property(lambda self: self[0])
    g = property(lambda self: self[1])
    b = property(lambda self: self[2])
    a = property(lambda self: self[3])


def rgba(color: Any) -> tuple[int, int, int, int]:
    """Normalize a color (3/4-sequence, 0xRRGGBB int or name) to RGBA."""
    if isinstance(color, str):
        return rgba(ImageColor.getrgb(color))
    if isinstance(color, int):
        return (color >> 16) & 255, (color >> 8) & 255, color & 255, 255
    if len(color) == 4:
        r, g, b, a = color
        return int(r), int(g), int(b), int(a)
    r, g, b = color
    return int(r), int(g), int(b), 255


class Surface:
    """A 2D image to draw on and blit from."""

    __slots__ = ("_alpha", "_cache", "_clip", "_draw", "_img", "_version")

    def __init__(self, size: Sequence[float], flags: int = 0, *_: Any) -> None:
        width, height = max(0, int(size[0])), max(0, int(size[1]))
        if flags & SRCALPHA:
            image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        else:
            image = Image.new("RGB", (width, height), (0, 0, 0))
        self._set_image(image)
        self._alpha: int | None = None

    @classmethod
    def from_image(cls, image: Image.Image) -> Surface:
        """Wrap a Pillow image (converted to RGB or RGBA)."""
        if image.mode not in ("RGB", "RGBA"):
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
        surface = cls.__new__(cls)
        surface._set_image(image)
        surface._alpha = None
        return surface

    def _set_image(self, image: Image.Image) -> None:
        self._img = image
        self._clip: Rect | None = None
        self._draw: ImageDraw.ImageDraw | None = None
        self._version = 0
        self._cache: dict[Any, Any] = {}

    def _touch(self) -> None:
        """Note a pixel change (invalidates derived values)."""
        self._version += 1
        if self._cache:
            self._cache.clear()

    @property
    def version(self) -> int:
        """A counter that changes whenever the pixels change (for caches)."""
        return self._version

    @property
    def image(self) -> Image.Image:
        """The backing Pillow image. Call :meth:`_touch` after writing to it."""
        return self._img

    def replace_image(self, image: Image.Image) -> None:
        """Swap in new pixels of the same mode (after array edits)."""
        self._img = image
        self._draw = None
        self._touch()

    def draw_context(self) -> ImageDraw.ImageDraw:
        if self._draw is None:
            self._draw = ImageDraw.Draw(self._img)
            self._draw.fontmode = "1"
        return self._draw

    # Size and geometry.

    @property
    def has_alpha(self) -> bool:
        return self._img.mode == "RGBA"

    def get_size(self) -> tuple[int, int]:
        return self._img.size

    def get_width(self) -> int:
        return self._img.width

    def get_height(self) -> int:
        return self._img.height

    def get_rect(self, **attrs: Any) -> Rect:
        rect = Rect(0, 0, self._img.width, self._img.height)
        for name, value in attrs.items():
            setattr(rect, name, value)
        return rect

    def get_flags(self) -> int:
        return SRCALPHA if self.has_alpha else 0

    def __repr__(self) -> str:
        return f"<Surface({self._img.width}x{self._img.height} {self._img.mode})>"

    # Copies and conversions.

    def copy(self) -> Surface:
        surface = Surface.from_image(self._img.copy())
        surface._alpha = self._alpha
        return surface

    def convert(self) -> Surface:
        """An opaque copy (per-pixel alpha dropped)."""
        image = self._img.convert("RGB") if self.has_alpha else self._img.copy()
        surface = Surface.from_image(image)
        surface._alpha = self._alpha
        return surface

    def convert_alpha(self) -> Surface:
        image = self._img.copy() if self.has_alpha else self._img.convert("RGBA")
        surface = Surface.from_image(image)
        surface._alpha = self._alpha
        return surface

    def premul_alpha(self) -> Surface:
        """A copy with colors multiplied by their alpha."""
        if not self.has_alpha:
            return self.copy()
        data = np.asarray(self._img, dtype=np.uint16)
        out = data.copy()
        out[..., :3] = (data[..., :3] * data[..., 3:4] + 127) // 255
        surface = Surface.from_image(Image.fromarray(out.astype(np.uint8), "RGBA"))
        surface._alpha = self._alpha
        return surface

    def subsurface(self, rect: RectLike) -> Surface:
        """A copy of an area (unlike pygame, it does not share pixels)."""
        area = Rect(rect)
        if not self.get_rect().contains(area) and (area.w or area.h):
            raise ValueError("subsurface rectangle outside surface area")
        surface = Surface.from_image(
            self._img.crop((area.x, area.y, area.right, area.bottom))
        )
        surface._alpha = self._alpha
        return surface

    # Clipping (honored by blit and fill; draw functions ignore it).

    def set_clip(self, rect: RectLike | None) -> None:
        self._clip = None if rect is None else Rect(rect).clip(self.get_rect())

    def get_clip(self) -> Rect:
        return self.get_rect() if self._clip is None else self._clip.copy()

    def _bounds(self) -> Rect:
        return self.get_rect() if self._clip is None else self._clip

    # Surface opacity.

    def set_alpha(self, value: float | None, *_: Any) -> None:
        self._alpha = None if value is None else max(0, min(255, int(value)))

    def get_alpha(self) -> int | None:
        if self._alpha is not None:
            return self._alpha
        return 255 if self.has_alpha else None

    # Pixels.

    def get_at(self, pos: Sequence[float]) -> Color:
        x, y = int(pos[0]), int(pos[1])
        if not (0 <= x < self._img.width and 0 <= y < self._img.height):
            raise IndexError("pixel index out of range")
        return Color(self._img.getpixel((x, y)))

    def set_at(self, pos: Sequence[float], color: Any) -> None:
        x, y = int(pos[0]), int(pos[1])
        if 0 <= x < self._img.width and 0 <= y < self._img.height:
            self._img.putpixel((x, y), self.map_color(color))
            self._touch()

    def map_color(self, color: Any) -> tuple[int, ...]:
        """The color as stored in this surface's mode."""
        value = rgba(color)
        return value if self.has_alpha else value[:3]

    def get_bounding_rect(self, min_alpha: int = 1) -> Rect:
        if not self.has_alpha:
            return self.get_rect()
        alpha = self._img.getchannel("A")
        if min_alpha > 1:
            alpha = alpha.point(lambda a: 255 if a >= min_alpha else 0)
        box = alpha.getbbox()
        if box is None:
            return Rect(0, 0, 0, 0)
        return Rect(box[0], box[1], box[2] - box[0], box[3] - box[1])

    def average_color(
        self, rect: RectLike | None = None, *, consider_alpha: bool = False
    ) -> Color:
        key = ("avg", None if rect is None else tuple(Rect(rect)), consider_alpha)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        image = self._img
        if rect is not None:
            area = Rect(rect).clip(self.get_rect())
            image = image.crop((area.x, area.y, area.right, area.bottom))
        pixels = np.asarray(image.convert("RGBA"), dtype=np.float64).reshape(-1, 4)
        result: tuple[int, ...]
        if len(pixels) == 0:
            result = (0, 0, 0, 0)
        elif consider_alpha and self.has_alpha:
            weights = pixels[:, 3]
            total = weights.sum()
            if total <= 0:
                result = (0, 0, 0, 0)
            else:
                rgb = (pixels[:, :3] * weights[:, None]).sum(axis=0) / total
                result = (*(int(c) for c in rgb), int(pixels[:, 3].mean()))
        else:
            result = tuple(int(c) for c in pixels.mean(axis=0))  # type: ignore[assignment]
        result = Color(result)
        self._cache[key] = result
        return result

    # Filling.

    def fill(
        self, color: Any, rect: RectLike | None = None, special_flags: int = 0
    ) -> Rect:
        bounds = self._bounds()
        area = bounds.copy() if rect is None else Rect(rect).clip(bounds)
        if area.w <= 0 or area.h <= 0:
            return Rect(area.x, area.y, 0, 0)
        box = (area.x, area.y, area.right, area.bottom)
        if special_flags:
            source = Image.new("RGBA", (area.w, area.h), rgba(color))
            self._blend(source, area.x, area.y, special_flags)
        else:
            self._img.paste(self.map_color(color), box)
            self._touch()
        return area

    # Blitting.

    def blit(
        self,
        source: Surface,
        dest: Any = (0, 0),
        area: RectLike | None = None,
        special_flags: int = 0,
    ) -> Rect:
        if isinstance(dest, Rect):
            dx, dy = dest.x, dest.y
        elif len(dest) == 4:
            dx, dy = int(dest[0]), int(dest[1])
        else:
            dx, dy = int(dest[0]), int(dest[1])
        src = source._img
        sw, sh = src.size
        sx = sy = 0
        if area is not None:
            clip = Rect(area).clip((0, 0, sw, sh))
            sx, sy, sw, sh = clip.x, clip.y, clip.w, clip.h
        # Clip against the destination (or its clip rectangle).
        if self._clip is None:
            left, top = 0, 0
            right, bottom = self._img.size
        else:
            left, top = self._clip.x, self._clip.y
            right, bottom = self._clip.right, self._clip.bottom
        if dx < left:
            sx += left - dx
            sw -= left - dx
            dx = left
        if dy < top:
            sy += top - dy
            sh -= top - dy
            dy = top
        sw = min(sw, right - dx)
        sh = min(sh, bottom - dy)
        if sw <= 0 or sh <= 0:
            return Rect(dx, dy, 0, 0)
        whole = sx == 0 and sy == 0 and (sw, sh) == src.size
        piece = src if whole else src.crop((sx, sy, sx + sw, sy + sh))
        if special_flags:
            self._blend(piece, dx, dy, special_flags)
        else:
            self._composite(piece, dx, dy, source._alpha)
        return Rect(dx, dy, sw, sh)

    def blits(
        self, sequence: Iterable[Sequence[Any]], doreturn: bool = True
    ) -> list[Rect] | None:
        rects = [self.blit(*item) for item in sequence]
        return rects if doreturn else None

    def fblits(self, sequence: Iterable[Sequence[Any]], special_flags: int = 0) -> None:
        for source, dest in sequence:
            self.blit(source, dest, special_flags=special_flags)

    def _composite(
        self, piece: Image.Image, dx: int, dy: int, alpha: int | None
    ) -> None:
        target = self._img
        if alpha is not None and alpha < 255:
            if alpha <= 0:
                return
            if piece.mode == "RGBA":
                band = piece.getchannel("A").point(lambda a: a * alpha // 255)
                piece = piece.copy()
                piece.putalpha(band)
            else:
                piece = piece.convert("RGBA")
                piece.putalpha(alpha)
        if piece.mode == "RGB":
            target.paste(piece, (dx, dy))
        elif target.mode == "RGBA":
            target.alpha_composite(piece, (dx, dy))
        else:
            target.paste(piece, (dx, dy), piece)
        self._touch()

    def _blend(self, piece: Image.Image, dx: int, dy: int, flags: int) -> None:
        target = self._img
        box = (dx, dy, dx + piece.width, dy + piece.height)
        if (
            target.mode == "RGB"
            and piece.mode == "RGB"
            and box == (0, 0, *target.size)
            and flags in _CHANNEL_OPS
        ):
            # Whole-surface blend: no need to crop out and paste back.
            self.replace_image(_CHANNEL_OPS[flags](target, piece))
            return
        region = target.crop(box)
        if flags == BLEND_PREMULTIPLIED:
            src_px = np.asarray(piece.convert("RGBA"), dtype=np.uint16)
            dst_px = np.asarray(region.convert("RGBA"), dtype=np.uint16)
            inverse = 255 - src_px[..., 3:4]
            out = src_px + (dst_px * inverse + 127) // 255
            result = Image.fromarray(np.minimum(out, 255).astype(np.uint8), "RGBA")
            target.paste(result.convert(target.mode), box)
            self._touch()
            return
        rgba_op = flags in (
            BLEND_RGBA_ADD,
            BLEND_RGBA_MULT,
            BLEND_RGBA_MIN,
            BLEND_RGBA_MAX,
        )
        if rgba_op and target.mode == "RGBA":
            src = piece if piece.mode == "RGBA" else piece.convert("RGBA")
            result = _CHANNEL_OPS[flags](region, src)
        else:
            src = piece.convert("RGB") if piece.mode != "RGB" else piece
            rgb = region.convert("RGB") if region.mode != "RGB" else region
            result = _CHANNEL_OPS[flags](rgb, src)
            if target.mode == "RGBA":
                result.putalpha(region.getchannel("A"))
        target.paste(result, box)
        self._touch()


_CHANNEL_OPS = {
    BLEND_RGB_ADD: ImageChops.add,
    BLEND_RGBA_ADD: ImageChops.add,
    BLEND_RGB_MULT: ImageChops.multiply,
    BLEND_RGBA_MULT: ImageChops.multiply,
    BLEND_RGBA_MIN: ImageChops.darker,
    BLEND_RGBA_MAX: ImageChops.lighter,
}
