from zombie_escape.engine import gfx
from zombie_escape.render.figure import _RIM_X, _RIM_Y, draw_silhouette_rim

RIM = (12, 10, 10)


def test_rim_reaches_just_past_silhouette_edges() -> None:
    surface = gfx.Surface((40, 40))
    surface.fill((200, 200, 200))
    square = [(10, 10), (20, 10), (20, 20), (10, 20)]
    draw_silhouette_rim(surface, [square], RIM)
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
    draw_silhouette_rim(surface, [square], (200, 200, 200), 128)
    red = surface.get_at((10 - _RIM_X, 15))[0]
    assert 90 <= red <= 110


def test_focused_car_gets_rim_outside_its_body() -> None:
    import numpy as np

    from zombie_escape.entities.car import Car
    from zombie_escape.render import perspective
    from zombie_escape.render.compact_car import draw_compact_car

    car = Car(0, 0)
    car.facing_bin = 13
    shots = []
    for outline in (None, (236, 236, 226)):
        surface = gfx.Surface((120, 120))
        surface.fill((30, 30, 40))
        draw_compact_car(
            surface,
            car,
            (60, 70),
            perspective._DISTANCE * perspective._SIN,
            perspective._DISTANCE * perspective._COS,
            outline=outline,
            outline_opacity=110,
        )
        shots.append(np.asarray(surface.image.convert("RGB")))
    plain, rimmed = shots
    body = (plain != (30, 30, 40)).any(axis=2)
    changed = (plain != rimmed).any(axis=2)
    assert changed.sum() > 50
    assert not (changed & body).any()
    # Every rim pixel stays within the rim margin of the actual drawn car+tires
    # (no false ground-clearance plate underneath the chassis).
    dilated = body.copy()
    for dy in range(-_RIM_Y - 1, _RIM_Y + 2):
        for dx in range(-_RIM_X - 1, _RIM_X + 2):
            dilated |= np.roll(np.roll(body, dy, axis=0), dx, axis=1)
    assert not (changed & ~dilated).any()
