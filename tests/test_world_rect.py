from random import Random

import pytest

from zombie_escape.engine.rect import Rect
from zombie_escape.entities import Camera, Player
from zombie_escape.world_rect import WorldRect


def test_integer_bounds_match_pygame_geometry() -> None:
    rng = Random(421)
    for _ in range(500):
        x, y = rng.randint(-50, 50), rng.randint(-50, 50)
        w, h = rng.randint(1, 60), rng.randint(1, 60)
        rect = WorldRect(x, y, w, h)
        reference = Rect(x, y, w, h)
        assert rect.center == reference.center
        assert rect.size == reference.size
        dx, dy = rng.randint(-20, 20), rng.randint(-20, 20)
        assert tuple(rect.move(dx, dy)) == tuple(reference.move(dx, dy))
        dw, dh = max(-w, dx), max(-h, dy)
        assert tuple(rect.inflate(dw, dh)) == tuple(reference.inflate(dw, dh))
        bounds = WorldRect(dx, dy, 30, 31)
        assert tuple(rect.clamp(bounds)) == tuple(reference.clamp(Rect(bounds)))
        assert rect.colliderect(bounds) == reference.colliderect(Rect(bounds))
        assert rect.topleft == (x, y)
        rect.center = reference.center = dx, dy
        assert tuple(rect) == tuple(reference)


@pytest.mark.parametrize("size", [1, 4, 5])
def test_touching_edges_and_empty_rects_do_not_overlap(size: int) -> None:
    rect = WorldRect(-3, 8, size, size)
    assert rect.collidepoint(rect.topleft)
    assert not rect.collidepoint((rect.right, rect.top))
    assert not rect.collidepoint((rect.left, rect.bottom))
    assert not rect.colliderect(rect.move(size, 0))
    assert not rect.colliderect(rect.move(0, size))
    assert not rect.colliderect(WorldRect(-3, 8, 0, size))
    assert rect.colliderect(rect.move(size - 1, 0))


def test_camera_translation_preserves_world_bounds() -> None:
    player = Player(600, 400)
    before = player.rect.copy()
    camera = Camera(1200, 900)
    camera.update(player)
    projected = camera.apply(player)
    assert projected == before.move(*camera.camera.topleft)
    assert projected is not player.rect
    assert player.rect == before
