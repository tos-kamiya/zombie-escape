"""Shared read-only frames for human characters and cars."""

from functools import lru_cache

import pygame

from ..entities_constants import CAR_HEIGHT, CAR_WIDTH
from ..render_assets import (
    build_car_directional_surfaces,
    build_car_surface,
    paint_car_surface,
    resolve_car_color,
)


@lru_cache(maxsize=256)
def scaled_frame(frame: pygame.Surface, size: tuple[int, int]) -> pygame.Surface:
    if frame.get_size() == size:
        return frame
    return pygame.transform.scale(frame, size)


@lru_cache(maxsize=8)
def _car_frames(color: tuple[int, int, int]) -> list[pygame.Surface]:
    base = build_car_surface(CAR_WIDTH, CAR_HEIGHT)
    paint_car_surface(base, width=CAR_WIDTH, height=CAR_HEIGHT, color=color)
    return build_car_directional_surfaces(base)


def car_image(appearance: str, health_ratio: float, facing: int) -> pygame.Surface:
    color = resolve_car_color(health_ratio=health_ratio, appearance=appearance)
    return _car_frames(color)[facing]
