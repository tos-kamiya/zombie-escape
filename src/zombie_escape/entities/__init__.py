"""Sprite and entity definitions for zombie_escape."""

from __future__ import annotations

from functools import cached_property
from math import copysign
from typing import TYPE_CHECKING

try:
    from typing import Self
except ImportError:  # pragma: no cover - Python 3.10 fallback
    from typing_extensions import Self

from ..entities_constants import (
    EMPTY_FUEL_CAN_HEIGHT,
    EMPTY_FUEL_CAN_WIDTH,
    FLASHLIGHT_HEIGHT,
    FLASHLIGHT_WIDTH,
    FUEL_CAN_HEIGHT,
    FUEL_CAN_WIDTH,
    FUEL_STATION_HEIGHT,
    FUEL_STATION_WIDTH,
    SHOES_HEIGHT,
    SHOES_WIDTH,
)
from ..rng import get_rng
from ..screen_constants import SCREEN_HEIGHT, SCREEN_WIDTH
from ..world_rect import WorldRect
from .base import RectSprite
from .car import Car
from .carrier_bot import CarrierBot
from .collisions import spritecollideany_walls
from .material import Material
from .patrol_bot import PatrolBot
from .player import Player
from .spiky_plant import SpikyPlant
from .survivor import Survivor
from .walls import ReinforcedWall, RubbleWall, SteelBeam, Wall
from .zombie import TrappedZombie, Zombie
from .zombie_dog import ZombieDog

if TYPE_CHECKING:
    import pygame

RNG = get_rng()


class Camera:
    def __init__(self: Self, width: int, height: int) -> None:
        self.camera = WorldRect(0, 0, width, height)
        self.width = width
        self.height = height

    def apply(self: Self, entity: RectSprite) -> WorldRect:
        return entity.rect.move(*self.camera.topleft)

    def apply_rect(self: Self, rect: WorldRect) -> WorldRect:
        return rect.move(*self.camera.topleft)

    def update(self: Self, target: RectSprite, *, deadzone: int = 0) -> None:
        x = -target.rect.centerx + int(SCREEN_WIDTH / 2)
        y = -target.rect.centery + int(SCREEN_HEIGHT / 2)
        min_x = -(self.width - SCREEN_WIDTH)
        min_y = -(self.height - SCREEN_HEIGHT)
        clamped_x = max(min_x, min(0, x))
        clamped_y = max(min_y, min(0, y))
        if deadzone > 0:
            dx = clamped_x - self.camera.x
            dy = clamped_y - self.camera.y
            if abs(dx) <= deadzone:
                clamped_x = self.camera.x
            else:
                clamped_x = clamped_x - copysign(deadzone, dx)
            if abs(dy) <= deadzone:
                clamped_y = self.camera.y
            else:
                clamped_y = clamped_y - copysign(deadzone, dy)
        self.camera = WorldRect(
            int(clamped_x), int(clamped_y), self.width, self.height
        )


def random_position_outside_building(
    level_width: int, level_height: int
) -> tuple[int, int]:
    side = RNG.choice(["top", "bottom", "left", "right"])
    margin = 0
    if side == "top":
        x, y = RNG.randint(0, level_width), -margin
    elif side == "bottom":
        x, y = RNG.randint(0, level_width), level_height + margin
    elif side == "left":
        x, y = -margin, RNG.randint(0, level_height)
    else:
        x, y = level_width + margin, RNG.randint(0, level_height)
    return x, y


class _FixedItem(RectSprite):
    """Stationary item with logical dimensions available before first draw."""

    size: tuple[int, int]

    def __init__(self: Self, x: int, y: int) -> None:
        super().__init__()
        self.rect = WorldRect(0, 0, *self.size)
        self.rect.center = x, y


class FuelCan(_FixedItem):
    """Simple fuel can collectible used in Stage 2."""

    size = (FUEL_CAN_WIDTH, FUEL_CAN_HEIGHT)

    @cached_property
    def image(self: Self) -> pygame.Surface:
        from ..render_assets.items import build_fuel_can_surface

        return build_fuel_can_surface(*self.size)


class EmptyFuelCan(_FixedItem):
    """Empty fuel can collectible that must be filled at a station."""

    size = (EMPTY_FUEL_CAN_WIDTH, EMPTY_FUEL_CAN_HEIGHT)

    @cached_property
    def image(self: Self) -> pygame.Surface:
        from ..render_assets.items import build_empty_fuel_can_surface

        return build_empty_fuel_can_surface(*self.size)


class FuelStation(_FixedItem):
    """Fuel station interaction point used to fill empty fuel cans."""

    size = (FUEL_STATION_WIDTH, FUEL_STATION_HEIGHT)

    @cached_property
    def image(self: Self) -> pygame.Surface:
        from ..render_assets.items import build_fuel_station_surface

        return build_fuel_station_surface(*self.size)


class Flashlight(_FixedItem):
    """Flashlight pickup that expands the player's visible radius when collected."""

    size = (FLASHLIGHT_WIDTH, FLASHLIGHT_HEIGHT)

    @cached_property
    def image(self: Self) -> pygame.Surface:
        from ..render_assets.items import build_flashlight_surface

        return build_flashlight_surface(*self.size)


class Shoes(_FixedItem):
    """Shoes pickup that boosts the player's move speed when collected."""

    size = (SHOES_WIDTH, SHOES_HEIGHT)

    @cached_property
    def image(self: Self) -> pygame.Surface:
        from ..render_assets.items import build_shoes_surface

        return build_shoes_surface(*self.size)


__all__ = [
    "Wall",
    "RubbleWall",
    "ReinforcedWall",
    "SteelBeam",
    "spritecollideany_walls",
    "Camera",
    "RectSprite",
    "Player",
    "Survivor",
    "Zombie",
    "TrappedZombie",
    "ZombieDog",
    "PatrolBot",
    "CarrierBot",
    "Material",
    "SpikyPlant",
    "Car",
    "FuelCan",
    "EmptyFuelCan",
    "FuelStation",
    "Flashlight",
    "Shoes",
    "random_position_outside_building",
]
