"""Integer rectangles with the positional attributes the game relies on.

Coordinates are truncated to ``int`` as they are stored. A rectangle covers
the half-open range ``[left, right) x [top, bottom)``.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, Protocol, Union


class _XYWHRect(Protocol):
    """Any rect type exposing x/y/width/height (e.g. ``WorldRect``)."""

    @property
    def x(self) -> int: ...
    @property
    def y(self) -> int: ...
    @property
    def width(self) -> int: ...
    @property
    def height(self) -> int: ...


RectLike = Union["Rect", _XYWHRect, Sequence[Any]]


def _xywh(args: tuple[Any, ...]) -> tuple[int, int, int, int]:
    if len(args) == 4:
        x, y, w, h = args
    elif len(args) == 2:
        (x, y), (w, h) = args
    elif len(args) == 1:
        (value,) = args
        if isinstance(value, Rect):
            return value.x, value.y, value.w, value.h
        if hasattr(value, "width") and hasattr(value, "x"):
            # WorldRect and other rect types.
            return int(value.x), int(value.y), int(value.width), int(value.height)
        rect = getattr(value, "rect", None)
        if rect is not None and not isinstance(value, Sequence):
            return _xywh((rect,))
        if len(value) == 2:
            (x, y), (w, h) = value
        else:
            x, y, w, h = value
    else:
        raise TypeError(f"Rect expects 1, 2 or 4 arguments, got {len(args)}")
    return int(x), int(y), int(w), int(h)


def _half(value: int) -> int:
    """value / 2 truncated toward zero (C integer division)."""
    return value // 2 if value >= 0 else -(-value // 2)


class Rect:
    __slots__ = ("h", "w", "x", "y")

    def __init__(self, *args: Any) -> None:
        if len(args) == 4:
            x, y, w, h = args
            self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
        else:
            self.x, self.y, self.w, self.h = _xywh(args)

    # Sequence protocol and comparison.

    def __len__(self) -> int:
        return 4

    def __iter__(self) -> Iterator[int]:
        return iter((self.x, self.y, self.w, self.h))

    def __getitem__(self, index: int) -> int:
        return (self.x, self.y, self.w, self.h)[index]

    def __eq__(self, other: object) -> bool:
        try:
            return (self.x, self.y, self.w, self.h) == _xywh((other,))
        except (TypeError, ValueError):
            return NotImplemented

    def __hash__(self) -> int:  # mutable, like a list
        raise TypeError("unhashable type: 'Rect'")

    def __bool__(self) -> bool:
        return self.w != 0 and self.h != 0

    def __repr__(self) -> str:
        return f"Rect({self.x}, {self.y}, {self.w}, {self.h})"

    # Size.

    @property
    def width(self) -> int:
        return self.w

    @width.setter
    def width(self, value: float) -> None:
        self.w = int(value)

    @property
    def height(self) -> int:
        return self.h

    @height.setter
    def height(self, value: float) -> None:
        self.h = int(value)

    @property
    def size(self) -> tuple[int, int]:
        return self.w, self.h

    @size.setter
    def size(self, value: Sequence[float]) -> None:
        self.w, self.h = int(value[0]), int(value[1])

    # Edges.

    @property
    def left(self) -> int:
        return self.x

    @left.setter
    def left(self, value: float) -> None:
        self.x = int(value)

    @property
    def top(self) -> int:
        return self.y

    @top.setter
    def top(self, value: float) -> None:
        self.y = int(value)

    @property
    def right(self) -> int:
        return self.x + self.w

    @right.setter
    def right(self, value: float) -> None:
        self.x = int(value) - self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h

    @bottom.setter
    def bottom(self, value: float) -> None:
        self.y = int(value) - self.h

    @property
    def centerx(self) -> int:
        return self.x + _half(self.w)

    @centerx.setter
    def centerx(self, value: float) -> None:
        self.x = int(value) - _half(self.w)

    @property
    def centery(self) -> int:
        return self.y + _half(self.h)

    @centery.setter
    def centery(self, value: float) -> None:
        self.y = int(value) - _half(self.h)

    # Points.

    @property
    def topleft(self) -> tuple[int, int]:
        return self.x, self.y

    @topleft.setter
    def topleft(self, value: Sequence[float]) -> None:
        self.left, self.top = value[0], value[1]

    @property
    def topright(self) -> tuple[int, int]:
        return self.right, self.y

    @topright.setter
    def topright(self, value: Sequence[float]) -> None:
        self.right, self.top = value[0], value[1]

    @property
    def bottomleft(self) -> tuple[int, int]:
        return self.x, self.bottom

    @bottomleft.setter
    def bottomleft(self, value: Sequence[float]) -> None:
        self.left, self.bottom = value[0], value[1]

    @property
    def bottomright(self) -> tuple[int, int]:
        return self.right, self.bottom

    @bottomright.setter
    def bottomright(self, value: Sequence[float]) -> None:
        self.right, self.bottom = value[0], value[1]

    @property
    def center(self) -> tuple[int, int]:
        return self.centerx, self.centery

    @center.setter
    def center(self, value: Sequence[float]) -> None:
        self.centerx, self.centery = value[0], value[1]

    @property
    def midtop(self) -> tuple[int, int]:
        return self.centerx, self.y

    @midtop.setter
    def midtop(self, value: Sequence[float]) -> None:
        self.centerx, self.top = value[0], value[1]

    @property
    def midbottom(self) -> tuple[int, int]:
        return self.centerx, self.bottom

    @midbottom.setter
    def midbottom(self, value: Sequence[float]) -> None:
        self.centerx, self.bottom = value[0], value[1]

    @property
    def midleft(self) -> tuple[int, int]:
        return self.x, self.centery

    @midleft.setter
    def midleft(self, value: Sequence[float]) -> None:
        self.left, self.centery = value[0], value[1]

    @property
    def midright(self) -> tuple[int, int]:
        return self.right, self.centery

    @midright.setter
    def midright(self, value: Sequence[float]) -> None:
        self.right, self.centery = value[0], value[1]

    # Copies and in-place updates.

    def copy(self) -> Rect:
        return Rect(self.x, self.y, self.w, self.h)

    def update(self, *args: Any) -> None:
        self.x, self.y, self.w, self.h = _xywh(args)

    def move(self, *offset: Any) -> Rect:
        dx, dy = offset[0] if len(offset) == 1 else offset
        return Rect(self.x + int(dx), self.y + int(dy), self.w, self.h)

    def move_ip(self, *offset: Any) -> None:
        dx, dy = offset[0] if len(offset) == 1 else offset
        self.x += int(dx)
        self.y += int(dy)

    def inflate(self, *delta: Any) -> Rect:
        rect = self.copy()
        rect.inflate_ip(*delta)
        return rect

    def inflate_ip(self, *delta: Any) -> None:
        dw, dh = delta[0] if len(delta) == 1 else delta
        dw, dh = int(dw), int(dh)
        # Half of an odd delta is truncated toward zero.
        self.x -= int(dw / 2)
        self.y -= int(dh / 2)
        self.w += dw
        self.h += dh

    def normalize(self) -> None:
        if self.w < 0:
            self.x += self.w
            self.w = -self.w
        if self.h < 0:
            self.y += self.h
            self.h = -self.h

    def clamp(self, bounds: RectLike) -> Rect:
        rect = self.copy()
        rect.clamp_ip(bounds)
        return rect

    def clamp_ip(self, bounds: RectLike) -> None:
        """Move inside bounds; an oversized axis is centered on them."""
        bx, by, bw, bh = _xywh((bounds,))
        if self.w >= bw:
            self.x = bx + _half(bw) - _half(self.w)
        else:
            self.x = min(max(self.x, bx), bx + bw - self.w)
        if self.h >= bh:
            self.y = by + _half(bh) - _half(self.h)
        else:
            self.y = min(max(self.y, by), by + bh - self.h)

    def clip(self, other: RectLike) -> Rect:
        """The overlap, or a zero-size rect at this rect's position."""
        ox, oy, ow, oh = _xywh((other,))
        left = max(self.x, ox)
        top = max(self.y, oy)
        right = min(self.x + self.w, ox + ow)
        bottom = min(self.y + self.h, oy + oh)
        if right <= left or bottom <= top:
            return Rect(self.x, self.y, 0, 0)
        return Rect(left, top, right - left, bottom - top)

    def union(self, other: RectLike) -> Rect:
        ox, oy, ow, oh = _xywh((other,))
        left = min(self.x, ox)
        top = min(self.y, oy)
        right = max(self.x + self.w, ox + ow)
        bottom = max(self.y + self.h, oy + oh)
        return Rect(left, top, right - left, bottom - top)

    def union_ip(self, other: RectLike) -> None:
        self.x, self.y, self.w, self.h = self.union(other)

    # Tests.

    def contains(self, other: RectLike) -> bool:
        ox, oy, ow, oh = _xywh((other,))
        return (
            self.x <= ox
            and self.y <= oy
            and ox + ow <= self.x + self.w
            and oy + oh <= self.y + self.h
            and self.x + self.w > ox
            and self.y + self.h > oy
        )

    def collidepoint(self, *point: Any) -> bool:
        px, py = point[0] if len(point) == 1 else point
        px, py = int(px), int(py)
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def colliderect(self, other: RectLike) -> bool:
        if isinstance(other, Rect):
            ox, oy, ow, oh = other.x, other.y, other.w, other.h
        elif type(other) is tuple and len(other) == 4:
            ox, oy, ow, oh = other
            ox, oy, ow, oh = int(ox), int(oy), int(ow), int(oh)
        else:
            ox, oy, ow, oh = _xywh((other,))
        x, y, w, h = self.x, self.y, self.w, self.h
        if w > 0 and h > 0 and ow > 0 and oh > 0:
            return x < ox + ow and ox < x + w and y < oy + oh and oy < y + h
        if w == 0 or h == 0 or ow == 0 or oh == 0:
            return False
        # Negative sizes extend left/up from x/y.
        return (
            min(x, x + w) < max(ox, ox + ow)
            and min(y, y + h) < max(oy, oy + oh)
            and max(x, x + w) > min(ox, ox + ow)
            and max(y, y + h) > min(oy, oy + oh)
        )
