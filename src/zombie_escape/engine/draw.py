"""Drawing primitives on :class:`~.surface.Surface` (no blending).

Pixels are written with the given color, alpha included, as pygame.draw
does. Coordinates follow pygame: a rect covers ``[x, x+w) x [y, y+h)`` and
a circle of radius r is 2r pixels across. Unlike pygame, the functions
return None rather than the changed area: computing it was a measurable
part of the frame time and nothing used it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import lru_cache
from itertools import pairwise
from typing import Any

import numpy as np
from PIL import Image

from .rect import Rect, RectLike
from .surface import Surface

Point = Sequence[float]


def _core(surface: Surface) -> Any:
    """Pillow's C drawing object for the surface (skips ImageDraw's checks)."""
    return surface.draw_context().draw


def rect(
    surface: Surface,
    color: Any,
    rect: RectLike,
    width: int = 0,
    border_radius: int = 0,
    *_: Any,
    **__: Any,
) -> None:
    area = Rect(rect)
    area.normalize()
    if area.w <= 0 or area.h <= 0 or width < 0:
        return
    box = (area.x, area.y, area.right - 1, area.bottom - 1)
    ink = surface.map_color(color)
    draw = surface.draw_context()
    radius = min(int(border_radius), area.w // 2, area.h // 2)
    if width == 0:
        if radius > 0:
            draw.rounded_rectangle(box, radius=radius, fill=ink)
        else:
            draw.rectangle(box, fill=ink)
    elif radius > 0:
        draw.rounded_rectangle(box, radius=radius, outline=ink, width=int(width))
    else:
        draw.rectangle(box, outline=ink, width=int(width))
    surface._touch()


def _line(core: Any, ink: int, x0: int, y0: int, x1: int, y1: int, width: int) -> None:
    """A pygame-style line: 1px Bresenham, thickened by parallel copies."""
    # Pillow walks the line from the far end; passing the points reversed
    # reproduces pygame's choice on ties.
    if width <= 1:
        core.draw_lines(((x1, y1), (x0, y0)), ink, 1)
        return
    half = width // 2
    first = -half + (1 - width % 2)
    if abs(x1 - x0) <= abs(y1 - y0):
        for k in range(first, half + 1):
            core.draw_lines(((x1 + k, y1), (x0 + k, y0)), ink, 1)
    else:
        for k in range(first, half + 1):
            core.draw_lines(((x1, y1 + k), (x0, y0 + k)), ink, 1)


def line(
    surface: Surface, color: Any, start_pos: Point, end_pos: Point, width: int = 1
) -> None:
    x0, y0 = int(start_pos[0]), int(start_pos[1])
    x1, y1 = int(end_pos[0]), int(end_pos[1])
    width = int(width)
    if width < 1:
        return
    core = _core(surface)
    _line(core, core.draw_ink(surface.map_color(color)), x0, y0, x1, y1, width)
    surface._touch()


def lines(
    surface: Surface, color: Any, closed: bool, points: Sequence[Point], width: int = 1
) -> None:
    pts = [(int(p[0]), int(p[1])) for p in points]
    if len(pts) < 2:
        raise ValueError("points argument must contain 2 or more points")
    if width < 1:
        return
    if closed and len(pts) > 2:
        pts.append(pts[0])
    core = _core(surface)
    ink = core.draw_ink(surface.map_color(color))
    for (x0, y0), (x1, y1) in pairwise(pts):
        _line(core, ink, x0, y0, x1, y1, int(width))
    surface._touch()


def polygon(
    surface: Surface, color: Any, points: Sequence[Point], width: int = 0
) -> None:
    if width > 0:
        lines(surface, color, True, points, width)
        return
    pts = [(int(p[0]), int(p[1])) for p in points]
    if len(pts) < 3:
        raise ValueError("points argument must contain more than 2 points")
    core = _core(surface)
    core.draw_polygon(pts, core.draw_ink(surface.map_color(color)), 1)
    surface._touch()


def filled_polygons(
    surface: Surface, faces: Iterable[tuple[Any, Sequence[tuple[int, int]]]]
) -> None:
    """Fill many polygons in order, as repeated :func:`polygon` calls would.

    Points must already be integers. The surface is looked up and each
    color is converted only once, which matters for figures built from
    thousands of small faces per frame.
    """
    core = _core(surface)
    inks: dict[Any, int] = {}
    drawn = False
    for color, points in faces:
        if len(points) < 3:
            raise ValueError("points argument must contain more than 2 points")
        ink = inks.get(color)
        if ink is None:
            ink = inks[color] = core.draw_ink(surface.map_color(color))
        core.draw_polygon(points, ink, 1)
        drawn = True
    if drawn:
        surface._touch()


@lru_cache(maxsize=256)
def _disc(radius: int) -> np.ndarray:
    """pygame's filled circle (midpoint algorithm, 2r pixels across)."""
    size = 2 * radius
    mask = np.zeros((size, size), dtype=np.uint8)
    o = radius

    def span(x0: int, y: int, x1: int) -> None:
        mask[y + o, x0 + o : x1 + o + 1] = 255

    f = 1 - radius
    ddf_x = 0
    ddf_y = -2 * radius
    x, y = 0, radius
    while x < y:
        if f >= 0:
            y -= 1
            ddf_y += 2
            f += ddf_y
        x += 1
        ddf_x += 2
        f += ddf_x + 1
        if f >= 0:
            span(-x, y - 1, x - 1)
            span(-x, -y, x - 1)
        span(-y, x - 1, y - 1)
        span(-y, -x, y - 1)
    return mask


@lru_cache(maxsize=256)
def _circle_mask(radius: int, width: int) -> Image.Image:
    mask = _disc(radius)
    inner_radius = radius - width
    if 0 < width < radius and inner_radius >= 1:
        # Outline: the disc minus a smaller concentric disc.
        mask = mask.copy()
        off = width
        inner = _disc(inner_radius)
        mask[off : off + inner.shape[0], off : off + inner.shape[1]] &= ~inner
    return Image.fromarray(mask, "L")


def circle(
    surface: Surface,
    color: Any,
    center: Point,
    radius: float,
    width: int = 0,
    *_: Any,
    **__: Any,
) -> None:
    cx, cy = int(center[0]), int(center[1])
    r = int(radius)
    width = int(width)
    if r < 1 or width < 0:
        return
    width = min(width, r)
    surface.image.paste(
        surface.map_color(color),
        (cx - r, cy - r),
        _circle_mask(r, width if width < r else 0),
    )
    surface._touch()


def ellipse(surface: Surface, color: Any, rect: RectLike, width: int = 0) -> None:
    area = Rect(rect)
    area.normalize()
    if area.w <= 0 or area.h <= 0 or width < 0:
        return
    box = (area.x, area.y, area.right - 1, area.bottom - 1)
    ink = surface.map_color(color)
    draw = surface.draw_context()
    if width == 0:
        draw.ellipse(box, fill=ink)
    else:
        draw.ellipse(box, outline=ink, width=int(width))
    surface._touch()
