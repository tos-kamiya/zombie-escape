from __future__ import annotations

from typing import TYPE_CHECKING

from ..entities_constants import (
    SPIKY_PLANT_COLLISION_RADIUS,
    SPIKY_PLANT_HEALTH,
    SPIKY_PLANT_RADIUS,
)
from ..render_constants import ENTITY_SHADOW_RADIUS_MULT
from .base import RectSprite, centered_square

if TYPE_CHECKING:
    import pygame


class SpikyPlant(RectSprite):
    def __init__(self, x: int, y: int):
        super().__init__()
        self.radius = SPIKY_PLANT_RADIUS
        self.collision_radius = SPIKY_PLANT_COLLISION_RADIUS
        self.shadow_radius = max(
            1, int(self.collision_radius * ENTITY_SHADOW_RADIUS_MULT)
        )
        self.shadow_offset_scale = 1.0
        self.health = SPIKY_PLANT_HEALTH
        self.max_health = SPIKY_PLANT_HEALTH

        self.rect = centered_square(x, y, self.radius * 2)
        self.x = float(x)
        self.y = float(y)

    @property
    def image(self) -> pygame.Surface:
        from ..render_assets.items import build_plant_surface

        return build_plant_surface(self.radius)

    def _take_damage(self, amount: int = 1) -> None:
        self.health -= amount
        if self.health <= 0:
            self.kill()


__all__ = ["SpikyPlant"]
