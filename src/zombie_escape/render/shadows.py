from __future__ import annotations

import math
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFilter

from ..engine import gfx
from ..engine.rect import Rect
from ..entities.base import RectSprite
from ..entities_constants import JUMP_SHADOW_OFFSET
from ..entity_group import EntityGroup
from ..render_constants import (
    ENTITY_SHADOW_ALPHA,
    ENTITY_SHADOW_EDGE_SOFTNESS,
    FLASHLIGHT_FOG_SCALE_ONE,
    FLASHLIGHT_FOG_SCALE_THREE,
    FLASHLIGHT_FOG_SCALE_TWO,
    FOG_RADIUS_SCALE,
    FOV_RADIUS,
    SHADOW_MIN_RATIO,
    SHADOW_OVERSAMPLE,
    SHADOW_RADIUS_RATIO,
    SHADOW_STEPS,
)

_SHADOW_TILE_CACHE: dict[tuple[int, int, float], gfx.Surface] = {}
_SHADOW_LAYER_CACHE: dict[tuple[int, int], gfx.Surface] = {}
_SHADOW_CIRCLE_CACHE: dict[tuple[int, int, float], gfx.Surface] = {}
_SHADOW_RECT_CACHE: dict[tuple[int, int, int, float], gfx.Surface] = {}
RectTransformer = Callable[[Rect], Rect]


def _get_shadow_cell_surface(
    cell_size: int,
    alpha: int,
    *,
    edge_softness: float = 0.35,
) -> gfx.Surface:
    key = (max(1, cell_size), max(0, min(255, alpha)), edge_softness)
    if key in _SHADOW_TILE_CACHE:
        return _SHADOW_TILE_CACHE[key]
    size = key[0]
    oversample = SHADOW_OVERSAMPLE
    render_size = size * oversample
    render_surf = gfx.Surface((render_size, render_size), gfx.SRCALPHA)
    base_alpha = key[1]
    if edge_softness <= 0:
        render_surf.fill((0, 0, 0, base_alpha))
        if oversample > 1:
            surf = gfx.transform.smoothscale(render_surf, (size, size))
        else:
            surf = render_surf
        _SHADOW_TILE_CACHE[key] = surf
        return surf

    softness = max(0.0, min(1.0, edge_softness))
    fade_band = max(1, int(render_size * softness))
    base_radius = max(1, int(render_size * SHADOW_RADIUS_RATIO))

    render_surf.fill((0, 0, 0, 0))
    steps = SHADOW_STEPS
    min_ratio = SHADOW_MIN_RATIO
    for idx in range(steps):
        t = idx / (steps - 1) if steps > 1 else 1.0
        inset = int(fade_band * t)
        rect_size = render_size - inset * 2
        if rect_size <= 0:
            continue
        radius = max(0, base_radius - inset)
        layer_alpha = int(base_alpha * (min_ratio + (1.0 - min_ratio) * t))
        gfx.draw.rect(
            render_surf,
            (0, 0, 0, layer_alpha),
            Rect(inset, inset, rect_size, rect_size),
            border_radius=radius,
        )

    if oversample > 1:
        surf = gfx.transform.smoothscale(render_surf, (size, size))
    else:
        surf = render_surf
    _SHADOW_TILE_CACHE[key] = surf
    return surf


def _get_shadow_layer(size: tuple[int, int]) -> gfx.Surface:
    key = (max(1, size[0]), max(1, size[1]))
    if key in _SHADOW_LAYER_CACHE:
        return _SHADOW_LAYER_CACHE[key]
    layer = gfx.Surface(key, gfx.SRCALPHA)
    _SHADOW_LAYER_CACHE[key] = layer
    return layer


