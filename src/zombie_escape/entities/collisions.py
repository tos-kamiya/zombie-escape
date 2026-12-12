from __future__ import annotations

from collections.abc import Iterable

from ..hitboxes import center_and_radius, collide_circle_custom
from ..world_grid import WallIndex, walls_for_radius
from .base import RectSprite
from .movement import _circle_wall_collision
from .walls import SteelBeam, Wall

__all__ = ["collide_circle_custom", "spritecollideany_walls"]


def _walls_for_sprite(
    sprite: RectSprite,
    wall_index: WallIndex,
    *,
    cell_size: int,
    grid_cols: int,
    grid_rows: int,
) -> list[Wall | SteelBeam]:
    center, radius = center_and_radius(sprite)
    return walls_for_radius(
        wall_index,
        center,
        radius,
        cell_size=cell_size,
        grid_cols=grid_cols,
        grid_rows=grid_rows,
    )


def _collide_sprite_wall(sprite: RectSprite, wall: Wall | SteelBeam) -> bool:
    if hasattr(sprite, "radius"):
        center, radius = center_and_radius(sprite)
        return _circle_wall_collision(center, radius, wall)
    if not hasattr(wall, "collides_rect"):
        return sprite.rect.colliderect(wall.rect)
    return wall.collides_rect(sprite.rect)


def spritecollideany_walls(
    sprite: RectSprite,
    walls: Iterable[Wall | SteelBeam],
    *,
    wall_index: WallIndex | None = None,
    cell_size: int | None = None,
    grid_cols: int | None = None,
    grid_rows: int | None = None,
) -> Wall | SteelBeam | None:
    if wall_index is not None:
        if cell_size is None or grid_cols is None or grid_rows is None:
            raise ValueError(
                "cell_size/grid_cols/grid_rows are required when using wall_index"
            )
        walls = _walls_for_sprite(
            sprite,
            wall_index,
            cell_size=cell_size,
            grid_cols=grid_cols,
            grid_rows=grid_rows,
        )
    for wall in walls:
        if _collide_sprite_wall(sprite, wall):
            return wall
    return None
