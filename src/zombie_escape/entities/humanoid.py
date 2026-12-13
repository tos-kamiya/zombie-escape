"""Directional bounds for the player and survivors."""

from __future__ import annotations

import random

from ..engine import gfx
from ..world_rect import WorldRect
from .base import RectSprite

# Original 32-direction player silhouettes at the game's logical resolution.
# Keep collision bounds stable even when the artwork or renderer changes.
# fmt: off
PLAYER_WIDTHS = {
    "m": (
        14, 14, 14, 16, 16, 17, 18, 18, 20, 19, 18, 17, 16, 15, 14, 15,
        15, 15, 16, 17, 18, 20, 21, 23, 25, 23, 21, 20, 19, 18, 16, 15,
    ),
    "f": (
        14, 14, 14, 15, 16, 17, 18, 19, 20, 20, 19, 17, 15, 15, 14, 14,
        14, 14, 14, 16, 16, 20, 21, 24, 25, 23, 22, 20, 17, 16, 14, 14,
    ),
}
# fmt: on

# Appearance codes, as in ``Player.character``: gender, hair color, skin tone.
CHARACTER_GENDERS = "mf"
CHARACTER_HAIRS = "bkyrg"
CHARACTER_SKINS = "lmd"


def random_character() -> str:
    """Pick a look like ``Player.character`` (e.g. ``"fkd"``).

    Uses the unseeded standard ``random`` module, like rubble wall shapes:
    the look is cosmetic and must not shift the seeded gameplay RNG.
    """
    return (
        random.choice(CHARACTER_GENDERS)
        + random.choice(CHARACTER_HAIRS)
        + random.choice(CHARACTER_SKINS)
    )


class Humanoid(RectSprite):
    facing_bin: int
    radius: int
    # Set by moving-floor updates; readers treat a missing value as False.
    on_moving_floor: bool = False

    @property
    def base_size(self) -> tuple[int, int]:
        size = self.radius * 4 + 2
        return size, size

    def _update_bounds(self, scale: float) -> None:
        center = self.rect.center
        w, h = self.base_size
        self.rect = WorldRect(0, 0, int(w * scale), int(h * scale))
        self.rect.center = center

    def _set_facing_bin(self, new_bin: int) -> None:
        if new_bin != self.facing_bin:
            self.facing_bin = new_bin
            self._update_bounds(1.0)

    @property
    def directional_images(self) -> list[gfx.Surface]:
        raise NotImplementedError

    @property
    def image(self) -> gfx.Surface:
        from ..render.actor_visuals import scaled_frame

        return scaled_frame(self.directional_images[self.facing_bin], self.rect.size)