def _get_shadow_circle_surface(
    radius: int,
    alpha: int,
    *,
    edge_softness: float = 0.12,
) -> gfx.Surface:
    key = (max(1, radius), max(0, min(255, alpha)), edge_softness)
    if key in _SHADOW_CIRCLE_CACHE:
        return _SHADOW_CIRCLE_CACHE[key]
    radius = key[0]
    oversample = SHADOW_OVERSAMPLE
    render_radius = radius * oversample
    render_size = render_radius * 2
    render_surf = gfx.Surface((render_size, render_size), gfx.SRCALPHA)
    base_alpha = key[1]
    if edge_softness <= 0:
        gfx.draw.circle(
            render_surf,
            (0, 0, 0, base_alpha),
            (render_radius, render_radius),
            render_radius,
        )
        if oversample > 1:
            surf = gfx.transform.smoothscale(render_surf, (radius * 2, radius * 2))
        else:
            surf = render_surf
        _SHADOW_CIRCLE_CACHE[key] = surf
        return surf

    softness = max(0.0, min(1.0, edge_softness))
    fade_band = max(1, int(render_radius * softness))
    steps = SHADOW_STEPS
    min_ratio = SHADOW_MIN_RATIO
    render_surf.fill((0, 0, 0, 0))
    for idx in range(steps):
        t = idx / (steps - 1) if steps > 1 else 1.0
        inset = int(fade_band * t)
        circle_radius = render_radius - inset
        if circle_radius <= 0:
            continue
        layer_alpha = int(base_alpha * (min_ratio + (1.0 - min_ratio) * t))
        gfx.draw.circle(
            render_surf,
            (0, 0, 0, layer_alpha),
            (render_radius, render_radius),
            circle_radius,
        )

    if oversample > 1:
        surf = gfx.transform.smoothscale(render_surf, (radius * 2, radius * 2))
    else:
        surf = render_surf
    _SHADOW_CIRCLE_CACHE[key] = surf
    return surf


def _get_shadow_rect_surface(
    width: int,
    height: int,
    alpha: int,
    *,
    edge_softness: float = 0.12,
) -> gfx.Surface:
    key = (
        max(1, int(width)),
        max(1, int(height)),
        max(0, min(255, int(alpha))),
        edge_softness,
    )
    if key in _SHADOW_RECT_CACHE:
        return _SHADOW_RECT_CACHE[key]
    w = key[0]
    h = key[1]
    oversample = SHADOW_OVERSAMPLE
    rw = w * oversample
    rh = h * oversample
    render_surf = gfx.Surface((rw, rh), gfx.SRCALPHA)
    base_alpha = key[2]
    if edge_softness <= 0:
        render_surf.fill((0, 0, 0, 0))
        radius = max(1, int(min(rw, rh) * SHADOW_RADIUS_RATIO))
        gfx.draw.rect(
            render_surf,
            (0, 0, 0, base_alpha),
            render_surf.get_rect(),
            border_radius=radius,
        )
        if oversample > 1:
            surf = gfx.transform.smoothscale(render_surf, (w, h))
        else:
            surf = render_surf
        _SHADOW_RECT_CACHE[key] = surf
        return surf

    softness = max(0.0, min(1.0, edge_softness))
    fade_band = max(1, int(min(rw, rh) * softness))
    base_radius = max(1, int(min(rw, rh) * SHADOW_RADIUS_RATIO))
    steps = SHADOW_STEPS
    min_ratio = SHADOW_MIN_RATIO
    render_surf.fill((0, 0, 0, 0))
    for idx in range(steps):
        t = idx / (steps - 1) if steps > 1 else 1.0
        inset = int(fade_band * t)
        draw_w = rw - inset * 2
        draw_h = rh - inset * 2
        if draw_w <= 0 or draw_h <= 0:
            continue
        radius = max(0, base_radius - inset)
        layer_alpha = int(base_alpha * (min_ratio + (1.0 - min_ratio) * t))
        gfx.draw.rect(
            render_surf,
            (0, 0, 0, layer_alpha),
            Rect(inset, inset, draw_w, draw_h),
            border_radius=radius,
        )
    if oversample > 1:
        surf = gfx.transform.smoothscale(render_surf, (w, h))
    else:
        surf = render_surf
    _SHADOW_RECT_CACHE[key] = surf
    return surf


