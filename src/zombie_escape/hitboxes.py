"""Collision geometry independent of sprite images and group membership."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class Bounds(Protocol):
    @property
    def center(self) -> tuple[int, int]: ...

    @property
    def width(self) -> int: ...

    @property
    def height(self) -> int: ...


class Bounded(Protocol):
    @property
    def rect(self) -> Bounds: ...


def center_and_radius(entity: Bounded) -> tuple[tuple[int, int], float]:
    rect = entity.rect
    radius = getattr(entity, "radius", None)
    if radius is None:
        return rect.center, max(rect.width, rect.height) / 2
    return rect.center, float(getattr(entity, "collision_radius", radius))


def collision_circle(entity: Bounded) -> tuple[tuple[int, int], float]:
    custom = getattr(entity, "get_collision_circle", None)
    if custom is None:
        return center_and_radius(entity)
    (x, y), radius = custom()
    return (int(x), int(y)), float(radius)


def circles_touch(center: tuple[int, int], radius: float, other: Bounded) -> bool:
    (x, y), other_radius = collision_circle(other)
    dx, dy = center[0] - x, center[1] - y
    total = radius + other_radius
    return dx * dx + dy * dy <= total * total


def collide_circle_custom(first: Bounded, second: Bounded) -> bool:
    center, radius = collision_circle(first)
    return circles_touch(center, radius, second)


@dataclass(frozen=True, slots=True)
class Hitbox:
    """Snapshot of the scaled interaction area, centered on the logical rect."""

    center: tuple[int, int]
    width: int
    height: int
    radius: float

    @classmethod
    def scaled(
        cls, entity: Bounded, scale_x: float, *, scale_y: float | None = None
    ) -> Hitbox:
        if scale_y is None:
            scale_y = scale_x
        rect = entity.rect
        width = max(1, int(rect.width * scale_x))
        height = max(1, int(rect.height * scale_y))
        # Boarding uses the scaled car rectangle, not the offset driving circle.
        radius = getattr(entity, "radius", None)
        return cls(
            rect.center,
            width,
            height,
            max(width, height) / 2
            if radius is None
            else radius * min(scale_x, scale_y),
        )

    def touches(self, other: Bounded) -> bool:
        return circles_touch(self.center, self.radius, other)

    def overlaps(self, other: Bounded) -> bool:
        """Require positive area. Integer centers round down for odd dimensions."""
        rect = other.rect
        if rect.width <= 0 or rect.height <= 0:
            return False
        left = self.center[0] - self.width // 2
        top = self.center[1] - self.height // 2
        x, y = rect.center
        x -= rect.width // 2
        y -= rect.height // 2
        return (
            left < x + rect.width
            and x < left + self.width
            and top < y + rect.height
            and y < top + self.height
        )
