"""Pillow-backed drawing layer; expected values were taken from pygame-ce."""

import pytest

from zombie_escape.engine import gfx


@pytest.mark.parametrize(
    ("size", "angle", "expected"),
    [
        ((26, 14), 30, (29, 25)),
        ((20, 20), 45, (28, 28)),
        ((13, 7), 100, (9, 14)),
        ((9, 31), -63.5, (31, 21)),
        ((26, 14), 90, (14, 26)),
    ],
)
def test_rotate_size_matches_pygame(size, angle, expected) -> None:
    assert gfx.transform.rotate(gfx.Surface(size), angle).get_size() == expected


def test_fill_and_blit_honor_clip() -> None:
    surface = gfx.Surface((10, 10))
    surface.fill((10, 20, 30))
    surface.set_clip((2, 2, 3, 3))
    surface.fill((200, 0, 0))
    assert surface.get_at((1, 1)) == (10, 20, 30, 255)
    assert surface.get_at((2, 2)) == (200, 0, 0, 255)
    assert surface.get_at((5, 5)) == (10, 20, 30, 255)

    stamp = gfx.Surface((10, 10))
    stamp.fill((0, 255, 0))
    surface.set_clip((6, 6, 2, 2))
    surface.blit(stamp, (0, 0))
    surface.set_clip(None)
    assert surface.get_at((6, 6)) == (0, 255, 0, 255)
    assert surface.get_at((8, 8)) == (10, 20, 30, 255)


def test_color_names_and_attributes() -> None:
    assert gfx.Color("red") == (255, 0, 0, 255)
    color = gfx.Color(1, 2, 3)
    assert (color.r, color.g, color.b, color.a) == (1, 2, 3, 255)


def test_alpha_blit_onto_opaque_surface() -> None:
    target = gfx.Surface((4, 4))
    target.fill((0, 0, 0))
    overlay = gfx.Surface((4, 4), gfx.SRCALPHA)
    overlay.fill((255, 255, 255, 0))
    overlay.fill((255, 255, 255, 255), (1, 1, 2, 2))
    target.blit(overlay, (0, 0))
    assert target.get_at((0, 0)) == (0, 0, 0, 255)
    assert target.get_at((1, 1)) == (255, 255, 255, 255)


def test_whole_surface_multiply_blend() -> None:
    target = gfx.Surface((3, 3))
    target.fill((200, 100, 50))
    light = gfx.Surface((3, 3))
    light.fill((255, 128, 0))
    target.blit(light, (0, 0), special_flags=gfx.BLEND_RGB_MULT)
    r, g, b, _ = target.get_at((1, 1))
    assert r == 200 and abs(g - 50) <= 1 and b == 0


def test_filled_circle_is_two_radius_wide() -> None:
    surface = gfx.Surface((20, 20))
    gfx.draw.circle(surface, (255, 255, 255), (10, 10), 5)
    box = surface.get_bounding_rect()
    lit = [
        (x, y) for x in range(20) for y in range(20) if surface.get_at((x, y))[0]
    ]
    xs = [p[0] for p in lit]
    ys = [p[1] for p in lit]
    assert (min(xs), max(xs), min(ys), max(ys)) == (5, 14, 5, 14)
    assert box.size == (20, 20)


@pytest.mark.parametrize("flags", [0, gfx.SRCALPHA])
def test_filled_polygons_matches_polygon_calls(flags) -> None:
    faces = [
        ((200, 40, 30), [(2, 3), (20, 5), (14, 22)]),
        ((30, 160, 90), [(10, 1), (28, 10), (25, 27), (4, 18)]),
        ((200, 40, 30), [(0, 29), (15, 12), (29, 29)]),
        ((240, 240, 40, 128), [(5, 5), (25, 5), (25, 25), (5, 25)]),
    ]
    one_by_one = gfx.Surface((30, 30), flags)
    batched = gfx.Surface((30, 30), flags)
    for color, points in faces:
        gfx.draw.polygon(one_by_one, color, points)
    gfx.draw.filled_polygons(batched, faces)
    assert batched.image.tobytes() == one_by_one.image.tobytes()


def test_subsurface_returns_independent_copy() -> None:
    source = gfx.Surface((6, 6), gfx.SRCALPHA)
    source.fill((10, 20, 30, 255))
    cropped = source.subsurface((1, 1, 3, 3))
    cropped.fill((200, 100, 50, 255))
    assert source.get_at((2, 2)) == (10, 20, 30, 255)
    assert cropped.get_at((1, 1)) == (200, 100, 50, 255)


def test_alpha_rows_matches_row_major_layout() -> None:
    rgba = gfx.Surface((3, 2), gfx.SRCALPHA)
    rgba.set_at((2, 1), (10, 20, 30, 180))
    rows = gfx.surfarray.alpha_rows(rgba)
    assert rows.shape == (2, 3)
    assert int(rows[1, 2]) == 180
    assert int(rows[0, 0]) == 0

    opaque = gfx.Surface((3, 2))
    opaque_rows = gfx.surfarray.alpha_rows(opaque)
    assert opaque_rows.shape == (2, 3)
    assert int(opaque_rows.min()) == 255 and int(opaque_rows.max()) == 255
