"""Fixed-pitch perspective camera for the live world."""

from __future__ import annotations

import math
from collections.abc import Collection
from functools import lru_cache

import numpy as np

from ..colors import YELLOW
from ..engine import gfx
from ..engine.rect import Rect
from ..entities.base import RectSprite
from ..entities.car import Car
from ..entities.carrier_bot import CarrierBot
from ..entities.material import Material
from ..entities.patrol_bot import PatrolBot
from ..entities.player import Player
from ..entities.spiky_plant import SpikyPlant
from ..entities.survivor import Survivor
from ..entities.walls import RubbleWall, SteelBeam, Wall
from ..entities_constants import ZombieKind
from ..render_assets.common import ANGLE_STEP, scale_color
from ..render_constants import (
    ANGLE_BINS,
    PATROL_BOT_ARROW_COLOR,
    PATROL_BOT_BODY_COLOR,
    PATROL_BOT_OUTLINE_COLOR,
    WORLD_VIEW_SCALE,
)
from ..world_rect import WorldRect
from .compact_car import draw_compact_car
from .figure import ZOMBIE_STRIDE_MS, LineFollower, draw_figure
from .plant import blit_model, plant_model, trapped_model

_PITCH = math.radians(36)
_SIN, _COS = math.sin(_PITCH), math.cos(_PITCH)
_DISTANCE = 580.0 * WORLD_VIEW_SCALE
# Translucent light rim around the silhouette of the character being controlled.
FOCUS_OUTLINE_COLOR = (236, 236, 226)
FOCUS_OUTLINE_OPACITY = 110
_FOCAL = 806.0  # Fixed focal length in logical pixels, independent of camera distance.


def ground_offset(dx: float, dy: float) -> tuple[float, float]:
    """Intersect a cursor ray (relative to screen center) with the floor."""
    y = dy * _DISTANCE / (_FOCAL * _SIN + dy * _COS)
    return dx * (_DISTANCE - y * _COS) / _FOCAL, y


class GroundCamera:
    def __init__(self, center: tuple[int, int], size: tuple[int, int]) -> None:
        self.viewport = Rect((0, 0), size)
        self.viewport.center = center

    def apply_rect(self, rect: Rect | WorldRect) -> Rect:
        return Rect(
            rect.x - self.viewport.x, rect.y - self.viewport.y, rect.width, rect.height
        )

    def apply(self, entity: RectSprite) -> Rect:
        return self.apply_rect(entity.rect)


