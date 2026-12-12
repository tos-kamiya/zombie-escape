from __future__ import annotations

import math

import pygame

from ..entity_group import Entity


class RectSprite(Entity):
    """Sprite base class with non-optional ``image`` and ``rect`` fields."""

    image: pygame.Surface
    rect: pygame.Rect


def centered_square(x: float, y: float, size: int) -> pygame.Rect:
    rect = pygame.Rect(0, 0, size, size)
    rect.center = int(x), int(y)
    return rect


def dog_extent(long_axis: float) -> int:
    return math.ceil(long_axis) + 2