def _entity_shadow_surface_and_offset_basis(
    entity: RectSprite,
    *,
    alpha: int,
    edge_softness: float,
    shadow_radius_override: int | None = None,
) -> tuple[gfx.Surface, float] | None:
    if getattr(entity, "carried_by", None) is not None:
        return None  # The carrier already casts the shared shadow.
    shape = str(getattr(entity, "shadow_shape", "circle")).lower()
    if shape == "rect":
        shadow_size_raw = getattr(entity, "shadow_size", None)
        width = 0
        height = 0
        if (
            isinstance(shadow_size_raw, tuple)
            and len(shadow_size_raw) == 2
            and shadow_size_raw[0] is not None
            and shadow_size_raw[1] is not None
        ):
            width = int(shadow_size_raw[0])
            height = int(shadow_size_raw[1])
        elif shadow_size_raw is not None:
            size = int(shadow_size_raw)
            width = size
            height = size
        if width <= 0 or height <= 0:
            if shadow_radius_override is not None:
                diameter = max(0, int(shadow_radius_override)) * 2
                width = diameter
                height = diameter
            else:
                radius_raw = getattr(entity, "shadow_radius", None)
                if radius_raw is not None:
                    diameter = max(0, int(radius_raw)) * 2
                    width = diameter
                    height = diameter
        if width <= 0 or height <= 0:
            width = max(1, int(entity.rect.width))
            height = max(1, int(entity.rect.height))
        surface_to_draw = _get_shadow_rect_surface(
            width,
            height,
            alpha,
            edge_softness=edge_softness,
        )
        return surface_to_draw, (max(width, height) * 0.5)

    if shadow_radius_override is not None:
        radius = max(0, int(shadow_radius_override))
    else:
        radius_raw = getattr(entity, "shadow_radius", None)
        if radius_raw is None:
            return None
        radius = max(0, int(radius_raw))
    if radius <= 0:
        return None
    surface_to_draw = _get_shadow_circle_surface(
        radius,
        alpha,
        edge_softness=edge_softness,
    )
    return surface_to_draw, float(radius)


_WALL_SHADOW_CHUNK = 256


# Blur radius of the wall occlusion, in world pixels.
_WALL_OCCLUSION_BLUR = 9


