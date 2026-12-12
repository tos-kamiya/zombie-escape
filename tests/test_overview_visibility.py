
from zombie_escape.engine import gfx
from zombie_escape.overview import _draw_view_footprint
from zombie_escape.render_constants import build_render_assets


def test_overview_marks_only_visible_ground_and_expands_light_at_dawn() -> None:
    assets = build_render_assets(50)
    screen = gfx.Surface((400, 300))
    base = gfx.Color(80, 80, 80)
    for count, dawn, lit in [(0, False, False), (2, False, True), (0, True, True)]:
        screen.fill(base)
        _draw_view_footprint(
            screen,
            assets,
            (800, 600),
            (400, 300),
            flashlight_count=count,
            facing=0,
            dawn=dawn,
        )
        assert screen.get_at((20, 150)) == base
        assert screen.get_at((200, 150)).r > base.r
        # 230 world units ahead is inside the frustum but beyond the base light.
        assert (screen.get_at((200, 35)).r > base.r) == lit
        # The far edge is wider than the near edge.
        assert screen.get_at((300, 35)) != base
        assert screen.get_at((300, 220)) == base
