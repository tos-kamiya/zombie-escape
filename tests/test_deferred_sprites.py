import pytest

from zombie_escape.colors import get_environment_palette
from zombie_escape.engine import gfx
from zombie_escape.engine.rect import Rect
from zombie_escape.entities import (
    CarrierBot,
    EmptyFuelCan,
    Flashlight,
    FuelCan,
    FuelStation,
    Material,
    PatrolBot,
    ReinforcedWall,
    RubbleWall,
    Shoes,
    SpikyPlant,
    SteelBeam,
    Wall,
)
from zombie_escape.render_constants import ANGLE_BINS


def test_simulation_needs_no_surfaces(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("Simulation created a surface")

    monkeypatch.setattr(gfx, "Surface", unexpected)
    patrol = PatrolBot(10, 20)
    patrol._set_indicator_mode("waiting")
    patrol._update_facing_from_movement(0, 1)
    carrier = CarrierBot(10, 20)
    carrier._reverse_direction()
    material = Material(10, 20)
    material.place_at(30, 40)
    for cls in (SpikyPlant, FuelCan, EmptyFuelCan, FuelStation, Flashlight, Shoes):
        assert cls(10, 20).rect.center == (10, 20)
    palette = get_environment_palette(None)
    for wall_type in (Wall, ReinforcedWall, RubbleWall):
        wall = wall_type(10, 20, 50, 50, health=4, palette=palette)
        wall._take_damage()
        wall.set_palette(palette, force=True)
        assert wall.collides_rect(material.rect)
    SteelBeam(10, 20, 50, health=4, palette=palette)._take_damage()


def test_robot_frames_follow_state_without_moving_bounds() -> None:
    patrol = PatrolBot(12, 23)
    bounds = patrol.rect.copy()
    markers = set()
    for mode in ("auto", "waiting", "player"):
        patrol._set_indicator_mode(mode)
        for facing in range(ANGLE_BINS):
            patrol._set_facing_bin(facing)
            assert patrol.rect == bounds
            assert patrol.image.get_size() == bounds.size
        markers.add(gfx.image.tobytes(patrol.image, "RGBA"))
    assert len(markers) == 3
    for axis in ("x", "y"):
        carrier = CarrierBot(12, 23, axis=axis)
        original = carrier.image
        carrier._reverse_direction()
        assert carrier.rect.center == (12, 23)
        assert carrier.image is not original
        carrier._reverse_direction()
        assert carrier.image is original


def test_fixed_item_frames_match_bounds() -> None:
    for cls in (
        Material,
        SpikyPlant,
        FuelCan,
        EmptyFuelCan,
        FuelStation,
        Flashlight,
        Shoes,
    ):
        item = cls(10, 20)
        assert item.image.get_size() == item.rect.size
        assert item.image is item.image


@pytest.mark.parametrize("wall_type", [Wall, ReinforcedWall, RubbleWall])
def test_wall_frame_changes_only_after_damage_or_palette_update(
    wall_type: type[Wall],
) -> None:
    palette = get_environment_palette(None)
    wall = wall_type(10, 20, 50, 50, health=4, palette=palette)
    original = wall.image
    wall.set_palette(palette)
    assert wall.image is original
    wall._take_damage()
    damaged = wall.image
    assert gfx.image.tobytes(damaged, "RGBA") != gfx.image.tobytes(
        original, "RGBA"
    )
    wall.set_palette(palette, force=True)
    assert wall.image is not damaged
    assert wall.rect == Rect(10, 20, 50, 50)


def test_beam_destroyed_before_first_draw_keeps_last_intact_frame() -> None:
    palette = get_environment_palette(None)
    beam = SteelBeam(10, 20, 50, health=2, palette=palette)
    reference = SteelBeam(10, 20, 50, health=2, palette=palette)
    reference._take_damage()
    beam._take_damage()
    beam._take_damage()
    assert gfx.image.tobytes(beam.image, "RGBA") == gfx.image.tobytes(
        reference.image, "RGBA"
    )
