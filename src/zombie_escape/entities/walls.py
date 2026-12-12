from __future__ import annotations

import sys
from collections.abc import Callable
from functools import cached_property

from ..engine import gfx

if sys.version_info >= (3, 11):
    from typing import Self
else:  # pragma: no cover - Python 3.10 fallback
    from typing_extensions import Self

from ..colors import EnvironmentPalette
from ..entities_constants import (
    INTERNAL_WALL_BEVEL_DEPTH,
    INTERNAL_WALL_HEALTH,
    STEEL_BEAM_HEALTH,
)
from ..render_assets import (
    RUBBLE_ROTATION_DEG,
    build_beveled_polygon,
    rubble_offset_for_size,
)
from ..world_rect import WorldRect
from .base import RectSprite
from .movement import (
    _circle_polygon_collision,
    _circle_rect_collision,
    _rect_polygon_collision,
)

_WALL_INDEX_DIRTY = False
_WALL_DAMAGE_OVERLAY_SEED = 1337


def _damage_overlay_variant_index(
    *,
    x: int,
    y: int,
    width: int,
    height: int,
) -> int:
    cell_w = max(1, int(width))
    cell_h = max(1, int(height))
    cell_x = int(x) // cell_w
    cell_y = int(y) // cell_h
    return (cell_x % 3) + ((cell_y % 3) * 3)


def _mark_wall_index_dirty() -> None:
    global _WALL_INDEX_DIRTY
    _WALL_INDEX_DIRTY = True


def consume_wall_index_dirty() -> bool:
    global _WALL_INDEX_DIRTY
    if not _WALL_INDEX_DIRTY:
        return False
    _WALL_INDEX_DIRTY = False
    return True


class Wall(RectSprite):
    def __init__(
        self: Self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        health: int = INTERNAL_WALL_HEALTH,
        palette: EnvironmentPalette,
        palette_category: str = "inner_wall",
        bevel_depth: int = INTERNAL_WALL_BEVEL_DEPTH,
        bevel_mask: tuple[bool, bool, bool, bool] | None = None,
        draw_bottom_side: bool = False,
        bottom_side_ratio: float = 0.1,
        side_shade_ratio: float = 0.9,
        damage_overlay_seed: int = _WALL_DAMAGE_OVERLAY_SEED,
        on_destroy: Callable[[Self], None] | None = None,
    ) -> None:
        super().__init__()
        safe_width = max(1, width)
        safe_height = max(1, height)
        self.rect = WorldRect(x, y, safe_width, safe_height)
        self.palette = palette
        self.palette_category = palette_category
        self.health = health
        self.max_health = max(1, health)
        self.on_destroy = on_destroy
        self.bevel_depth = max(0, bevel_depth)
        self.bevel_mask = bevel_mask or (False, False, False, False)
        self.draw_bottom_side = draw_bottom_side
        self.bottom_side_ratio = max(0.0, bottom_side_ratio)
        self.side_shade_ratio = max(0.0, min(1.0, side_shade_ratio))
        self._damage_visual_seed = damage_overlay_seed
        self._damage_overlay_variant = _damage_overlay_variant_index(
            x=x,
            y=y,
            width=safe_width,
            height=safe_height,
        )
        self._local_polygon = _build_beveled_polygon(
            safe_width, safe_height, self.bevel_depth, self.bevel_mask
        )
        # Keep collision rectangular even when beveled visually.
        self._collision_polygon = None

    def _take_damage(self: Self, *, amount: int = 1) -> None:
        if self.health > 0:
            self.health -= amount
            self.__dict__.pop("image", None)
            if self.health <= 0:
                if self.on_destroy:
                    try:
                        self.on_destroy(self)
                    except Exception as exc:  # noqa: BLE001 - keep the game running
                        print(f"Wall destroy callback failed: {exc}")
                _mark_wall_index_dirty()
                self.kill()

    @cached_property
    def image(self: Self) -> gfx.Surface:
        from ..render.wall_visuals import wall_image

        return wall_image(self)

    def collides_rect(self: Self, rect_obj: WorldRect) -> bool:
        if self._collision_polygon is None:
            return self.rect.colliderect(rect_obj)
        return _rect_polygon_collision(rect_obj, self._collision_polygon)

    def _collides_circle(
        self: Self, center: tuple[float, float], radius: float
    ) -> bool:
        if not _circle_rect_collision(center, radius, self.rect):
            return False
        if self._collision_polygon is None:
            return True
        return _circle_polygon_collision(center, radius, self._collision_polygon)

    def set_palette(
        self: Self, palette: EnvironmentPalette, *, force: bool = False
    ) -> None:
        """Update the wall's palette to match the current ambient palette."""

        if not force and self.palette is palette:
            return
        self.palette = palette
        self.__dict__.pop("image", None)


