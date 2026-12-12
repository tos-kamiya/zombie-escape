from __future__ import annotations

import pygame
from pygame import surface

from ..colors import BLACK, LIGHT_GRAY, YELLOW
from ..engine.rect import Rect
from ..entities.base import RectSprite


def _draw_fuel_indicator(
    screen: surface.Surface,
    player_screen_rect: Rect,
    *,
    has_fuel: bool,
    has_empty_fuel_can: bool,
    mounted: bool,
) -> None:
    if mounted:
        return
    if not has_fuel and not has_empty_fuel_can:
        return
    indicator_size = 4
    padding = 1
    indicator_rect = Rect(
        player_screen_rect.right - indicator_size - padding,
        player_screen_rect.bottom - indicator_size - padding,
        indicator_size,
        indicator_size,
    )
    if has_fuel:
        fill_color = YELLOW
        border_color = (180, 160, 40)
    else:
        fill_color = LIGHT_GRAY
        border_color = BLACK
    pygame.draw.rect(screen, fill_color, indicator_rect)
    pygame.draw.rect(screen, border_color, indicator_rect, width=1)


def _draw_entities(
    screen: surface.Surface,
    sprite_draw_data: list[tuple[RectSprite, Rect]],
    player: RectSprite,
    *,
    has_fuel: bool,
    has_empty_fuel_can: bool,
    show_fuel_indicator: bool,
) -> None:
    screen_rect_inflated = screen.get_rect().inflate(100, 100)
    for entity, sprite_screen_rect in sprite_draw_data:
        if sprite_screen_rect.colliderect(screen_rect_inflated):
            screen.blit(entity.image, sprite_screen_rect)
        if entity is player and show_fuel_indicator:
            _draw_fuel_indicator(
                screen,
                sprite_screen_rect,
                has_fuel=has_fuel,
                has_empty_fuel_can=has_empty_fuel_can,
                mounted=getattr(player, "mounted_vehicle", None) is not None,
            )