class Perspective:
    def __init__(self, size: tuple[int, int]) -> None:
        w, h = size
        # Cache one inverse ray per pixel. The far edge needs more floor
        # coverage than the near edge, even with a centered tracking camera.
        x, y = np.ogrid[:w, :h]
        v = y - h // 2
        gy = v * _DISTANCE / (_FOCAL * _SIN + v * _COS)
        gx = (x - w // 2) * (_DISTANCE - gy * _COS) / _FOCAL
        cx, cy = math.ceil(abs(gx).max()) + 2, math.ceil(abs(gy).max()) + 2
        self.floor = gfx.Surface((2 * cx, 2 * cy))
        self.x = np.rint(gx + cx).astype(np.intp)
        self.y = np.rint(gy + cy).astype(np.intp)
        # Flat floor-pixel index for each screen pixel, row-major (y, x).
        self._flat = np.ascontiguousarray((self.y * (2 * cx) + self.x).T)
        # Cool ambient light with a warmer pool around the tracking target.
        u, v = np.ogrid[-cx:cx, -cy:cy]
        falloff = np.exp(-(u * u + v * v) / 11000)
        self.light = gfx.surfarray.make_surface(
            (np.array([141, 170, 206]) + falloff[..., None] * [114, 85, 49]).astype(
                np.uint8
            )
        )

    def present(self, target: gfx.Surface) -> None:
        floor = gfx.surfarray.rows(self.floor)
        pixels = floor.reshape(-1, floor.shape[-1]).take(self._flat, axis=0)
        gfx.surfarray.set_rows(target, pixels)


@lru_cache(maxsize=2)
def perspective(size: tuple[int, int]) -> Perspective:
    return Perspective(size)


def raised(rect: Rect, z: float, center: tuple[int, int]) -> Rect:
    """Project an elevated horizontal plane onto the floor along camera rays."""
    scale = 1 / (1 - z / (_DISTANCE * _SIN))
    cx, cy = center
    left = round(cx + (rect.left - cx) * scale)
    top = round(cy + (rect.top - cy - z * _COS / _SIN) * scale)
    right = round(cx + (rect.right - cx) * scale)
    bottom = round(cy + (rect.bottom - cy - z * _COS / _SIN) * scale)
    return Rect(left, top, right - left, bottom - top)


# Broken slabs in a 100 x 100 wall cell, ordered back to front.
_RUBBLE_SLABS = (
    (0.78, ((3, 6), (38, 2), (48, 24), (40, 43), (8, 53), (2, 39))),
    (0.53, ((42, 3), (90, 6), (98, 18), (93, 52), (64, 43), (46, 46), (52, 24))),
    (0.36, ((3, 58), (40, 47), (58, 65), (44, 95), (11, 98), (2, 85))),
    (0.21, ((46, 50), (64, 47), (96, 57), (98, 85), (86, 96), (49, 96), (63, 65))),
)


_RUBBLE_SLAB_TEXTURES: dict[
    tuple[int, int, tuple[int, int], tuple[tuple[int, int], ...]],
    tuple[gfx.Surface, gfx.Surface],
] = {}


def _rubble_slab_texture(
    image: gfx.Surface,
    size: tuple[int, int],
    outline: tuple[tuple[int, int], ...],
) -> gfx.Surface:
    """The wall texture scaled to a slab top and clipped to its outline.

    The result depends only on the image, the roof size and the outline in
    roof coordinates, so it is reused across frames until the image changes.
    """
    key = (id(image), image.version, size, outline)
    cached = _RUBBLE_SLAB_TEXTURES.get(key)
    # Keep the source alive in the entry so its id cannot be reused meanwhile.
    if cached is not None and cached[0] is image:
        return cached[1]
    mask = gfx.Surface(size, gfx.SRCALPHA)
    gfx.draw.polygon(mask, "white", list(outline))
    texture = gfx.transform.scale(image, size)
    texture.blit(mask, (0, 0), special_flags=gfx.BLEND_RGBA_MIN)
    if len(_RUBBLE_SLAB_TEXTURES) >= 2048:
        _RUBBLE_SLAB_TEXTURES.clear()
    _RUBBLE_SLAB_TEXTURES[key] = (image, texture)
    return texture


def _draw_rubble(surface: gfx.Surface, wall: RubbleWall, base: Rect) -> None:
    center = surface.get_rect().center
    color = gfx.transform.average_color(wall.image, consider_alpha=True)[:3]
    # Keep the full collision footprint visible through the cracks.
    surface.fill(scale_color(color, ratio=0.36), base)
    mirror = (wall.rect.x // base.width + wall.rect.y // base.height) % 2
    height = min(26, base.height * 0.54) * (0.45 + 0.55 * wall.health / wall.max_health)
    for fraction, outline in _RUBBLE_SLABS:
        roof = raised(base, height * fraction, center)
        points = [(100 - x, y) for x, y in reversed(outline)] if mirror else outline
        bottom = [
            (base.x + round(x * base.w / 100), base.y + round(y * base.h / 100))
            for x, y in points
        ]
        top = [
            (roof.x + round(x * roof.w / 100), roof.y + round(y * roof.h / 100))
            for x, y in points
        ]
        for i, a in enumerate(bottom):
            b, d = bottom[i - 1], top[i]
            dx, dy = b[0] - a[0], b[1] - a[1]
            if dx * (d[1] - a[1]) >= dy * (d[0] - a[0]):
                continue
            shade = 0.55 + 0.19 * dy / math.hypot(dx, dy)
            gfx.draw.polygon(
                surface, scale_color(color, ratio=shade), [a, b, top[i - 1], d]
            )
        # Clip the existing relief and damage marks to this slab.
        gfx.draw.polygon(surface, color, top)
        surface.blit(
            _rubble_slab_texture(
                wall.image, roof.size, tuple((x - roof.x, y - roof.y) for x, y in top)
            ),
            roof,
        )
        gfx.draw.lines(surface, scale_color(color, ratio=1.28), True, top)


_CONCRETE = (156, 154, 146)


def _draw_steel_beam(surface: gfx.Surface, beam: SteelBeam, base: Rect) -> None:
    """A stub of H-section steel set in a concrete block on a bolted plate.

    The concrete base makes it read as a breakable footing rather than a
    solid column; it cracks as the obstacle takes damage.
    """
    center = surface.get_rect().center
    height = min(26, base.width * 0.65)
    ratio = max(0.0, beam.health / beam.max_health)
    # Match the existing damage fade on the steel and its highlighted edges.
    steel = scale_color((106, 130, 154), ratio=0.25 + 0.75 * ratio)
    highlight = scale_color((201, 224, 239), ratio=0.3 + 0.7 * ratio)
    dark = scale_color(steel, ratio=0.32)

    def prism(foot: Rect, low: float, high: float, color: tuple[int, int, int]) -> Rect:
        bottom = raised(foot, low, center)
        top = raised(foot, high, center)
        if top.left > bottom.left:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=0.67),
                [bottom.topleft, top.topleft, top.bottomleft, bottom.bottomleft],
            )
        if top.right < bottom.right:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=0.4),
                [bottom.topright, top.topright, top.bottomright, bottom.bottomright],
            )
        gfx.draw.polygon(
            surface,
            scale_color(color, ratio=0.55),
            [bottom.bottomleft, bottom.bottomright, top.bottomright, top.bottomleft],
        )
        gfx.draw.line(surface, dark, bottom.bottomleft, bottom.bottomright)
        gfx.draw.line(
            surface, scale_color(color, ratio=0.9), bottom.bottomleft, top.bottomleft
        )
        gfx.draw.rect(surface, color, top)
        gfx.draw.rect(surface, dark, top, 1)
        gfx.draw.line(surface, highlight, top.topleft, top.topright)
        return top

    plate_height = height * 0.13
    plate = prism(base, 0, plate_height, gfx.transform.average_color(beam.image)[:3])
    inset = max(1, round(base.width * 0.09))
    radius = max(1, round(base.width * 0.045))
    for x in (plate.left + inset, plate.right - inset):
        for y in (plate.top + inset, plate.bottom - inset):
            gfx.draw.circle(surface, dark, (x, y + 1), radius + 1)
            gfx.draw.circle(surface, highlight, (x, y), radius)

    # A concrete block, one size smaller than the plate, sits on top of it.
    block_inset = max(2, round(base.width * 0.14))
    block_height = height * 0.8
    concrete = scale_color(_CONCRETE, ratio=0.3 + 0.7 * ratio)
    block = prism(
        base.inflate(-2 * block_inset, -2 * block_inset),
        plate_height,
        block_height,
        concrete,
    )
    # Cracks spread across its top as the obstacle is battered.
    crack = scale_color(concrete, ratio=0.45)
    if ratio < 0.67:
        gfx.draw.lines(
            surface,
            crack,
            False,
            [
                (block.left, block.top + block.height // 3),
                (block.left + block.width // 4, block.top + block.height // 2),
                (block.left + block.width // 3, block.bottom - 1),
            ],
        )
    if ratio < 0.34:
        gfx.draw.lines(
            surface,
            crack,
            False,
            [
                (block.right - 1, block.top + block.height // 4),
                (block.right - block.width // 3, block.top + block.height // 3),
                (block.right - block.width // 4, block.bottom - 1),
            ],
        )

    # The H-section sticks out of the concrete: recessed web first, then the
    # two flanges and the continuous cut edge.
    half = max(2, round(base.width * 0.24))
    gauge = max(1, round(base.width * 0.085))
    cx, cy = base.center
    web = Rect(cx - half + gauge, cy - gauge // 2, 2 * (half - gauge), gauge)
    cap = prism(web, block_height, height, scale_color(steel, ratio=0.74))
    for x in (cx - half, cx + half - gauge):
        flange = Rect(x, cy - half, gauge, 2 * half)
        prism(flange, block_height, height, steel)
    gfx.draw.rect(surface, steel, cap)
    gfx.draw.line(surface, highlight, cap.topleft, cap.topright)
    gfx.draw.line(surface, dark, cap.bottomleft, cap.bottomright)


_WALL_CAPS: dict[tuple[int, int, tuple[int, int]], tuple[gfx.Surface, gfx.Surface]] = {}


def _wall_cap(image: gfx.Surface, size: tuple[int, int]) -> gfx.Surface:
    """The wall texture scaled to its roof and tinted; reused until it changes."""
    key = (id(image), image.version, size)
    cached = _WALL_CAPS.get(key)
    # Keep the source alive in the entry so its id cannot be reused meanwhile.
    if cached is not None and cached[0] is image:
        return cached[1]
    cap = gfx.transform.scale(image, size)
    cap.fill((187, 200, 219), special_flags=gfx.BLEND_RGB_MULT)
    if len(_WALL_CAPS) >= 512:
        _WALL_CAPS.clear()
    _WALL_CAPS[key] = (image, cap)
    return cap


def _draw_wall(
    surface: gfx.Surface,
    wall: Wall,
    base: Rect,
    solid_cells: Collection[tuple[int, int]] = (),
) -> None:
    """Draw a wall block; faces shared with a solid neighbour are skipped.

    ``solid_cells`` holds the world top-left corners of full-height walls
    drawn this frame. A neighbour's roof and front face cover the shared face,
    so drawing it is wasted work (and on one side it would show through).
    """
    wx, wy, ww, wh = wall.rect.x, wall.rect.y, wall.rect.width, wall.rect.height
    show_front = (wx, wy + wh) not in solid_cells
    show_left = (wx - ww, wy) not in solid_cells
    show_right = (wx + ww, wy) not in solid_cells
    height = min(26, base.height * 0.54)
    center = surface.get_rect().center
    roof = raised(base, height, center)
    image = wall.image
    color = gfx.transform.average_color(image)[:3]
    proximity = max(0.0, 1 - math.dist(center, base.center) / 195)
    color = scale_color(color, ratio=0.82 + proximity * 0.68)
    # Horizontal courses meet at the same projected corners on adjacent tiles.
    previous = base
    for fraction, brightness in ((0.12, 0.34), (0.77, 0.68), (0.85, 0.45), (1, 0.85)):
        edge = raised(base, height * fraction, center)
        if show_left and edge.left > previous.left:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=brightness * 1.2),
                [previous.topleft, previous.bottomleft, edge.bottomleft, edge.topleft],
            )
        if show_right and edge.right < previous.right:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=brightness * 0.72),
                [
                    previous.topright,
                    previous.bottomright,
                    edge.bottomright,
                    edge.topright,
                ],
            )
        if show_front:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=brightness),
                [
                    previous.bottomleft,
                    previous.bottomright,
                    edge.bottomright,
                    edge.bottomleft,
                ],
            )
        previous = edge
    # Recessed joints, metal corner posts and a thin reflected edge.
    # A post stays while either face it borders is showing.
    for x, side_shown in ((0.05, show_left), (0.95, show_right)):
        if not (show_front or side_shown):
            continue
        foot = (round(base.left + x * base.width), base.bottom - 1)
        lip = (round(roof.left + x * roof.width), roof.bottom)
        gfx.draw.line(surface, scale_color(color, ratio=0.32), foot, lip, 3)
        gfx.draw.line(surface, scale_color(color, ratio=0.94), foot, lip)
    surface.blit(_wall_cap(image, roof.size), roof)
    gfx.draw.line(
        surface, scale_color(color, ratio=1.46), roof.bottomleft, roof.bottomright
    )


BOT_DECK_HEIGHT = 7
_DISC = tuple(
    (math.cos(i * math.pi / 10), math.sin(i * math.pi / 10)) for i in range(20)
)
_DECK = (
    (-0.8, -1),
    (0.8, -1),
    (1, -0.8),
    (1, 0.8),
    (0.8, 1),
    (-0.8, 1),
    (-1, 0.8),
    (-1, -0.8),
)


def _draw_material(surface: gfx.Surface, base: Rect, z: float = 0) -> float:
    """Draw bundled steel plates and return the height of the upper face."""
    center = surface.get_rect().center
    thickness = max(1.5, base.width / 9)
    edge = (26, 30, 37)
    bottom = raised(base, z, center)
    low = bottom
    for layer in range(4):
        top = raised(base, z + (layer + 1) * thickness, center)
        front = [low.bottomleft, low.bottomright, top.bottomright, top.bottomleft]
        gfx.draw.polygon(surface, (54, 60, 70), front)
        gfx.draw.line(surface, edge, low.bottomleft, low.bottomright)
        gfx.draw.line(surface, (94, 104, 117), top.bottomleft, top.bottomright)
        for left in (True, False):
            a, b = (low.left, top.left) if left else (low.right, top.right)
            if (left and b > a) or (not left and b < a):
                shade = (70, 77, 90) if left else (39, 44, 52)
                gfx.draw.polygon(
                    surface,
                    shade,
                    [(a, low.top), (b, top.top), (b, top.bottom), (a, low.bottom)],
                )
                gfx.draw.line(surface, edge, (a, low.top), (a, low.bottom))
        low = top

    gfx.draw.rect(surface, (74, 81, 93), top)
    gfx.draw.rect(surface, edge, top, 1)
    gfx.draw.line(surface, (116, 125, 139), top.topleft, top.topright)
    # Continue both pairs of steel straps down the visible faces.
    width = max(2, round(base.width / 10))
    for fraction in (0.31, 0.69):
        x = top.left + round(top.width * fraction)
        y = top.top + round(top.height * fraction)
        foot_x = bottom.left + round(bottom.width * fraction)
        foot_y = bottom.top + round(bottom.height * fraction)
        gfx.draw.line(
            surface, (97, 108, 125), (x, top.bottom), (foot_x, bottom.bottom), width
        )
        for a, b in ((top.left, bottom.left), (top.right, bottom.right)):
            if (a == top.left and b < a) or (a == top.right and b > a):
                gfx.draw.line(surface, (97, 108, 125), (a, y), (b, foot_y), width)
        for start, end in (
            ((x, top.top), (x, top.bottom)),
            ((top.left, y), (top.right, y)),
        ):
            gfx.draw.line(surface, (136, 147, 162), start, end, width)
            gfx.draw.line(surface, (189, 199, 208), start, end)
    return z + 4 * thickness


def _draw_bot(surface: gfx.Surface, bot: PatrolBot | CarrierBot, base: Rect) -> None:
    center = surface.get_rect().center
    patrol = isinstance(bot, PatrolBot)
    outline = _DISC if patrol else _DECK
    rim = PATROL_BOT_OUTLINE_COLOR
    silver = PATROL_BOT_BODY_COLOR

    def ring(rect: Rect) -> list[tuple[int, int]]:
        return [
            (
                round(rect.centerx + x * (rect.w - 1) / 2),
                round(rect.centery + y * (rect.h - 1) / 2),
            )
            for x, y in outline
        ]

    def band(low: Rect, high: Rect, color: tuple[int, int, int]) -> None:
        bottom, top = ring(low), ring(high)
        for i, a in enumerate(bottom):
            b, d = bottom[i - 1], top[i]
            dx, dy = b[0] - a[0], b[1] - a[1]
            if dx * (d[1] - a[1]) >= dy * (d[0] - a[0]):
                continue
            shade = 0.68 + 0.25 * dy / math.hypot(dx, dy)
            gfx.draw.polygon(
                surface, scale_color(color, ratio=shade), [a, b, top[i - 1], d]
            )

    if isinstance(bot, PatrolBot):
        angle = bot.facing_bin * ANGLE_STEP
        fx, fy = math.cos(angle), math.sin(angle)
    else:
        fx, fy = bot.direction

    def local(forward: float, side: float, z: float) -> tuple[int, int]:
        foot = base.move(
            round(fx * forward - fy * side), round(fy * forward + fx * side)
        )
        return raised(foot, z, center).center

    for axle in (0,) if patrol else (-6, 6):
        for side in (-8, 8):
            wheel = Rect(0, 0, 6 if abs(fx) > 0.5 else 4, 4 if abs(fx) > 0.5 else 6)
            wheel.center = local(axle, side, 0)
            gfx.draw.rect(
                surface,
                (23, 22, 29),
                wheel.union(raised(wheel, 3, center)),
                border_radius=2,
            )
            gfx.draw.line(surface, (99, 95, 108), wheel.midleft, wheel.midright)

    lower = raised(base, 2, center)
    bumper = raised(base, 4, center)
    deck = raised(base, BOT_DECK_HEIGHT, center)
    gfx.draw.polygon(surface, rim, ring(lower))
    band(lower, bumper, rim)
    band(bumper, deck, silver)
    if not patrol:
        for side in (-10, 10):
            for u in (-5, 0, 5):
                a, b = local(u, side, 2), local(u + 2, side, 4)
                if a[1] > lower.centery and fy == 0:
                    gfx.draw.line(surface, (225, 175, 57), a, b, 2)
    sensor = local(10, 0, 4)
    gfx.draw.circle(surface, rim, sensor, 3)
    gfx.draw.circle(surface, PATROL_BOT_ARROW_COLOR, sensor, 2)
    # Keep the original direction arrows and waiting diamond as the deck texture.
    surface.blit(gfx.transform.scale(bot.image, deck.size), deck)

    if isinstance(bot, CarrierBot) and bot.carried_material is not None:
        load = base.inflate(-6, -6)
        height = _draw_material(surface, load, BOT_DECK_HEIGHT)
        gfx.draw.polygon(
            surface,
            PATROL_BOT_ARROW_COLOR,
            [local(6, 0, height), local(1, -4, height), local(1, 4, height)],
        )


def _draw_fuel_station(surface: gfx.Surface, base: Rect) -> None:
    """Yellow pump with a recessed meter and a hose on its right side."""
    center = surface.get_rect().center
    trim = (26, 24, 31)
    steel = (150, 156, 166)

    def point(x: int, y: int, z: int) -> tuple[int, int]:
        return raised(Rect(base.centerx + x, base.centery + y, 0, 0), z, center).topleft

    def casing(
        width: int, depth: int, low: int, high: int, color: tuple[int, int, int]
    ) -> None:
        footprint = Rect(0, 0, width, depth)
        footprint.center = (base.centerx - 2, base.centery)
        bottom = raised(footprint, low, center)
        top = raised(footprint, high, center)
        if top.left > bottom.left:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=0.78),
                [bottom.topleft, top.topleft, top.bottomleft, bottom.bottomleft],
            )
        if top.right < bottom.right:
            gfx.draw.polygon(
                surface,
                scale_color(color, ratio=0.55),
                [bottom.topright, top.topright, top.bottomright, bottom.bottomright],
            )
        gfx.draw.polygon(
            surface,
            color,
            [bottom.bottomleft, bottom.bottomright, top.bottomright, top.bottomleft],
        )
        gfx.draw.rect(surface, scale_color(color, ratio=1.15), top)
        gfx.draw.rect(surface, trim, top, 1)

    hose = [point(x, 1, z) for x, z in ((2, 7), (4, 4), (6, 4), (7, 6), (7, 16))]
    gfx.draw.lines(surface, trim, False, hose, 3)
    gfx.draw.lines(surface, (91, 88, 96), False, hose, 1)
    casing(12, 10, 0, 2, trim)
    casing(12, 10, 2, 4, (226, 174, 16))
    casing(10, 8, 4, 23, YELLOW)
    casing(12, 10, 23, 24, trim)
    casing(12, 10, 24, 26, YELLOW)

    # Front panel and illuminated readout.
    gfx.draw.polygon(
        surface,
        trim,
        [point(x, 4, z) for x, z in ((-6, 15), (2, 15), (2, 22), (-6, 22))],
    )
    gfx.draw.line(surface, (157, 241, 212), point(-5, 4, 20), point(0, 4, 20), 2)
    gfx.draw.line(surface, steel, point(-5, 4, 17), point(-3, 4, 17))
    gfx.draw.line(surface, trim, point(3, 2, 21), point(7, 2, 20), 2)
    gfx.draw.line(surface, trim, point(7, 2, 20), point(7, 2, 16), 4)
    gfx.draw.line(surface, YELLOW, point(7, 2, 19), point(7, 2, 17), 2)


