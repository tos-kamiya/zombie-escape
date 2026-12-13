"""Rect edge cases; expected values were taken from gfx.Rect."""

import pytest

from zombie_escape.engine.rect import Rect


def _set(rect: Rect, name: str, value: object) -> tuple[int, ...]:
    setattr(rect, name, value)
    return tuple(rect)


@pytest.mark.parametrize(
    "actual, expected",
    [
        (Rect(8, 0, 0, -3).center, (8, -1)),
        (tuple(Rect(5, 5, 4, 4).clip((20, 20, 3, 3))), (5, 5, 0, 0)),
        (tuple(Rect(0, 0, 10, 10).clip((5, -2, 10, 4))), (5, 0, 5, 2)),
        (tuple(Rect(0, 0, 2, 2).union((5, 6, 1, 1))), (0, 0, 6, 7)),
        (tuple(Rect(10, 10, 4, 4).inflate(3, -3)), (9, 11, 7, 1)),
        (tuple(Rect(0, 0, 30, 5).clamp((0, 0, 20, 20))), (-5, 0, 30, 5)),
        (tuple(Rect(-7, 11, 1, 11).clamp((19, -10, 4, -3))), (19, -16, 1, 11)),
        (Rect(5, 0, -4, -2).colliderect((2, -9, 20, 20)), True),
        (Rect(-17, -9, 23, 5).collidepoint((-8.29, -4.87)), False),
        (Rect(20, -13, 12, 15).collidepoint((29.25, -13.01)), True),
        (Rect(8, -16, 28, 24).contains((15, 9, 7, -5)), False),
        (Rect(3, 0, 8, 4).contains((3, 4, 6, 0)), False),
        (tuple(Rect(1.7, -1.7, 3.9, 2.2)), (1, -1, 3, 2)),
        (_set(Rect(0, 0, 4, 4), "right", 10.9), (6, 0, 4, 4)),
        (bool(Rect(0, 0, 0, 5)), False),
        (bool(Rect(0, 0, -1, 5)), True),
    ],
)
def test_matches_pygame_semantics(actual: object, expected: object) -> None:
    assert actual == expected


def test_constructors_and_positional_setters() -> None:
    rect = Rect((1, 2), (30, 20))
    assert rect == Rect((1, 2, 30, 20)) == Rect(rect) == (1, 2, 30, 20)
    rect.midbottom = (50, 60)
    assert rect.topleft == (35, 40) and rect.bottomright == (65, 60)
    rect.midright = (10, 10)
    assert rect.midleft == (-20, 10)
    rect = rect.move(5, -5)
    rect.inflate_ip(-10, -10)
    rect = rect.union((0, 0, 1, 1))
    assert rect == (-10, 0, 20, 10)
    with pytest.raises(TypeError):
        hash(rect)
