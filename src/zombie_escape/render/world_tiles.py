from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Sequence
from functools import lru_cache
from typing import Any

import numpy as np

from ..colors import FOOTPRINT_COLOR
from ..engine import gfx
from ..engine.rect import Rect
from ..entities_constants import (
    INTERNAL_WALL_BEVEL_DEPTH,
    MOVING_FLOOR_SPEED,
    MovingFloorDirection,
)
from ..models import Footprint
from ..render_assets import RenderAssets
from ..render_constants import (
    FIRE_FLOOR_FLAME_COLORS,
    MOVING_FLOOR_BORDER_COLOR,
    MOVING_FLOOR_LINE_COLOR,
    MOVING_FLOOR_TILE_COLOR,
    PITFALL_ABYSS_COLOR,
    PITFALL_EDGE_DEPTH_OFFSET,
    PITFALL_EDGE_METAL_COLOR,
    PITFALL_EDGE_STRIPE_COLOR,
    PITFALL_EDGE_STRIPE_SPACING,
    PITFALL_SHADOW_RIM_COLOR,
    PITFALL_SHADOW_WIDTH,
)
from ..screen_constants import FPS
from ..world_rect import WorldRect
from .puddle import (
    PUDDLE_MOONLIGHT_ALPHA,
    PUDDLE_MOONLIGHT_CYCLE_MS,
    draw_puddle_rings,
    get_puddle_phase,
    get_puddle_wave_color,
)

ELECTRIFIED_FLOOR_ACCENT_COLOR = (216, 200, 90)
ELECTRIFIED_FLOOR_OVERLAY_ALPHA = 26
ELECTRIFIED_FLOOR_BORDER_ALPHA = 140

_PUDDLE_TILE_CACHE: dict[tuple[int, tuple[int, int, int], int], gfx.Surface] = {}
_METAL_TILE_CACHE: dict[
    tuple[
        int,
        tuple[int, int, int],
        tuple[int, int, int],
        tuple[int, int, int],
        tuple[int, int, int],
    ],
    gfx.Surface,
] = {}
_FIRE_TILE_CACHE: dict[
    tuple[
        int,
        int,
        tuple[int, int, int],
        tuple[int, int, int],
        tuple[int, int, int],
        int,
    ],
    gfx.Surface,
] = {}
_FLOOR_RUIN_TILE_CACHE: dict[
    tuple[int, tuple[int, int, int], tuple[int, int, int], int, int],
    gfx.Surface,
] = {}
_FLOOR_BARCODE_TILE_CACHE: dict[
    tuple[int, tuple[int, int, int], int],
    gfx.Surface,
] = {}

_PITFALL_TILE_CACHE: dict[
    tuple[int, bool, bool, bool, tuple[int, int, int]],
    gfx.Surface,
] = {}

_FLOOR_RUIN_VARIANTS = 8


