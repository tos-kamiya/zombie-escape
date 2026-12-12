from __future__ import annotations

from typing import Protocol

from ..entities_constants import MOVING_FLOOR_SPEED, MovingFloorDirection
from ..models import LevelLayout
from ..world_rect import WorldRect


class _MovingFloorEntity(Protocol):
    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def rect(self) -> WorldRect: ...


def is_entity_on_moving_floor(entity: object) -> bool:
    return bool(getattr(entity, "on_moving_floor", False))


def get_floor_overlap_rect(entity: _MovingFloorEntity) -> WorldRect:
    radius = getattr(entity, "collision_radius", None)
    if radius is None:
        return entity.rect
    size = max(1, int(radius * 2))
    rect = WorldRect(0, 0, size, size)
    rect.center = (int(entity.x), int(entity.y))
    return rect


def get_overlapping_moving_floor_direction(
    rect: WorldRect,
    layout: LevelLayout,
    *,
    cell_size: int,
) -> MovingFloorDirection | None:
    """Return moving-floor direction for any tile overlapping the rect."""
    if cell_size <= 0 or not layout.moving_floor_cells:
        return None
    center_x = int(rect.centerx // cell_size)
    center_y = int(rect.centery // cell_size)
    direction = layout.moving_floor_cells.get((center_x, center_y))
    if direction is not None:
        return direction

    return None


def get_moving_floor_drift(
    rect: WorldRect,
    layout: LevelLayout,
    *,
    cell_size: int,
    speed: float = MOVING_FLOOR_SPEED,
) -> tuple[float, float]:
    """Return the drift vector for any moving floor overlapping the rect."""
    direction = get_overlapping_moving_floor_direction(
        rect,
        layout,
        cell_size=cell_size,
    )
    if direction is None:
        return 0.0, 0.0
    if direction == MovingFloorDirection.UP:
        return 0.0, -speed
    if direction == MovingFloorDirection.DOWN:
        return 0.0, speed
    if direction == MovingFloorDirection.LEFT:
        return -speed, 0.0
    if direction == MovingFloorDirection.RIGHT:
        return speed, 0.0
    return 0.0, 0.0
