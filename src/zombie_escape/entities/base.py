from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ..engine import gfx
from ..entity_group import Entity
from ..world_rect import WorldRect


class RectSprite(Entity):
    """Sprite base class with non-optional ``image`` and ``rect`` fields."""

    rect: WorldRect

    if TYPE_CHECKING:
        # Subclasses provide ``image`` as a (cached) read-only property.
        @property
        def image(self) -> gfx.Surface: ...


def centered_square(x: float, y: float, size: int) -> WorldRect:
    rect = WorldRect(0, 0, size, size)
    rect.center = int(x), int(y)
    return rect


def dog_extent(long_axis: float) -> int:
    return math.ceil(long_axis) + 2
