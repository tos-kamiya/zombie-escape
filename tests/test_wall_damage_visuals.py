
from zombie_escape.colors import get_environment_palette
from zombie_escape.engine import gfx
from zombie_escape.entities.walls import _damage_overlay_variant_index
from zombie_escape.render_assets import (
    paint_wall_damage_overlay,
    resolve_wall_colors,
)


def test_resolve_wall_colors_gets_significantly_darker_with_damage() -> None:
    palette = get_environment_palette(None)
    healthy_fill, healthy_border = resolve_wall_colors(
        health_ratio=1.0,
        palette_category="inner_wall",
        palette=palette,
    )
    damaged_fill, damaged_border = resolve_wall_colors(
        health_ratio=0.0,
        palette_category="inner_wall",
        palette=palette,
    )
    assert sum(damaged_fill) < sum(healthy_fill)
    assert sum(damaged_border) < sum(healthy_border)


def test_wall_damage_overlay_is_deterministic_for_same_seed() -> None:
    base = (120, 110, 100, 255)
    left = gfx.Surface((48, 48), gfx.SRCALPHA)
    right = gfx.Surface((48, 48), gfx.SRCALPHA)
    left.fill(base)
    right.fill(base)

    paint_wall_damage_overlay(left, health_ratio=0.35, seed=1234)
    paint_wall_damage_overlay(right, health_ratio=0.35, seed=1234)

    assert gfx.image.tobytes(left, "RGBA") == gfx.image.tobytes(right, "RGBA")


def test_wall_damage_overlay_variant_uses_3x3_position_pattern() -> None:
    indices = {
        _damage_overlay_variant_index(x=x * 50, y=y * 50, width=50, height=50)
        for y in range(3)
        for x in range(3)
    }
    assert indices == set(range(9))