@lru_cache(maxsize=8)
def _get_grass_tile_surface(size: int, base_color: tuple[int, int, int]) -> gfx.Surface:
    """Tileable grass for ground outside the building, tinted from ``base_color``.

    Soft mottling, per-pixel grain and short upright blades (dark roots,
    lighter yellow-green tips) wrap around the edges so tiles join seamlessly.
    """
    size = max(1, int(size))
    rng = np.random.default_rng(1729)
    base = np.array(base_color, dtype=np.float32)

    # Low-frequency mottling: a coarse random grid, bilinearly upsampled with wrap.
    coarse_n = max(2, size // 10)
    coarse = rng.uniform(0.80, 1.14, (coarse_n, coarse_n)).astype(np.float32)
    pos = np.arange(size, dtype=np.float32) * coarse_n / size
    i0 = pos.astype(np.intp)
    frac = pos - i0
    i1 = (i0 + 1) % coarse_n
    rows0 = coarse[i0][:, i0] * (1 - frac)[None, :] + coarse[i0][:, i1] * frac[None, :]
    rows1 = coarse[i1][:, i0] * (1 - frac)[None, :] + coarse[i1][:, i1] * frac[None, :]
    mottle = rows0 * (1 - frac)[:, None] + rows1 * frac[:, None]

    grain = rng.uniform(0.84, 1.0, (size, size)).astype(np.float32)
    shade = mottle * grain  # indexed [x, y]
    rgb = base[None, None, :] * shade[..., None]

    # Upright blades: dark at the root, brighter and yellower at the tip.
    tip_tint = np.array([1.55, 1.60, 1.10], dtype=np.float32)
    root_tint = np.array([0.62, 0.70, 0.66], dtype=np.float32)
    for _ in range(max(1, size * size // 20)):
        x = int(rng.integers(0, size))
        y = int(rng.integers(0, size))
        length = int(rng.integers(3, 7))
        lean = int(rng.integers(-1, 2))
        for k in range(length):
            t = k / max(1, length - 1)
            px = (x + (lean if k >= length // 2 + 1 else 0)) % size
            py = (y - k) % size
            tint = root_tint * (1 - t) + tip_tint * t
            rgb[px, py] = base * tint

    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    return gfx.surfarray.make_surface(rgb)


@lru_cache(maxsize=4)
def _get_grass_sheet(
    size: int, width: int, height: int, base_color: tuple[int, int, int]
) -> gfx.Surface:
    """The grass tile repeated over (width + size) x (height + size), from (0, 0)."""
    tile = _get_grass_tile_surface(size, base_color)
    sheet = gfx.Surface((width + size, height + size))
    for x in range(0, width + size, size):
        for y in range(0, height + size, size):
            sheet.blit(tile, (x, y))
    return sheet


def _uses_grass(color: Sequence[int]) -> bool:
    # Very bright outside colors (studio/export backdrops) stay plain.
    return min(int(c) for c in color[:3]) < 245


def fill_outside_ground(
    screen: gfx.Surface,
    apply_rect: Callable[[Rect], Rect],
    cell_size: int,
    color: Sequence[int],
) -> None:
    """Fill ``screen`` with the outside ground, aligned to the world cell grid."""
    base = _int_rgb(color)
    size = max(1, int(cell_size))
    if not _uses_grass(base):
        screen.fill(base)
        return
    width, height = screen.get_size()
    origin = apply_rect(Rect(0, 0, size, size))
    sheet = _get_grass_sheet(size, width, height, base)
    screen.blit(
        sheet,
        (0, 0),
        Rect((-origin.x) % size, (-origin.y) % size, width, height),
    )


def build_floor_ruin_cells(
    *,
    candidate_cells: Iterable[tuple[int, int]],
    rubble_ratio: float,
) -> dict[tuple[int, int], int]:
    if rubble_ratio <= 0.0:
        return {}
    density = max(0.0, min(1.0, rubble_ratio)) * 0.15
    if density <= 0.0:
        return {}
    chosen: dict[tuple[int, int], int] = {}
    for cell in candidate_cells:
        if random.random() < density:
            chosen[cell] = random.randrange(0, _FLOOR_RUIN_VARIANTS)
    return chosen


def _floor_clutter_tier_for_cell(*, x: int, y: int, xs: int, ys: int, xe: int, ye: int) -> int:
    dist_left = x - xs
    dist_right = (xe - 1) - x
    dist_top = y - ys
    dist_bottom = (ye - 1) - y
    edge_distance = min(dist_left, dist_right, dist_top, dist_bottom)
    if edge_distance <= 1:
        return 2
    if edge_distance <= 3:
        return 1
    return 0


def _encode_stage_barcode_pattern(stage_number: int) -> str:
    value = max(0, int(stage_number))
    bits = bin(value)[2:]
    parity_bit = "0" if (bits.count("1") % 2 == 0) else "1"
    start = "**_"
    end = "_**"
    encoded_bits = "".join("_*" if bit == "0" else "*_" for bit in bits)
    encoded_parity = "_*" if parity_bit == "0" else "*_"
    return start + encoded_bits + encoded_parity + end


def _get_floor_barcode_overlay_tile(
    *,
    cell_size: int,
    base_color: tuple[int, int, int],
    stage_number: int,
) -> gfx.Surface:
    key = (
        max(1, int(cell_size)),
        (int(base_color[0]), int(base_color[1]), int(base_color[2])),
        max(0, int(stage_number)),
    )
    cached = _FLOOR_BARCODE_TILE_CACHE.get(key)
    if cached is not None:
        return cached

    size = key[0]
    overlay = gfx.Surface((size, size), gfx.SRCALPHA)
    pattern = _encode_stage_barcode_pattern(key[2])
    module_width = 1
    bar_height = 2
    pattern_width = len(pattern) * module_width
    pad_x = 1
    pad_y = 1
    x0 = max(0, size - pattern_width - pad_x)
    y0 = max(0, size - bar_height - pad_y)
    alpha = 44
    color = (
        max(0, min(255, int(base_color[0] * 0.35))),
        max(0, min(255, int(base_color[1] * 0.35))),
        max(0, min(255, int(base_color[2] * 0.35))),
        alpha,
    )
    for i, symbol in enumerate(pattern):
        if symbol != "*":
            continue
        x = x0 + i * module_width
        if x >= size:
            continue
        bar_width = min(module_width, size - x)
        if bar_width <= 0:
            continue
        gfx.draw.rect(overlay, color, Rect(x, y0, bar_width, bar_height))

    _FLOOR_BARCODE_TILE_CACHE[key] = overlay
    return overlay


def _get_floor_ruin_overlay_tile(
    *,
    cell_size: int,
    base_color: tuple[int, int, int],
    wall_color: tuple[int, int, int],
    tier: int,
    variant: int,
) -> gfx.Surface:
    key = (
        max(1, int(cell_size)),
        (int(base_color[0]), int(base_color[1]), int(base_color[2])),
        (int(wall_color[0]), int(wall_color[1]), int(wall_color[2])),
        int(tier),
        int(variant),
    )
    cached = _FLOOR_RUIN_TILE_CACHE.get(key)
    if cached is not None:
        return cached

    size = key[0]
    overlay = gfx.Surface((size, size), gfx.SRCALPHA)
    rng = random

    # Dust: sparse 1px noise with low alpha.
    dust_count = (2, 4, 7)[max(0, min(2, tier))]
    dark_dust = (
        max(0, base_color[0] - 28),
        max(0, base_color[1] - 28),
        max(0, base_color[2] - 28),
        34,
    )
    light_dust = (
        min(255, base_color[0] + 14),
        min(255, base_color[1] + 14),
        min(255, base_color[2] + 14),
        24,
    )
    for _ in range(dust_count):
        px = rng.randrange(0, size)
        py = rng.randrange(0, size)
        overlay.set_at((px, py), dark_dust if rng.random() < 0.7 else light_dust)

    # Debris: triangular chips using wall-like tones; more frequent near edges.
    debris_count = (1, 2, 3)[max(0, min(2, tier))]
    for _ in range(debris_count):
        cx = rng.randrange(2, max(3, size - 2))
        cy = rng.randrange(2, max(3, size - 2))
        chip_color = (
            max(0, int(wall_color[0] * rng.uniform(0.70, 0.92))),
            max(0, int(wall_color[1] * rng.uniform(0.70, 0.92))),
            max(0, int(wall_color[2] * rng.uniform(0.70, 0.92))),
            118,
        )
        # ~50% larger than previous micro chips, and intentionally irregular.
        base_angle = rng.uniform(0.0, math.tau)
        # Avoid near-equilateral spacing by using uneven angular intervals.
        angle_1 = base_angle
        angle_2 = angle_1 + rng.uniform(0.85, 2.25)
        angle_3 = angle_2 + rng.uniform(0.95, 2.55)
        radii = [
            rng.uniform(2.0, 4.3),
            rng.uniform(1.6, 4.6),
            rng.uniform(2.2, 5.0),
        ]
        points = []
        for angle, radius in zip((angle_1, angle_2, angle_3), radii):
            px = round(cx + math.cos(angle) * radius)
            py = round(cy + math.sin(angle) * radius)
            points.append((px, py))
        if len({points[0], points[1], points[2]}) < 3:
            continue
        gfx.draw.polygon(overlay, chip_color, points)

    # Screws/metal bits: metallic tiny T marks.
    screw_prob = (0.055, 0.12, 0.18)[max(0, min(2, tier))]
    screw_count = 1 if rng.random() < screw_prob else 0
    if tier >= 2 and rng.random() < 0.09:
        screw_count += 1
    for _ in range(screw_count):
        sx = rng.randrange(1, max(2, size - 1))
        sy = rng.randrange(1, max(2, size - 1))
        screw_color = (138, 146, 158, 180)
        orientation = rng.randrange(0, 4)
        if orientation == 0:  # up
            gfx.draw.line(
                overlay, screw_color, (sx - 1, sy - 1), (sx + 1, sy - 1), width=1
            )
            gfx.draw.line(overlay, screw_color, (sx, sy - 1), (sx, sy + 1), width=1)
        elif orientation == 1:  # right
            gfx.draw.line(
                overlay, screw_color, (sx + 1, sy - 1), (sx + 1, sy + 1), width=1
            )
            gfx.draw.line(overlay, screw_color, (sx - 1, sy), (sx + 1, sy), width=1)
        elif orientation == 2:  # down
            gfx.draw.line(
                overlay, screw_color, (sx - 1, sy + 1), (sx + 1, sy + 1), width=1
            )
            gfx.draw.line(overlay, screw_color, (sx, sy - 1), (sx, sy + 1), width=1)
        else:  # left
            gfx.draw.line(
                overlay, screw_color, (sx - 1, sy - 1), (sx - 1, sy + 1), width=1
            )
            gfx.draw.line(overlay, screw_color, (sx - 1, sy), (sx + 1, sy), width=1)

    _FLOOR_RUIN_TILE_CACHE[key] = overlay
    return overlay


def _build_moving_floor_pattern(
    direction: MovingFloorDirection,
    cell_size: int,
) -> gfx.Surface:
    pattern_size = cell_size * 2
    surface_out = gfx.Surface((pattern_size, pattern_size), gfx.SRCALPHA)
    thickness = 2
    line_color = MOVING_FLOOR_LINE_COLOR
    inset = max(2, int(cell_size * 0.12))
    min_corner = inset
    max_corner = cell_size - inset
    mid = cell_size // 2
    chevron_span = max(3, int(cell_size * 0.12))

    def _draw_chevron(origin_x: int, origin_y: int, center: int) -> None:
        if direction is MovingFloorDirection.UP:
            apex_y = center - chevron_span
            base_y = center + chevron_span
            points = [
                (origin_x + min_corner, origin_y + base_y),
                (origin_x + mid, origin_y + apex_y),
                (origin_x + max_corner, origin_y + base_y),
            ]
        elif direction is MovingFloorDirection.DOWN:
            apex_y = center + chevron_span
            base_y = center - chevron_span
            points = [
                (origin_x + min_corner, origin_y + base_y),
                (origin_x + mid, origin_y + apex_y),
                (origin_x + max_corner, origin_y + base_y),
            ]
        elif direction is MovingFloorDirection.RIGHT:
            apex_x = center + chevron_span
            base_x = center - chevron_span
            points = [
                (origin_x + base_x, origin_y + min_corner),
                (origin_x + apex_x, origin_y + mid),
                (origin_x + base_x, origin_y + max_corner),
            ]
        else:
            apex_x = center - chevron_span
            base_x = center + chevron_span
            points = [
                (origin_x + base_x, origin_y + min_corner),
                (origin_x + apex_x, origin_y + mid),
                (origin_x + base_x, origin_y + max_corner),
            ]

        gfx.draw.lines(surface_out, line_color, False, points, thickness)

    spacing = max(6, cell_size // 2)
    if direction in (MovingFloorDirection.UP, MovingFloorDirection.DOWN):
        for y in range(-spacing, pattern_size + spacing, spacing):
            _draw_chevron(0, 0, y)
    else:
        for x in range(-spacing, pattern_size + spacing, spacing):
            _draw_chevron(0, 0, x)
    return surface_out


def _get_puddle_tile_surface(
    *,
    cell_size: int,
    base_color: tuple[int, int, int],
    phase: int,
) -> gfx.Surface:
    key = (
        max(1, int(cell_size)),
        (int(base_color[0]), int(base_color[1]), int(base_color[2])),
        int(phase) % 12,
    )
    cached = _PUDDLE_TILE_CACHE.get(key)
    if cached is not None:
        return cached

    size = key[0]
    puddle_tile = gfx.Surface((size, size), gfx.SRCALPHA)
    tile_rect = puddle_tile.get_rect()

    gfx.draw.rect(puddle_tile, key[1], tile_rect)
    gfx.draw.rect(
        puddle_tile,
        get_puddle_wave_color(alpha=50),
        tile_rect,
        width=2,
    )

    draw_puddle_rings(
        puddle_tile,
        rect=tile_rect,
        phase=key[2],
        color=get_puddle_wave_color(alpha=PUDDLE_MOONLIGHT_ALPHA),
        width=2,
    )

    _PUDDLE_TILE_CACHE[key] = puddle_tile
    return puddle_tile


def _lerp_color(
    a: tuple[int, int, int], b: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def _int_rgb(color: Sequence[float]) -> tuple[int, int, int]:
    """Normalize an RGB triple to ints (cache keys and drawing colors)."""
    r, g, b = color
    return int(r), int(g), int(b)


def _get_pitfall_tile_surface(
    *,
    cell_size: int,
    top_open: bool,
    left_open: bool,
    right_open: bool,
    floor_color: tuple[int, int, int],
) -> gfx.Surface:
    """Build a pit tile seen from the same oblique angle as the walls.

    The far (north) inner wall shows as a dim face fading into the dark
    and the side walls as narrow soft shadows, so the hole reads as having
    depth without looking like a hard metal box.
    """
    size = max(1, int(cell_size))
    floor = _int_rgb(floor_color)
    key = (size, top_open, left_open, right_open, floor)
    cached = _PITFALL_TILE_CACHE.get(key)
    if cached is not None:
        return cached

    abyss = PITFALL_ABYSS_COLOR
    tile = gfx.Surface((size, size), gfx.SRCALPHA)
    tile.fill(abyss)

    edge_h = max(1, INTERNAL_WALL_BEVEL_DEPTH - PITFALL_EDGE_DEPTH_OFFSET)
    rim = PITFALL_SHADOW_RIM_COLOR

    # Far inner wall: a soft, dim face below the rim that sinks into the dark.
    if top_open:
        face_top = _lerp_color(rim, floor, 0.25)
        face_h = max(2, int(size * 0.35))
        for i in range(face_h):
            t = i / max(1, face_h - 1)
            color = _lerp_color(face_top, abyss, t)
            gfx.draw.line(tile, color, (0, edge_h + i), (size - 1, edge_h + i))

    # Side inner walls: narrow soft shadows.
    side_w = max(2, PITFALL_SHADOW_WIDTH)
    for i in range(side_w):
        t = i / max(1, side_w - 1)
        color = _lerp_color(rim, abyss, t)
        # Mitre the corner where a side wall meets the far wall.
        y0 = edge_h + i if top_open else 0
        if left_open:
            gfx.draw.line(tile, color, (i, y0), (i, size - 1))
        if right_open:
            gfx.draw.line(tile, color, (size - 1 - i, y0), (size - 1 - i, size - 1))

    # Rim of the far edge: metal lip with hazard-ish stripes.
    if top_open:
        gfx.draw.rect(tile, PITFALL_EDGE_METAL_COLOR, (0, 0, size, edge_h))
        for sx in range(-edge_h, size, PITFALL_EDGE_STRIPE_SPACING):
            gfx.draw.line(
                tile,
                PITFALL_EDGE_STRIPE_COLOR,
                (max(0, sx), 0),
                (min(size - 1, sx + edge_h), edge_h - 1),
                width=2,
            )

    _PITFALL_TILE_CACHE[key] = tile
    return tile


def _get_metal_tile_surface(*, cell_size: int, palette: Any) -> gfx.Surface:
    key = (
        max(1, int(cell_size)),
        _int_rgb(palette.metal_floor_base),
        _int_rgb(palette.metal_floor_line),
        _int_rgb(palette.metal_floor_highlight),
        _int_rgb(palette.metal_floor_hairline),
    )
    cached = _METAL_TILE_CACHE.get(key)
    if cached is not None:
        return cached
    size = key[0]
    metal_base = key[1]
    metal_line = key[2]
    metal_highlight = key[3]
    metal_hairline = key[4]
    tile = gfx.Surface((size, size), gfx.SRCALPHA)
    tile.fill(metal_base)

    frame_color = (
        max(0, int(metal_base[0] * 0.70)),
        max(0, int(metal_base[1] * 0.70)),
        max(0, int(metal_base[2] * 0.70)),
    )
    inset = max(2, size // 8)
    panel_rect = Rect(
        inset, inset, max(1, size - inset * 2), max(1, size - inset * 2)
    )
    gfx.draw.rect(tile, frame_color, tile.get_rect(), width=max(1, size // 14))

    overlay = gfx.Surface((size, size), gfx.SRCALPHA)
    base_step = max(5, size // 4)
    rhythm = [
        base_step,
        max(3, base_step - 2),
        base_step + 1,
        max(4, base_step - 1),
    ]
    sx = panel_rect.left - panel_rect.height
    i = 0
    while sx <= panel_rect.right + panel_rect.height:
        start = (sx, panel_rect.bottom)
        end = (sx + panel_rect.height, panel_rect.top)
        gfx.draw.line(
            overlay,
            metal_highlight,
            start,
            end,
            width=max(1, size // 18),
        )
        gfx.draw.line(
            overlay,
            metal_line,
            (start[0] + 1, start[1]),
            (end[0] + 1, end[1]),
            width=1,
        )
        sx += rhythm[i % len(rhythm)]
        i += 1

    mask = gfx.Surface((size, size), gfx.SRCALPHA)
    gfx.draw.rect(mask, (255, 255, 255, 255), panel_rect)
    overlay.blit(mask, (0, 0), special_flags=gfx.BLEND_RGBA_MULT)
    tile.blit(overlay, (0, 0))

    # Subtle top-left specular band to match reinforced-wall metallic feel.
    band = gfx.Surface((max(2, size // 3), max(2, size // 10)), gfx.SRCALPHA)
    band.fill((*metal_hairline, 44))
    tile.blit(band, (inset + 1, inset + 1))

    _METAL_TILE_CACHE[key] = tile
    return tile


def _scale_rgb(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, round(color[0] * factor))),
        max(0, min(255, round(color[1] * factor))),
        max(0, min(255, round(color[2] * factor))),
    )


def _fire_brightness_for_flashlights(flashlight_count: int) -> float:
    count = max(0, int(flashlight_count))
    if count <= 0:
        return 1.4
    brightness = 1.0 - (0.12 * min(count - 1, 3))
    if count > 4:
        brightness -= 0.03 * (count - 4)
    return max(0.5, brightness)


def _get_fire_tile_surface(
    *,
    cell_size: int,
    phase: int,
    palette: Any,
    flashlight_count: int,
) -> gfx.Surface:
    brightness_factor = _fire_brightness_for_flashlights(flashlight_count)
    brightness_key = round(brightness_factor * 100)
    key = (
        max(1, int(cell_size)),
        int(phase) % 3,
        _int_rgb(palette.fire_floor_base),
        _int_rgb(palette.fire_glass_base),
        _int_rgb(palette.fire_grate_edge),
        brightness_key,
    )
    cached = _FIRE_TILE_CACHE.get(key)
    if cached is not None:
        return cached
    size = key[0]
    fire_base = _scale_rgb(key[2], brightness_factor)
    fire_glass_base = key[3]
    fire_grate_edge = key[4]
    flame_colors = tuple(
        _scale_rgb(color, brightness_factor) for color in FIRE_FLOOR_FLAME_COLORS
    )
    tile = gfx.Surface((size, size), gfx.SRCALPHA)
    pulse = key[1]

    # Molten base under the grate.
    tile.fill(fire_base)
    band_h = max(3, size // 6)
    for row in range(0, size, band_h):
        color = flame_colors[(row // band_h + pulse) % len(flame_colors)]
        glow_rect = Rect(0, row, size, min(band_h + 1, size - row))
        gfx.draw.rect(tile, color, glow_rect)
    for idx, color in enumerate(flame_colors):
        ember_w = max(2, int(size * (0.18 + idx * 0.03)))
        ember_h = max(2, int(size * (0.12 + idx * 0.02)))
        ox = (idx * (size // 3) + pulse * 2) % max(1, size - ember_w)
        oy = ((idx + pulse) * (size // 4)) % max(1, size - ember_h)
        gfx.draw.ellipse(tile, color, Rect(ox, oy, ember_w, ember_h))

    # Dark tempered-glass grate overlay.
    grate = gfx.Surface((size, size), gfx.SRCALPHA)
    grate.fill((*fire_glass_base, 232))
    # Keep the fire-grate pattern coarser than before so it balances better
    # against surrounding floor tiles at common cell sizes.
    slot_step = max(8, size // 3)
    diamond_r = max(2, int(slot_step // 2.3))
    row_index = 0
    for cy in range(slot_step // 2, size, slot_step):
        row_offset = (slot_step // 2) if (row_index % 2 == 1) else 0
        start_x = (slot_step // 2) - row_offset
        for cx in range(start_x, size + slot_step, slot_step):
            if cx < -diamond_r or cx > size + diamond_r:
                continue
            points = [
                (cx, cy - diamond_r),
                (cx + diamond_r, cy),
                (cx, cy + diamond_r),
                (cx - diamond_r, cy),
            ]
            gfx.draw.polygon(grate, (0, 0, 0, 0), points)
            gfx.draw.polygon(grate, (*fire_glass_base, 244), points, width=1)
        row_index += 1
    gfx.draw.rect(grate, fire_grate_edge, grate.get_rect(), width=max(1, size // 14))
    tile.blit(grate, (0, 0))

    _FIRE_TILE_CACHE[key] = tile
    return tile


def _draw_play_area(
    screen: gfx.Surface,
    apply_rect: Callable[[Rect], Rect],
    view_world: Rect,
    assets: RenderAssets,
    palette: Any,
    field_rect: WorldRect,
    outside_cells: set[tuple[int, int]],
    fall_spawn_cells: set[tuple[int, int]],
    pitfall_cells: set[tuple[int, int]],
    fire_floor_cells: set[tuple[int, int]],
    metal_floor_cells: set[tuple[int, int]],
    puddle_cells: set[tuple[int, int]],
    moving_floor_cells: dict[tuple[int, int], MovingFloorDirection],
    floor_ruin_cells: dict[tuple[int, int], int],
    electrified_cells: set[tuple[int, int]],
    cell_size: int,
    stage_number: int,
    *,
    elapsed_ms: int,
    flashlight_count: int = 0,
) -> tuple[int, int, int, int, set[tuple[int, int]]]:
    grid_snap = assets.internal_wall_grid_snap
    xs, ys, xe, ye = (
        field_rect.left,
        field_rect.top,
        field_rect.right,
        field_rect.bottom,
    )
    xs //= grid_snap
    ys //= grid_snap
    xe //= grid_snap
    ye //= grid_snap

    play_area_rect = Rect(
        xs * grid_snap,
        ys * grid_snap,
        (xe - xs) * grid_snap,
        (ye - ys) * grid_snap,
    )
    play_area_screen_rect = apply_rect(play_area_rect)
    gfx.draw.rect(screen, palette.floor_primary, play_area_screen_rect)
    margin = grid_snap * 2
    view_world.inflate_ip(margin * 2, margin * 2)
    min_world_x = max(xs * grid_snap, view_world.left)
    max_world_x = min(xe * grid_snap, view_world.right)
    min_world_y = max(ys * grid_snap, view_world.top)
    max_world_y = min(ye * grid_snap, view_world.bottom)
    start_x = max(xs, int(min_world_x // grid_snap))
    end_x = min(xe, math.ceil(max_world_x / grid_snap))
    start_y = max(ys, int(min_world_y // grid_snap))
    end_y = min(ye, math.ceil(max_world_y / grid_snap))

    base_offset_px = (elapsed_ms / 1000.0) * MOVING_FLOOR_SPEED * FPS
    pattern_cache: dict[MovingFloorDirection, gfx.Surface] = {}
    screen_rect = screen.get_rect()

    for y in range(start_y, end_y):
        for x in range(start_x, end_x):
            if (x, y) in outside_cells:
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if sr.colliderect(screen_rect):
                    outside_color = _int_rgb(palette.outside)
                    if _uses_grass(outside_color):
                        screen.blit(
                            _get_grass_tile_surface(grid_snap, outside_color),
                            sr.topleft,
                        )
                    else:
                        gfx.draw.rect(screen, outside_color, sr)
                continue

            direction = moving_floor_cells.get((x, y))
            if direction is not None:
                use_secondary = ((x // 2) + (y // 2)) % 2 == 0
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if sr.colliderect(screen_rect):
                    if (x, y) in fall_spawn_cells:
                        color = (
                            palette.fall_zone_secondary
                            if use_secondary
                            else palette.fall_zone_primary
                        )
                        gfx.draw.rect(screen, color, sr)
                    elif use_secondary:
                        gfx.draw.rect(screen, palette.floor_secondary, sr)
                    inset = 4
                    inner_rect = sr.inflate(-2 * inset, -2 * inset)
                    gfx.draw.rect(screen, MOVING_FLOOR_TILE_COLOR, inner_rect)
                    pattern = pattern_cache.get(direction)
                    if pattern is None:
                        pattern = _build_moving_floor_pattern(direction, grid_snap)
                        pattern_cache[direction] = pattern
                    signed_offset = (
                        base_offset_px
                        if direction
                        in (MovingFloorDirection.UP, MovingFloorDirection.LEFT)
                        else -base_offset_px
                    )
                    offset_px = int(signed_offset % grid_snap)
                    clip_prev = screen.get_clip()
                    screen.set_clip(inner_rect)
                    if direction in (
                        MovingFloorDirection.UP,
                        MovingFloorDirection.DOWN,
                    ):
                        blit_pos = (sr.left, sr.top - offset_px)
                    else:
                        blit_pos = (sr.left - offset_px, sr.top)
                    screen.blit(pattern, blit_pos)
                    screen.set_clip(clip_prev)
                    border_rect = inner_rect
                    gfx.draw.rect(
                        screen,
                        MOVING_FLOOR_BORDER_COLOR,
                        border_rect,
                        width=3,
                        border_radius=4,
                    )
                continue

            if (x, y) in pitfall_cells:
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if not sr.colliderect(screen_rect):
                    continue
                tile = _get_pitfall_tile_surface(
                    cell_size=grid_snap,
                    top_open=(x, y - 1) not in pitfall_cells,
                    left_open=(x - 1, y) not in pitfall_cells,
                    right_open=(x + 1, y) not in pitfall_cells,
                    floor_color=palette.floor_primary,
                )
                screen.blit(tile, sr.topleft)

                continue

            if (x, y) in fire_floor_cells:
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if sr.colliderect(screen_rect):
                    phase = ((elapsed_ms // 360) + x + y) % 3
                    fire_tile = _get_fire_tile_surface(
                        cell_size=grid_snap,
                        phase=phase,
                        palette=palette,
                        flashlight_count=flashlight_count,
                    )
                    screen.blit(fire_tile, sr.topleft)
                    border_color = (
                        palette.fall_zone_primary
                        if (x, y) in fall_spawn_cells
                        else palette.floor_primary
                    )
                    gfx.draw.rect(screen, border_color, sr, width=1)
                continue

            if (x, y) in metal_floor_cells:
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if sr.colliderect(screen_rect):
                    metal_tile = _get_metal_tile_surface(
                        cell_size=grid_snap,
                        palette=palette,
                    )
                    screen.blit(metal_tile, sr.topleft)
                    border_color = (
                        palette.fall_zone_primary
                        if (x, y) in fall_spawn_cells
                        else palette.floor_primary
                    )
                    gfx.draw.rect(screen, border_color, sr, width=1)
                continue

            use_secondary = ((x // 2) + (y // 2)) % 2 == 0
            if (x, y) in fall_spawn_cells:
                base_color = (
                    palette.fall_zone_secondary
                    if use_secondary
                    else palette.fall_zone_primary
                )
            elif use_secondary:
                base_color = palette.floor_secondary
            else:
                base_color = palette.floor_primary

            if (x, y) in puddle_cells:
                lx, ly = (
                    x * grid_snap,
                    y * grid_snap,
                )
                r = Rect(
                    lx,
                    ly,
                    grid_snap,
                    grid_snap,
                )
                sr = apply_rect(r)
                if sr.colliderect(screen_rect):
                    puddle_tile = _get_puddle_tile_surface(
                        cell_size=grid_snap,
                        base_color=base_color,
                        phase=get_puddle_phase(
                            elapsed_ms,
                            x,
                            y,
                            cycle_ms=PUDDLE_MOONLIGHT_CYCLE_MS,
                        ),
                    )
                    screen.blit(puddle_tile, sr.topleft)
                continue

            if (x, y) in fall_spawn_cells:
                color = (
                    palette.fall_zone_secondary
                    if use_secondary
                    else palette.fall_zone_primary
                )
            elif use_secondary:
                color = palette.floor_secondary
            else:
                color = palette.floor_primary
            lx, ly = (x * grid_snap, y * grid_snap)
            r = Rect(lx, ly, grid_snap, grid_snap)
            sr = apply_rect(r)
            if sr.colliderect(screen_rect):
                if use_secondary or (x, y) in fall_spawn_cells:
                    gfx.draw.rect(screen, color, sr)
                # Skip very bright white tiles (studio/export margins) to avoid noisy overlays.
                if ((x + y) % 2 == 0) and min(color) < 245:
                    barcode_overlay = _get_floor_barcode_overlay_tile(
                        cell_size=grid_snap,
                        base_color=(
                            int(color[0]),
                            int(color[1]),
                            int(color[2]),
                        ),
                        stage_number=stage_number,
                    )
                    screen.blit(barcode_overlay, sr.topleft)
                # Floor ruin dressing: visual-only overlay for normal/fall-spawn floor tiles.
                variant = floor_ruin_cells.get((x, y))
                if variant is not None:
                    clutter_tier = _floor_clutter_tier_for_cell(
                        x=x, y=y, xs=xs, ys=ys, xe=xe, ye=ye
                    )
                    ruin_overlay = _get_floor_ruin_overlay_tile(
                        cell_size=grid_snap,
                        base_color=(
                            int(color[0]),
                            int(color[1]),
                            int(color[2]),
                        ),
                        wall_color=(
                            int(palette.inner_wall[0]),
                            int(palette.inner_wall[1]),
                            int(palette.inner_wall[2]),
                        ),
                        tier=clutter_tier,
                        variant=variant,
                    )
                    screen.blit(ruin_overlay, sr.topleft)

    if cell_size > 0 and electrified_cells:
        for cell_x, cell_y in electrified_cells:
            world_rect = Rect(
                cell_x * cell_size,
                cell_y * cell_size,
                cell_size,
                cell_size,
            )
            sr = apply_rect(world_rect)
            if sr.colliderect(screen_rect):
                inner_rect = sr.inflate(-2, -2)
                if inner_rect.width > 0 and inner_rect.height > 0:
                    overlay = gfx.Surface(
                        (inner_rect.width, inner_rect.height), gfx.SRCALPHA
                    )
                    overlay.fill(
                        (
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[0],
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[1],
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[2],
                            ELECTRIFIED_FLOOR_OVERLAY_ALPHA,
                        )
                    )
                    screen.blit(overlay, inner_rect.topleft)
                if sr.width > 0 and sr.height > 0:
                    border_surface = gfx.Surface(
                        (sr.width, sr.height), gfx.SRCALPHA
                    )
                    gfx.draw.rect(
                        border_surface,
                        (
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[0],
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[1],
                            ELECTRIFIED_FLOOR_ACCENT_COLOR[2],
                            ELECTRIFIED_FLOOR_BORDER_ALPHA,
                        ),
                        border_surface.get_rect(),
                        width=1,
                    )
                    screen.blit(border_surface, sr.topleft)

    return xs, ys, xe, ye, outside_cells


def _draw_footprints(
    screen: gfx.Surface,
    apply_rect: Callable[[Rect], Rect],
    assets: RenderAssets,
    footprints: list[Footprint],
    *,
    config: dict[str, Any],
    now_ms: int,
    visible_rect: Rect | None = None,
) -> None:
    if not config.get("footprints", {}).get("enabled", True) or not footprints:
        return
    now = now_ms
    radius = assets.footprint_radius
    cull_rect = (
        visible_rect if visible_rect is not None else screen.get_rect().inflate(30, 30)
    )
    origin = apply_rect(Rect(0, 0, 0, 0))
    ox, oy = origin.x, origin.y
    left = cull_rect.left - radius
    right = cull_rect.right + radius
    top = cull_rect.top - radius
    bottom = cull_rect.bottom + radius
    lifetime = assets.footprint_lifetime_ms
    min_fade = assets.footprint_min_fade
    base_r, base_g, base_b = FOOTPRINT_COLOR
    for fp in footprints:
        if not fp.visible:
            continue
        sx = fp.pos[0] + ox
        sy = fp.pos[1] + oy
        if sx < left or sx > right or sy < top or sy > bottom:
            continue
        age = now - fp.time
        fade = max(1.0 - (age / lifetime), min_fade)
        color = (
            max(0, min(255, int(base_r * fade))),
            max(0, min(255, int(base_g * fade))),
            max(0, min(255, int(base_b * fade))),
        )
        gfx.draw.circle(screen, color, (sx, sy), radius)
