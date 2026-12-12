"""Integer world coordinates and half-open collision bounds."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass(slots=True)
class WorldRect:
    """Mutable world bounds. Width and height are nonnegative pixel counts."""

    x: int
    y: int
    width: int
    height: int

    # Four-component sequence for consumers such as drawing and export code.
    def __len__(self) -> int:
        return 4

    def __getitem__(self, index: int) -> int:
        return (self.x, self.y, self.width, self.height)[index]

    def __iter__(self) -> Iterator[int]:
        return iter((self.x, self.y, self.width, self.height))

    @property
    def left(self) -> int:
        return self.x

    @property
    def top(self) -> int:
        return self.y

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    @property
    def topleft(self) -> tuple[int, int]:
        return self.x, self.y

    @property
    def centerx(self) -> int:
        return self.x + self.width // 2

    @centerx.setter
    def centerx(self, value: int) -> None:
        self.x = int(value) - self.width // 2

    @property
    def centery(self) -> int:
        return self.y + self.height // 2

    @centery.setter
    def centery(self, value: int) -> None:
        self.y = int(value) - self.height // 2

    @property
    def center(self) -> tuple[int, int]:
        return self.centerx, self.centery

    @center.setter
    def center(self, point: tuple[int, int]) -> None:
        self.centerx, self.centery = point

    def copy(self) -> WorldRect:
        return WorldRect(self.x, self.y, self.width, self.height)

    def move(self, dx: int, dy: int) -> WorldRect:
        return WorldRect(self.x + dx, self.y + dy, self.width, self.height)

    def inflate(self, dw: int, dh: int) -> WorldRect:
        # For an odd delta, truncate the half step toward zero on either axis.
        return WorldRect(
            self.x - int(dw / 2),
            self.y - int(dh / 2),
            self.width + dw,
            self.height + dh,
        )

    def clamp(self, bounds: WorldRect) -> WorldRect:
        """Keep the rectangle inside bounds, centering any oversized axis."""
        result = self.copy()
        if self.width >= bounds.width:
            result.centerx = bounds.centerx
        else:
            result.x = min(max(self.x, bounds.left), bounds.right - self.width)
        if self.height >= bounds.height:
            result.centery = bounds.centery
        else:
            result.y = min(max(self.y, bounds.top), bounds.bottom - self.height)
        return result

    def collidepoint(self, point: tuple[float, float]) -> bool:
        x, y = point
        return self.x <= int(x) < self.right and self.y <= int(y) < self.bottom

    def colliderect(self, other: WorldRect) -> bool:
        return (
            self.width > 0
            and self.height > 0
            and other.width > 0
            and other.height > 0
            and self.x < other.right
            and other.left < self.right
            and self.y < other.bottom
            and other.top < self.bottom
        )