class _WallShadowCache:
    """Ambient-occlusion style darkening of floor next to walls, in chunks.

    The wall footprint is blurred, so floor darkens with the amount of wall
    around it: a straight wall leaves an even band and an inner corner, with
    wall on two sides, gets darker still. It does not follow the light, so
    each chunk is drawn once and copied every frame. Chunks are dropped when
    a wall is destroyed or a steel beam is revealed.
    """

    def __init__(self) -> None:
        self.signature: tuple[int, ...] = ()
        self.cells: set[tuple[int, int]] = set()
        self.chunks: dict[tuple[int, int], gfx.Surface | None] = {}

    def refresh(
        self,
        wall_cells: set[tuple[int, int]],
        steel_beam_cells: set[tuple[int, int]] | None,
        cell_size: int,
    ) -> None:
        # Layout only ever discards walls and adds beams, so sizes suffice.
        signature = (
            id(wall_cells),
            len(wall_cells),
            len(steel_beam_cells or ()),
            cell_size,
        )
        if signature == self.signature:
            return
        self.signature = signature
        self.cells = set(wall_cells)
        if steel_beam_cells:
            self.cells.update(steel_beam_cells)
        self.chunks.clear()

    def chunk(self, cx: int, cy: int, cell_size: int, alpha: int) -> gfx.Surface | None:
        key = (cx, cy)
        if key in self.chunks:
            return self.chunks[key]
        size = _WALL_SHADOW_CHUNK
        margin = _WALL_OCCLUSION_BLUR * 3
        left, top = cx * size - margin, cy * size - margin
        span = size + 2 * margin
        footprint = Image.new("L", (span, span))
        pen = ImageDraw.Draw(footprint)
        found = False
        for gx in range(left // cell_size, (left + span) // cell_size + 1):
            for gy in range(top // cell_size, (top + span) // cell_size + 1):
                if (gx, gy) in self.cells:
                    x, y = gx * cell_size - left, gy * cell_size - top
                    pen.rectangle((x, y, x + cell_size - 1, y + cell_size - 1), 255)
                    found = True
        surface: gfx.Surface | None = None
        if found:
            blurred = footprint.filter(ImageFilter.GaussianBlur(_WALL_OCCLUSION_BLUR))
            cover = blurred.crop((margin, margin, margin + size, margin + size))
            # A gentle curve: the wall edge (half covered) reads clearly and
            # inner corners (three quarters covered) go darker still.
            ramp = [round(alpha * (v / 255) ** 0.8) for v in range(256)]
            shade = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            shade.putalpha(cover.point(ramp))
            surface = gfx.Surface.from_image(shade)
        self.chunks[key] = surface
        return surface


_WALL_SHADOW_CACHE = _WallShadowCache()


def _draw_wall_shadows(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    *,
    wall_cells: set[tuple[int, int]],
    steel_beam_cells: set[tuple[int, int]] | None,
    outer_wall_cells: set[tuple[int, int]] | None,
    cell_size: int,
    light_source_pos: tuple[float, float] | None,
    alpha: int = 200,
) -> bool:
    """Copy the cached wall shadow chunks under the view into ``shadow_layer``.

    Must run first on a cleared layer: chunks are copied, not blended.
    """
    if not wall_cells or cell_size <= 0 or light_source_pos is None:
        return False
    cache = _WALL_SHADOW_CACHE
    # Outer walls count too, so the corners of the map darken as well.
    del outer_wall_cells
    cache.refresh(wall_cells, steel_beam_cells, cell_size)
    if not cache.cells:
        return False
    # World position of the layer's top-left corner.
    origin = apply_rect(Rect(0, 0, 0, 0))
    view_x, view_y = -origin.x, -origin.y
    width, height = shadow_layer.get_size()
    size = _WALL_SHADOW_CHUNK
    drew = False
    target = shadow_layer.image
    for cy in range(view_y // size, (view_y + height - 1) // size + 1):
        for cx in range(view_x // size, (view_x + width - 1) // size + 1):
            chunk = cache.chunk(cx, cy, cell_size, alpha)
            if chunk is not None:
                # Chunks never overlap, so a plain copy replaces compositing.
                target.paste(chunk.image, (cx * size - view_x, cy * size - view_y))
                drew = True
    if drew:
        shadow_layer._touch()
    return drew


def _draw_entity_shadows(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    all_sprites: EntityGroup,
    *,
    light_source_pos: tuple[float, float] | None,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    flashlight_count: int = 0,
    alpha: int = ENTITY_SHADOW_ALPHA,
) -> bool:
    if light_source_pos is None:
        return False
    if cell_size <= 0:
        outside_cells = None
    screen_rect = _expanded_shadow_screen_rect(
        shadow_layer.get_rect(),
        flashlight_count,
    )
    px, py = light_source_pos
    drew = False
    for entity in all_sprites:
        if not entity.alive():
            continue
        shadow_data = _entity_shadow_surface_and_offset_basis(
            entity,
            alpha=alpha,
            edge_softness=ENTITY_SHADOW_EDGE_SOFTNESS,
        )
        if shadow_data is None:
            continue
        surface_to_draw, offset_basis = shadow_data
        if outside_cells:
            cell = (
                int(entity.rect.centerx // cell_size),
                int(entity.rect.centery // cell_size),
            )
            if cell in outside_cells:
                continue
        cx, cy = entity.rect.center
        dx = cx - px
        dy = cy - py
        dist = math.hypot(dx, dy)
        offset_scale = max(0.0, float(getattr(entity, "shadow_offset_scale", 1.0)))
        offset_dist = max(1.0, offset_basis * 0.6) * offset_scale
        if dist > 0.001:
            scale = offset_dist / dist
            offset_x = dx * scale
            offset_y = dy * scale
        else:
            offset_x = 0.0
            offset_y = 0.0

        jump_dy = 0.0
        if getattr(entity, "is_jumping", False):
            jump_dy = JUMP_SHADOW_OFFSET

        shadow_rect = surface_to_draw.get_rect(
            center=(int(cx + offset_x), int(cy + offset_y + jump_dy))
        )
        shadow_screen_rect = apply_rect(shadow_rect)
        if not shadow_screen_rect.colliderect(screen_rect):
            continue
        shadow_layer.blit(
            surface_to_draw,
            shadow_screen_rect.topleft,
            special_flags=gfx.BLEND_RGBA_MAX,
        )
        drew = True
    return drew


def _draw_entity_drop_shadows(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    all_sprites: EntityGroup,
    *,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    flashlight_count: int = 0,
    alpha: int = ENTITY_SHADOW_ALPHA,
) -> bool:
    if cell_size <= 0:
        outside_cells = None
    screen_rect = _expanded_shadow_screen_rect(
        shadow_layer.get_rect(),
        flashlight_count,
    )
    drew = False
    for entity in all_sprites:
        if not entity.alive():
            continue
        shadow_data = _entity_shadow_surface_and_offset_basis(
            entity,
            alpha=alpha,
            edge_softness=ENTITY_SHADOW_EDGE_SOFTNESS,
        )
        if shadow_data is None:
            continue
        surface_to_draw, _offset_basis = shadow_data
        if outside_cells:
            cell = (
                int(entity.rect.centerx // cell_size),
                int(entity.rect.centery // cell_size),
            )
            if cell in outside_cells:
                continue
        cx, cy = entity.rect.center

        jump_dy = 0.0
        if getattr(entity, "is_jumping", False):
            jump_dy = JUMP_SHADOW_OFFSET

        shadow_rect = surface_to_draw.get_rect(center=(int(cx), int(cy + jump_dy)))
        shadow_screen_rect = apply_rect(shadow_rect)
        if not shadow_screen_rect.colliderect(screen_rect):
            continue
        shadow_layer.blit(
            surface_to_draw,
            shadow_screen_rect.topleft,
            special_flags=gfx.BLEND_RGBA_MAX,
        )
        drew = True
    return drew


def draw_entity_shadows_by_mode(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    all_sprites: EntityGroup,
    *,
    dawn_shadow_mode: bool,
    light_source_pos: tuple[float, float] | None,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    flashlight_count: int = 0,
    alpha: int = ENTITY_SHADOW_ALPHA,
) -> bool:
    if dawn_shadow_mode:
        return _draw_entity_drop_shadows(
            shadow_layer,
            apply_rect,
            all_sprites,
            outside_cells=outside_cells,
            cell_size=cell_size,
            flashlight_count=flashlight_count,
            alpha=alpha,
        )
    return _draw_entity_shadows(
        shadow_layer,
        apply_rect,
        all_sprites,
        light_source_pos=light_source_pos,
        outside_cells=outside_cells,
        cell_size=cell_size,
        flashlight_count=flashlight_count,
        alpha=alpha,
    )


def _expanded_shadow_screen_rect(
    screen_rect: Rect,
    flashlight_count: int,
) -> Rect:
    count = max(0, int(flashlight_count))
    if count <= 0:
        scale = FOG_RADIUS_SCALE
    elif count == 1:
        scale = FLASHLIGHT_FOG_SCALE_ONE
    elif count == 2:
        scale = FLASHLIGHT_FOG_SCALE_TWO
    else:
        scale = FLASHLIGHT_FOG_SCALE_THREE
    extra_scale = max(0.0, scale - FOG_RADIUS_SCALE)
    margin = int(FOV_RADIUS * extra_scale)
    if margin <= 0:
        return screen_rect
    return screen_rect.inflate(margin * 2, margin * 2)


def _draw_single_entity_shadow(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    *,
    entity: RectSprite | None,
    light_source_pos: tuple[float, float] | None,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    shadow_radius: int | None,
    alpha: int,
    edge_softness: float = ENTITY_SHADOW_EDGE_SOFTNESS,
    offset_scale: float | None = None,
) -> bool:
    if entity is None or not entity.alive() or light_source_pos is None:
        return False
    shadow_data = _entity_shadow_surface_and_offset_basis(
        entity,
        alpha=alpha,
        edge_softness=edge_softness,
        shadow_radius_override=shadow_radius,
    )
    if shadow_data is None:
        return False
    shadow_surface, offset_basis = shadow_data
    if outside_cells and cell_size > 0:
        cell = (
            int(entity.rect.centerx // cell_size),
            int(entity.rect.centery // cell_size),
        )
        if cell in outside_cells:
            return False
    screen_rect = shadow_layer.get_rect()
    px, py = light_source_pos
    cx, cy = entity.rect.center
    dx = cx - px
    dy = cy - py
    dist = math.hypot(dx, dy)
    if offset_scale is None:
        offset_scale = float(getattr(entity, "shadow_offset_scale", 1.0))
    offset_dist = max(1.0, offset_basis * 0.6) * max(0.0, offset_scale)
    if dist > 0.001:
        scale = offset_dist / dist
        offset_x = dx * scale
        offset_y = dy * scale
    else:
        offset_x = 0.0
        offset_y = 0.0

    jump_dy = 0.0
    if getattr(entity, "is_jumping", False):
        jump_dy = JUMP_SHADOW_OFFSET

    shadow_rect = shadow_surface.get_rect(
        center=(int(cx + offset_x), int(cy + offset_y + jump_dy))
    )
    shadow_screen_rect = apply_rect(shadow_rect)
    if not shadow_screen_rect.colliderect(screen_rect):
        return False
    shadow_layer.blit(
        shadow_surface,
        shadow_screen_rect.topleft,
        special_flags=gfx.BLEND_RGBA_MAX,
    )
    return True


def draw_single_entity_shadow_by_mode(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    *,
    entity: RectSprite | None,
    dawn_shadow_mode: bool,
    light_source_pos: tuple[float, float] | None,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    shadow_radius: int | None = None,
    alpha: int,
    edge_softness: float = ENTITY_SHADOW_EDGE_SOFTNESS,
    offset_scale: float | None = None,
) -> bool:
    if dawn_shadow_mode:
        return _draw_single_entity_drop_shadow(
            shadow_layer,
            apply_rect,
            entity=entity,
            outside_cells=outside_cells,
            cell_size=cell_size,
            shadow_radius=shadow_radius,
            alpha=alpha,
            edge_softness=edge_softness,
        )
    return _draw_single_entity_shadow(
        shadow_layer,
        apply_rect,
        entity=entity,
        light_source_pos=light_source_pos,
        outside_cells=outside_cells,
        cell_size=cell_size,
        shadow_radius=shadow_radius,
        alpha=alpha,
        edge_softness=edge_softness,
        offset_scale=offset_scale,
    )


def _draw_single_entity_drop_shadow(
    shadow_layer: gfx.Surface,
    apply_rect: RectTransformer,
    *,
    entity: RectSprite | None,
    outside_cells: set[tuple[int, int]] | None,
    cell_size: int,
    shadow_radius: int | None,
    alpha: int,
    edge_softness: float = ENTITY_SHADOW_EDGE_SOFTNESS,
) -> bool:
    if entity is None or not entity.alive():
        return False
    shadow_data = _entity_shadow_surface_and_offset_basis(
        entity,
        alpha=alpha,
        edge_softness=edge_softness,
        shadow_radius_override=shadow_radius,
    )
    if shadow_data is None:
        return False
    shadow_surface, _offset_basis = shadow_data
    if outside_cells and cell_size > 0:
        cell = (
            int(entity.rect.centerx // cell_size),
            int(entity.rect.centery // cell_size),
        )
        if cell in outside_cells:
            return False
    screen_rect = shadow_layer.get_rect()
    cx, cy = entity.rect.center

    jump_dy = 0.0
    if getattr(entity, "is_jumping", False):
        jump_dy = JUMP_SHADOW_OFFSET

    shadow_rect = shadow_surface.get_rect(center=(int(cx), int(cy + jump_dy)))
    shadow_screen_rect = apply_rect(shadow_rect)
    if not shadow_screen_rect.colliderect(screen_rect):
        return False
    shadow_layer.blit(
        shadow_surface,
        shadow_screen_rect.topleft,
        special_flags=gfx.BLEND_RGBA_MAX,
    )
    return True
