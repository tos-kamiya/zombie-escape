from zombie_escape.engine import gfx
from zombie_escape.render.figure import _RIM_X, _RIM_Y, _draw_silhouette_rim

RIM = (12, 10, 10)


def test_rim_reaches_just_past_silhouette_edges() -> None:
    surface = gfx.Surface((40, 40))
    surface.fill((200, 200, 200))
    square = [(10, 10), (20, 10), (20, 20), (10, 20)]
    _draw_silhouette_rim(surface, [square], RIM)
    # The rim reaches past every edge, further up and down than sideways.
    assert surface.get_at((10 - _RIM_X, 15))[:3] == RIM
    assert surface.get_at((20 + _RIM_X, 15))[:3] == RIM
    assert surface.get_at((15, 10 - _RIM_Y))[:3] == RIM
    assert surface.get_at((15, 20 + _RIM_Y))[:3] == RIM
    assert surface.get_at((10 - _RIM_X - 1, 15))[:3] == (200, 200, 200)
    assert surface.get_at((15, 10 - _RIM_Y - 1))[:3] == (200, 200, 200)


def test_rim_opacity_blends_with_background() -> None:
    surface = gfx.Surface((40, 40))
    surface.fill((0, 0, 0))
    square = [(10, 10), (20, 10), (20, 20), (10, 20)]
    _draw_silhouette_rim(surface, [square], (200, 200, 200), 128)
    red = surface.get_at((10 - _RIM_X, 15))[0]
    assert 90 <= red <= 110