class RubbleWall(Wall):
    def __init__(
        self: Self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        health: int = INTERNAL_WALL_HEALTH,
        palette: EnvironmentPalette,
        palette_category: str = "inner_wall",
        bevel_depth: int = INTERNAL_WALL_BEVEL_DEPTH,
        rubble_rotation_deg: float | None = None,
        rubble_offset_px: int | None = None,
        damage_overlay_seed: int = _WALL_DAMAGE_OVERLAY_SEED,
        on_destroy: Callable[[Self], None] | None = None,
    ) -> None:
        self._rubble_rotation_deg = (
            RUBBLE_ROTATION_DEG if rubble_rotation_deg is None else rubble_rotation_deg
        )
        base_size = max(1, min(width, height))
        self._rubble_offset_px = (
            rubble_offset_for_size(base_size)
            if rubble_offset_px is None
            else rubble_offset_px
        )
        super().__init__(
            x,
            y,
            width,
            height,
            health=health,
            palette=palette,
            palette_category=palette_category,
            bevel_depth=bevel_depth,
            bevel_mask=(False, False, False, False),
            draw_bottom_side=False,
            damage_overlay_seed=damage_overlay_seed,
            on_destroy=on_destroy,
        )

    @cached_property
    def image(self: Self) -> gfx.Surface:
        from ..render.wall_visuals import rubble_image

        return rubble_image(self)


class ReinforcedWall(Wall):
    """Non-destructible-looking inner wall with metallic frame highlights."""

    def __init__(
        self: Self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        health: int = INTERNAL_WALL_HEALTH,
        palette: EnvironmentPalette,
        bevel_depth: int = INTERNAL_WALL_BEVEL_DEPTH,
        bevel_mask: tuple[bool, bool, bool, bool] | None = None,
        draw_bottom_side: bool = False,
        bottom_side_ratio: float = 0.1,
        side_shade_ratio: float = 0.9,
        on_destroy: Callable[[Self], None] | None = None,
    ) -> None:
        super().__init__(
            x,
            y,
            width,
            height,
            health=health,
            palette=palette,
            palette_category="outer_wall",
            bevel_depth=bevel_depth,
            bevel_mask=bevel_mask,
            draw_bottom_side=draw_bottom_side,
            bottom_side_ratio=bottom_side_ratio,
            side_shade_ratio=side_shade_ratio,
            on_destroy=on_destroy,
        )

    @cached_property
    def image(self: Self) -> gfx.Surface:
        from ..render.wall_visuals import reinforced_image

        return reinforced_image(self)


class SteelBeam(RectSprite):
    """Single-cell obstacle that behaves like a tougher internal wall."""

    def __init__(
        self: Self,
        x: int,
        y: int,
        size: int,
        *,
        health: int = STEEL_BEAM_HEALTH,
        palette: EnvironmentPalette,
        damage_overlay_seed: int = _WALL_DAMAGE_OVERLAY_SEED,
        on_destroy: Callable[[Self], None] | None = None,
    ) -> None:
        super().__init__()
        # Slightly inset from the cell size so it reads as a separate object.
        margin = max(3, size // 14)
        inset_size = max(4, size - margin * 2)
        self.rect = WorldRect(0, 0, inset_size, inset_size)
        self.rect.center = x + size // 2, y + size // 2
        self._last_intact_health = health
        self._added_to_groups = False
        self.health = health
        self.max_health = max(1, health)
        self.palette = palette
        self.on_destroy = on_destroy
        self._damage_visual_seed = damage_overlay_seed
        self._damage_overlay_variant = _damage_overlay_variant_index(
            x=x,
            y=y,
            width=size,
            height=size,
        )

    def _take_damage(self: Self, *, amount: int = 1) -> None:
        if self.health > 0:
            self.health -= amount
            # Destroyed beams retain their last intact appearance for callbacks.
            if self.health > 0:
                self._last_intact_health = self.health
                self.__dict__.pop("image", None)
            if self.health <= 0:
                if self.on_destroy is not None:
                    self.on_destroy(self)
                _mark_wall_index_dirty()
                self.kill()

    @cached_property
    def image(self: Self) -> gfx.Surface:
        from ..render.wall_visuals import beam_image

        return beam_image(self)


def _build_beveled_polygon(
    width: int,
    height: int,
    depth: int,
    bevels: tuple[bool, bool, bool, bool],
) -> list[tuple[int, int]]:
    return build_beveled_polygon(width, height, depth, bevels)


def _is_inner_wall(wall: RectSprite) -> bool:
    if isinstance(wall, SteelBeam):
        return True
    if isinstance(wall, Wall):
        return wall.palette_category == "inner_wall"
    return False
