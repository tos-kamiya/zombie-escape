import pytest

from zombie_escape.colors import get_environment_palette
from zombie_escape.engine import gfx
from zombie_escape.engine.rect import Rect
from zombie_escape.entities.walls import Wall
from zombie_escape.render import perspective
from zombie_escape.render.shadows import _WALL_SHADOW_CHUNK, _WallShadowCache

CELL = 50


def test_wall_shadow_chunks_cover_only_walled_areas() -> None:
    cache = _WallShadowCache()
    walls = {(1, 1)}
    cache.refresh(walls, None, None, CELL)
    assert cache.chunk(0, 0, CELL, 96) is not None
    far = 3000 // _WALL_SHADOW_CHUNK
    assert cache.chunk(far, far, CELL, 96) is None


def test_wall_shadow_cache_drops_chunks_when_walls_change() -> None:
    cache = _WallShadowCache()
    walls = {(1, 1), (8, 8)}
    outer = {(8, 8)}
    cache.refresh(walls, set(), outer, CELL)
    assert cache.cells == {(1, 1)}
    assert cache.chunk(0, 0, CELL, 96) is not None
    walls.discard((1, 1))
    cache.refresh(walls, set(), outer, CELL)
    assert cache.cells == set()
    assert cache.chunk(0, 0, CELL, 96) is None


def _faces_drawn(
    monkeypatch: pytest.MonkeyPatch, solid_cells: set[tuple[int, int]]
) -> int:
    calls: list[object] = []
    monkeypatch.setattr(
        perspective.gfx.draw, "polygon", lambda *a, **k: calls.append(a)
    )
    surface = gfx.Surface((200, 200))
    wall = Wall(CELL, CELL, CELL, CELL, palette=get_environment_palette(None))
    perspective._draw_wall(surface, wall, Rect(20, 20, CELL, CELL), solid_cells)
    return len(calls)


def test_wall_skips_faces_shared_with_neighbours(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alone = _faces_drawn(monkeypatch, set())
    boxed_in = _faces_drawn(
        monkeypatch, {(0, CELL), (2 * CELL, CELL), (CELL, 2 * CELL)}
    )
    assert alone > 0
    assert boxed_in == 0
