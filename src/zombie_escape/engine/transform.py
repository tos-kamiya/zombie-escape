"""Scaling, rotation and color transforms of surfaces (new surfaces)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from PIL import Image

from .rect import RectLike
from .surface import Surface


def _size(size: Sequence[float]) -> tuple[int, int]:
    return max(0, int(size[0])), max(0, int(size[1]))


def _like(source: Surface, image: Image.Image) -> Surface:
    result = Surface.from_image(image)
    result.set_alpha(source._alpha)
    return result


def scale(surface: Surface, size: Sequence[float], *_: Any) -> Surface:
    """Nearest-neighbor resize (keeps hard pixel edges)."""
    image = surface.image
    target = _size(size)
    if target == image.size:
        return surface.copy()
    return _like(surface, image.resize(target, Image.Resampling.NEAREST))


def smoothscale(surface: Surface, size: Sequence[float], *_: Any) -> Surface:
    """Filtered resize: area-averaging down, bilinear up."""
    image = surface.image
    target = _size(size)
    if target == image.size:
        return surface.copy()
    if target[0] == 0 or target[1] == 0:
        return _like(surface, Image.new(image.mode, target))
    return _like(surface, image.resize(target, Image.Resampling.BILINEAR))


def scale_by(surface: Surface, factor: float | Sequence[float]) -> Surface:
    fx, fy = (factor, factor) if isinstance(factor, (int, float)) else factor
    w, h = surface.get_size()
    return scale(surface, (w * fx, h * fy))


def smoothscale_by(surface: Surface, factor: float | Sequence[float]) -> Surface:
    fx, fy = (factor, factor) if isinstance(factor, (int, float)) else factor
    w, h = surface.get_size()
    return smoothscale(surface, (w * fx, h * fy))


def _rotated_size(width: int, height: int, angle: float) -> tuple[int, int]:
    """pygame's output size: the truncated bounds of the rotated corners."""
    radians = angle * 0.01745329251994329
    sin_a, cos_a = math.sin(radians), math.cos(radians)
    cx, cy, sx, sy = cos_a * width, cos_a * height, sin_a * width, sin_a * height
    return int(max(abs(cx + sy), abs(cx - sy))), int(max(abs(sx + cy), abs(sx - cy)))


def rotate(surface: Surface, angle: float) -> Surface:
    """Rotate counterclockwise by degrees, unfiltered, enlarging as needed."""
    image = surface.image
    quarter = angle % 360
    if quarter in (0, 90, 180, 270):
        if quarter == 0:
            return surface.copy()
        method = {
            90: Image.Transpose.ROTATE_90,
            180: Image.Transpose.ROTATE_180,
            270: Image.Transpose.ROTATE_270,
        }[int(quarter)]
        return _like(surface, image.transpose(method))
    if image.mode == "RGBA":
        fill: Any = (0, 0, 0, 0)
    else:
        # Opaque surfaces are padded with their top-left color, as in pygame.
        fill = image.getpixel((0, 0)) if image.width and image.height else (0, 0, 0)
    width, height = image.size
    new_width, new_height = _rotated_size(width, height, angle)
    radians = math.radians(angle)
    cos_a, sin_a = math.cos(radians), math.sin(radians)
    # Map each output pixel back into the source, about both centers.
    out_cx, out_cy = new_width / 2, new_height / 2 + 0.5
    coeffs = (
        cos_a,
        -sin_a,
        width / 2 - cos_a * out_cx + sin_a * out_cy,
        sin_a,
        cos_a,
        height / 2 - sin_a * out_cx - cos_a * out_cy,
    )
    rotated = image.transform(
        (new_width, new_height),
        Image.Transform.AFFINE,
        coeffs,
        Image.Resampling.NEAREST,
        fillcolor=fill,
    )
    return _like(surface, rotated)


def rotozoom(surface: Surface, angle: float, scale_factor: float) -> Surface:
    """Filtered rotate and scale; the result always has alpha."""
    image = surface.image.convert("RGBA")
    if scale_factor != 1:
        w = max(1, round(image.width * scale_factor))
        h = max(1, round(image.height * scale_factor))
        image = image.resize((w, h), Image.Resampling.BILINEAR)
    if angle % 360:
        image = image.rotate(angle, resample=Image.Resampling.BILINEAR, expand=True)
    return Surface.from_image(image)


def flip(surface: Surface, flip_x: bool, flip_y: bool) -> Surface:
    image = surface.image
    if flip_x:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if flip_y:
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return _like(surface, image if image is not surface.image else image.copy())


def grayscale(surface: Surface) -> Surface:
    """Luminance (0.299 R + 0.587 G + 0.114 B), alpha kept."""
    image = surface.image
    gray = image.convert("L")
    if image.mode == "RGBA":
        result = Image.merge("RGBA", (gray, gray, gray, image.getchannel("A")))
    else:
        result = Image.merge("RGB", (gray, gray, gray))
    return _like(surface, result)


def average_color(
    surface: Surface, rect: RectLike | None = None, consider_alpha: bool = False
) -> tuple[int, int, int, int]:
    return surface.average_color(rect, consider_alpha=consider_alpha)
