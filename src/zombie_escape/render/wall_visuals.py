"""Build wall and steel beam textures only when a renderer requests them."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from ..render_assets import (
    build_rubble_wall_surface,
    paint_steel_beam_surface,
    paint_wall_damage_overlay,
    paint_wall_surface,
    resolve_steel_beam_colors,
    resolve_wall_colors,
    resolve_wall_outline_color,
)

if TYPE_CHECKING:
    from ..entities.walls import ReinforcedWall, RubbleWall, SteelBeam, Wall


def _draw_dotted_rect_outline(
    image: pygame.Surface,
    *,
    color: tuple[int, int, int],
    step: int = 3,
) -> None:
    """Draw a 1px dotted outline around the whole surface rectangle."""
    width, height = image.get_size()
    if width <= 1 or height <= 1:
        return
    dot_step = max(2, int(step))
    max_x = width - 1
    max_y = height - 1
    for x in range(0, width, dot_step):
        image.set_at((x, 0), color)
        image.set_at((x, max_y), color)
    for y in range(0, height, dot_step):
        image.set_at((0, y), color)
        image.set_at((max_x, y), color)
    image.set_at((0, 0), color)
    image.set_at((max_x, 0), color)
    image.set_at((0, max_y), color)
    image.set_at((max_x, max_y), color)


def wall_image(wall: Wall) -> pygame.Surface:
    image = pygame.Surface(wall.rect.size, pygame.SRCALPHA)
    if wall.health <= 0:
        health_ratio = 0.0
    else:
        health_ratio = max(0.0, wall.health / wall.max_health)
    fill_color, _border_color = resolve_wall_colors(
        health_ratio=health_ratio,
        palette_category=wall.palette_category,
        palette=wall.palette,
    )
    outline_color = resolve_wall_outline_color(
        palette_category=wall.palette_category,
        palette=wall.palette,
    )
    use_dotted_outline = (
        wall.palette_category == "inner_wall" and 0.0 < health_ratio < 1.0
    )
    paint_wall_surface(
        image,
        fill_color=fill_color,
        outline_color=outline_color,
        bevel_depth=wall.bevel_depth,
        bevel_mask=wall.bevel_mask,
        draw_bottom_side=wall.draw_bottom_side,
        bottom_side_ratio=wall.bottom_side_ratio,
        side_shade_ratio=wall.side_shade_ratio,
        draw_outline=not use_dotted_outline,
    )
    _paint_panel_relief(wall, image, fill_color=fill_color)
    _paint_damage_marks(wall, image, health_ratio=health_ratio)
    _apply_damage_alpha(wall, image, health_ratio=health_ratio)

    return image


def _paint_panel_relief(
    wall: Wall,
    image: pygame.Surface,
    *,
    fill_color: tuple[int, int, int],
) -> None:
    w, h = image.get_size()
    if w <= 2 or h <= 2:
        return
    # Keep panel placement stable across tiles regardless of whether their
    # bottom side is currently visible; this avoids per-tile vertical drift.
    reference_side_height = max(1, int(h * max(0.0, wall.bottom_side_ratio)))
    top_height = max(1, h - reference_side_height)
    top_rect = pygame.Rect(0, 0, w, top_height)

    # Recessed panel effect inside the top face.
    inset = max(2, min(w, top_height) // 6)
    # Define the panel base rectangle first, independent of bevel details.
    panel_rect = pygame.Rect(
        top_rect.left + inset,
        top_rect.top + inset,
        max(1, top_rect.width - inset * 2),
        max(1, top_rect.height - inset * 2),
    )
    # Make the decoration square slightly smaller on all sides (+1px inset each side).
    panel_rect = panel_rect.inflate(-2, -2)
    if panel_rect.width < 6 or panel_rect.height < 6:
        return
    panel_color = (
        max(0, int(fill_color[0] * 0.96)),
        max(0, int(fill_color[1] * 0.96)),
        max(0, int(fill_color[2] * 0.96)),
    )
    panel_border = (
        max(0, int(fill_color[0] * 0.72)),
        max(0, int(fill_color[1] * 0.72)),
        max(0, int(fill_color[2] * 0.72)),
    )
    panel_overlay = pygame.Surface(panel_rect.size, pygame.SRCALPHA)
    local_rect = panel_overlay.get_rect()
    pygame.draw.rect(panel_overlay, panel_color, local_rect)
    pygame.draw.rect(panel_overlay, panel_border, local_rect, width=1)
    # North edge accent: draw as an inset 2px band to avoid corner misalignment.
    top_band = pygame.Rect(
        1,
        1,
        max(1, local_rect.width - 2),
        max(1, min(2, local_rect.height - 2)),
    )
    if top_band.width > 0 and top_band.height > 0:
        pygame.draw.rect(panel_overlay, panel_border, top_band)
    # Trim 1px from each corner for a subtle rounded-corner read.
    corner_points = [
        (0, 0),
        (local_rect.width - 1, 0),
        (0, local_rect.height - 1),
        (local_rect.width - 1, local_rect.height - 1),
    ]
    for cx, cy in corner_points:
        if 0 <= cx < local_rect.width and 0 <= cy < local_rect.height:
            panel_overlay.set_at((cx, cy), (0, 0, 0, 0))
    image.blit(panel_overlay, panel_rect.topleft)


def _paint_damage_marks(
    wall: Wall, image: pygame.Surface, *, health_ratio: float
) -> None:
    visibility_scale = 0.7
    paint_wall_damage_overlay(
        image,
        health_ratio=health_ratio,
        seed=wall._damage_visual_seed,
        variant_index=wall._damage_overlay_variant,
        visibility_scale=visibility_scale,
    )
    if wall.palette_category == "inner_wall" and 0.0 < health_ratio < 1.0:
        outline_color = resolve_wall_outline_color(
            palette_category=wall.palette_category,
            palette=wall.palette,
        )
        _draw_dotted_rect_outline(image, color=outline_color)


def _apply_damage_alpha(
    wall: Wall, image: pygame.Surface, *, health_ratio: float
) -> None:
    if wall.palette_category != "inner_wall":
        image.set_alpha(255)
        return
    ratio = max(0.0, min(1.0, health_ratio))
    alpha = round(255 * (0.5 + 0.5 * ratio))
    image.set_alpha(max(0, min(255, alpha)))


def rubble_image(wall: RubbleWall) -> pygame.Surface:
    image = pygame.Surface(wall.rect.size, pygame.SRCALPHA)
    if wall.health <= 0:
        health_ratio = 0.0
    else:
        health_ratio = max(0.0, wall.health / wall.max_health)
    fill_color, _border_color = resolve_wall_colors(
        health_ratio=health_ratio,
        palette_category=wall.palette_category,
        palette=wall.palette,
    )
    rubble_surface = build_rubble_wall_surface(
        image.get_width(),
        fill_color=fill_color,
        palette_category=wall.palette_category,
        palette=wall.palette,
        angle_deg=wall._rubble_rotation_deg,
        offset_px=wall._rubble_offset_px,
        bevel_depth=wall.bevel_depth,
        relief_variant_index=wall._damage_overlay_variant,
        draw_outline=not (0.0 < health_ratio < 1.0),
    )
    image.fill((0, 0, 0, 0))
    image.blit(rubble_surface, (0, 0))
    _paint_damage_marks(wall, image, health_ratio=health_ratio)
    _apply_damage_alpha(wall, image, health_ratio=health_ratio)
    return image


def reinforced_image(wall: ReinforcedWall) -> pygame.Surface:
    image = pygame.Surface(wall.rect.size, pygame.SRCALPHA)
    if wall.health <= 0:
        health_ratio = 0.0
    else:
        health_ratio = max(0.0, wall.health / wall.max_health)
    fill_color, border_color = resolve_wall_colors(
        health_ratio=health_ratio,
        palette_category="outer_wall",
        palette=wall.palette,
    )
    outline_color = resolve_wall_outline_color(
        palette_category="outer_wall",
        palette=wall.palette,
    )
    paint_wall_surface(
        image,
        fill_color=fill_color,
        outline_color=outline_color,
        bevel_depth=wall.bevel_depth,
        bevel_mask=wall.bevel_mask,
        draw_bottom_side=wall.draw_bottom_side,
        bottom_side_ratio=wall.bottom_side_ratio,
        side_shade_ratio=wall.side_shade_ratio,
        draw_outline=True,
    )

    w, h = image.get_size()
    side_height = (
        max(1, int(h * max(0.0, wall.bottom_side_ratio)))
        if wall.draw_bottom_side
        else 0
    )
    top_height = max(1, h - side_height)
    frame_width = max(2, min(w, top_height) // 6)
    inset = max(4, frame_width + 2)
    frame_rect = pygame.Rect(
        inset,
        inset,
        max(4, w - inset * 2),
        max(4, top_height - inset * 2),
    )

    frame_color = (
        max(0, int(border_color[0] * 0.656)),
        max(0, int(border_color[1] * 0.656)),
        max(0, int(border_color[2] * 0.704)),
    )
    highlight = (
        min(255, int(fill_color[0] * 1.14)),
        min(255, int(fill_color[1] * 1.14)),
        min(255, int(fill_color[2] * 1.14)),
    )
    thin_highlight = (
        min(255, int(fill_color[0] * 1.22)),
        min(255, int(fill_color[1] * 1.22)),
        min(255, int(fill_color[2] * 1.22)),
    )

    pygame.draw.rect(image, frame_color, frame_rect)

    frame_overlay = pygame.Surface((w, h), pygame.SRCALPHA)
    base_step = max(5, frame_width)
    rhythm = [
        base_step,
        max(3, base_step - 2),
        base_step + 2,
        max(4, base_step - 1),
    ]
    thick_width = max(1, frame_width // 3)
    sx = frame_rect.left - frame_rect.height
    i = 0
    while sx <= frame_rect.right + frame_rect.height:
        start = (sx, frame_rect.bottom)
        end = (sx + frame_rect.height, frame_rect.top)
        pygame.draw.line(frame_overlay, highlight, start, end, width=thick_width)
        thin_offset = max(2, thick_width + 1)
        pygame.draw.line(
            frame_overlay,
            thin_highlight,
            (start[0] + thin_offset, start[1]),
            (end[0] + thin_offset, end[1]),
            width=1,
        )
        sx += rhythm[i % len(rhythm)]
        i += 1
    frame_mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(frame_mask, (255, 255, 255, 255), frame_rect)
    pygame.draw.rect(
        frame_mask,
        (0, 0, 0, 0),
        pygame.Rect(0, top_height, w, h - top_height),
    )
    frame_overlay.blit(frame_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    image.blit(frame_overlay, (0, 0))

    inner_rect = frame_rect.inflate(-frame_width * 2, -frame_width * 2)
    if inner_rect.width > 0 and inner_rect.height > 0:
        panel_color = fill_color
        pygame.draw.rect(image, panel_color, inner_rect)
    _paint_damage_marks(wall, image, health_ratio=health_ratio)
    return image


def beam_image(wall: SteelBeam) -> pygame.Surface:
    image = pygame.Surface(wall.rect.size, pygame.SRCALPHA)
    if wall._last_intact_health <= 0:
        return image
    health_ratio = wall._last_intact_health / wall.max_health
    base_color, line_color = resolve_steel_beam_colors(
        health_ratio=health_ratio, palette=wall.palette
    )
    paint_steel_beam_surface(
        image,
        base_color=base_color,
        line_color=line_color,
        health_ratio=health_ratio,
    )
    paint_wall_damage_overlay(
        image,
        health_ratio=health_ratio,
        seed=wall._damage_visual_seed,
        variant_index=wall._damage_overlay_variant,
    )
    return image