_WALK_PHASES = 8


@lru_cache(maxsize=ANGLE_BINS * _WALK_PHASES)
def _follower_frame(facing: int, phase: int) -> tuple[gfx.Surface, tuple[int, int]]:
    # Render once at camera center, then retain only the occupied pixels.
    model = gfx.Surface((40, 96), gfx.SRCALPHA)
    feet = model.get_rect().center
    elapsed = round(phase * math.tau * ZOMBIE_STRIDE_MS / _WALK_PHASES)
    draw_figure(
        model, LineFollower(facing), feet, elapsed, _DISTANCE * _SIN, _DISTANCE * _COS
    )
    crop = model.get_bounding_rect()
    return model.subsurface(crop), (crop.x - feet[0], crop.y - feet[1])


def draw_object(
    surface: gfx.Surface,
    entity: RectSprite | LineFollower,
    rect: Rect | WorldRect,
    elapsed_ms: int,
    solid_cells: Collection[tuple[int, int]] = (),
    *,
    outline: bool = False,
    lod: int = 0,
    arm_reach: float = 1.0,
) -> None:
    """Draw ``entity``; ``outline`` rims a figure's silhouette (the focus).

    ``arm_reach`` is how far a zombie thrusts its arms forward (see ``draw_figure``).
    """
    from ..entities import FuelStation
    from ..entities.zombie import TrappedZombie, Zombie
    from ..entities.zombie_dog import ZombieDog

    if isinstance(rect, WorldRect):
        rect = Rect(rect)
    if isinstance(entity, LineFollower):
        phase = (
            round(elapsed_ms * _WALK_PHASES / (math.tau * ZOMBIE_STRIDE_MS))
            % _WALK_PHASES
        )
        frame, offset = _follower_frame(entity.facing_bin, phase)
        surface.blit(frame, (rect.centerx + offset[0], rect.centery + offset[1]))
        return
    if isinstance(entity, FuelStation):
        _draw_fuel_station(surface, rect)
        return
    if isinstance(entity, SpikyPlant):
        blit_model(surface, plant_model(_COS / _SIN), rect.center)
        return
    if isinstance(entity, TrappedZombie):
        model = trapped_model(
            _COS / _SIN,
            entity.facing_bin,
            entity.kind == ZombieKind.DOG,
            entity.carbonized,
        )
        blit_model(surface, model, rect.center)
        return
    if isinstance(entity, (PatrolBot, CarrierBot)):
        _draw_bot(surface, entity, rect)
        return
    if isinstance(entity, Material):
        if entity.carried_by is None:
            inset = max(1, rect.width // 10)
            _draw_material(surface, rect.inflate(-2 * inset, -2 * inset))
        return
    if isinstance(entity, RubbleWall):
        _draw_rubble(surface, entity, rect)
        return
    if isinstance(entity, SteelBeam):
        _draw_steel_beam(surface, entity, rect)
        return
    if isinstance(entity, Wall):
        _draw_wall(surface, entity, rect, solid_cells)
        return
    if isinstance(entity, (Player, Survivor, ZombieDog)) or (
        isinstance(entity, Zombie) and entity.kind != ZombieKind.DOG
    ):
        draw_figure(
            surface,
            entity,
            rect.center,
            elapsed_ms,
            _DISTANCE * _SIN,
            _DISTANCE * _COS,
            outline=FOCUS_OUTLINE_COLOR if outline else None,
            outline_opacity=FOCUS_OUTLINE_OPACITY,
            lod=0 if outline else lod,
            arm_reach=arm_reach,
        )
    elif isinstance(entity, Zombie):
        # Upright character cards keep the directional animation and jump scale.
        feet = rect.center
        body = rect.copy()
        body.height = round(rect.height * 1.55)
        body.midbottom = (feet[0], feet[1] + 5)
        surface.blit(gfx.transform.scale(entity.image, body.size), body)
    elif isinstance(entity, Car):
        draw_compact_car(
            surface,
            entity,
            rect.center,
            _DISTANCE * _SIN,
            _DISTANCE * _COS,
            outline=FOCUS_OUTLINE_COLOR if outline else None,
            outline_opacity=FOCUS_OUTLINE_OPACITY,
        )
    else:
        surface.blit(entity.image, rect)


@lru_cache(maxsize=8)
def _slab(size: int) -> gfx.Surface:
    """Tileable concrete grain, expansion joints and small recessed fasteners."""
    tile = gfx.Surface((size, size), gfx.SRCALPHA)
    rng = np.random.default_rng(53)
    grain = rng.integers(0, 10, (size, size), dtype=np.uint8)
    with gfx.surfarray.pixels(tile) as px:
        assert px.alpha is not None  # SRCALPHA surface
        px.rgb[:] = np.where(grain[..., None] > 8, 196, 0)
        px.alpha[:] = grain
    gfx.draw.lines(tile, (0, 4, 10, 88), False, [(0, size - 1), (0, 0), (size - 1, 0)])
    gfx.draw.lines(
        tile, (169, 200, 223, 22), False, [(1, size - 1), (1, 1), (size - 1, 1)]
    )
    for x in (4, size - 4):
        for y in (4, size - 4):
            gfx.draw.circle(tile, (0, 0, 0, 90), (x, y), 1)
            gfx.draw.line(tile, (196, 211, 228, 60), (x, y + 1), (x + 1, y + 1))
    return tile


@lru_cache(maxsize=4)
def _slab_sheet(size: int, width: int, height: int) -> gfx.Surface:
    """The slab repeated over (width + size) x (height + size), from (0, 0)."""
    tile = _slab(size)
    sheet = gfx.Surface((width + size, height + size), gfx.SRCALPHA)
    for x in range(0, width + size, size):
        for y in range(0, height + size, size):
            sheet.blit(tile, (x, y))
    return sheet


@lru_cache(maxsize=12)
def flashlight_beam(facing: int) -> gfx.Surface:
    from ..render_assets.common import ANGLE_STEP

    x, y = np.ogrid[-170:171, -170:171]
    c, s = math.cos(facing * ANGLE_STEP), math.sin(facing * ANGLE_STEP)
    along, across = x * c + y * s, y * c - x * s
    cone = np.exp(
        -(((along - 76) / 62) ** 2) - (across / (8 + np.maximum(0, along) * 0.34)) ** 2
    )
    cone *= np.clip(along / 26, 0, 1)
    return gfx.surfarray.make_surface((cone[..., None] * [61, 55, 37]).astype(np.uint8))


def light_floor(
    view: Perspective,
    camera: GroundCamera,
    size: int,
    facing: int | None,
    bare_cells: Collection[tuple[int, int]] = (),
    slab_area: Rect | None = None,
    visible_rect: Rect | None = None,
) -> None:
    """Lay the slab texture over the floor, then light it.

    The slabs cover only ``slab_area`` (the building's floor, in floor-surface
    coordinates) when given. Cells in ``bare_cells`` (such as pitfalls or
    outdoor ground) are not slabs, so they keep their own pixels under the
    texture but are still lit like the rest. When ``visible_rect`` is given,
    work outside that area (e.g. under opaque fog) is skipped.
    """
    floor = view.floor
    width, height = floor.get_size()
    floor_rect = floor.get_rect()
    work_rect = floor_rect if visible_rect is None else visible_rect.clip(floor_rect)
    if work_rect.w <= 0 or work_rect.h <= 0:
        return

    slab_clip = work_rect if slab_area is None else slab_area.clip(work_rect)
    if slab_clip.w > 0 and slab_clip.h > 0:
        saved: list[tuple[gfx.Surface, tuple[int, int]]] = []
        if bare_cells and size > 0:
            vx, vy = camera.viewport.x, camera.viewport.y
            min_cx = (vx + slab_clip.left) // size
            max_cx = (vx + slab_clip.right - 1) // size
            min_cy = (vy + slab_clip.top) // size
            max_cy = (vy + slab_clip.bottom - 1) // size
            grid_count = (max_cx - min_cx + 1) * (max_cy - min_cy + 1)
            if grid_count <= len(bare_cells):
                for cy in range(min_cy, max_cy + 1):
                    for cx in range(min_cx, max_cx + 1):
                        if (cx, cy) in bare_cells:
                            area = Rect(
                                cx * size - vx, cy * size - vy, size, size
                            ).clip(slab_clip)
                            if area.w > 0 and area.h > 0:
                                saved.append((floor.subsurface(area), area.topleft))
            else:
                for cx, cy in bare_cells:
                    if min_cx <= cx <= max_cx and min_cy <= cy <= max_cy:
                        area = Rect(cx * size - vx, cy * size - vy, size, size).clip(
                            slab_clip
                        )
                        if area.w > 0 and area.h > 0:
                            saved.append((floor.subsurface(area), area.topleft))
        # The tiles do not overlap, so one blit of a pre-tiled sheet composites
        # the same pixels as blitting each tile.
        sheet = _slab_sheet(size, width, height)
        offset_x = size - (-camera.viewport.x % size)
        offset_y = size - (-camera.viewport.y % size)
        floor.blit(
            sheet,
            slab_clip.topleft,
            gfx.Rect(
                offset_x + slab_clip.x,
                offset_y + slab_clip.y,
                slab_clip.w,
                slab_clip.h,
            ),
        )
        for patch, pos in saved:
            floor.blit(patch, pos)

    # Whole-surface multiply avoids crop+paste; use partial multiply only when
    # the visible area is noticeably smaller than the full floor surface.
    if work_rect.w * work_rect.h * 10 < width * height * 7:
        floor.blit(
            view.light,
            work_rect.topleft,
            work_rect,
            special_flags=gfx.BLEND_RGB_MULT,
        )
    else:
        floor.blit(view.light, (0, 0), special_flags=gfx.BLEND_RGB_MULT)
    if facing is not None:
        beam = flashlight_beam(facing)
        floor.blit(
            beam,
            beam.get_rect(center=floor.get_rect().center),
            special_flags=gfx.BLEND_RGB_ADD,
        )
