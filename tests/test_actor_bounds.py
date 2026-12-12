import pytest

from zombie_escape import render_assets
from zombie_escape.engine import gfx
from zombie_escape.entities import Car, Player, Survivor
from zombie_escape.render import actor_visuals
from zombie_escape.render_constants import ANGLE_BINS


def test_simulation_does_not_build_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("Simulation requested sprite assets")

    monkeypatch.setattr(actor_visuals, "car_image", unexpected)
    for name in (
        "build_player_directional_surfaces",
        "build_survivor_directional_surfaces",
        "build_zombie_directional_surfaces",
    ):
        monkeypatch.setattr(render_assets, name, unexpected)
    player = Player(11, 15)
    for human in (player, Survivor(11, 15)):
        human._set_facing_bin(3)
        human._update_bounds(1.25)
        assert human.rect.center == (11, 15)
    player.set_zombified_visual()
    car = Car(11, 15)
    car.update_facing_from_input(1, 1)
    car._take_damage(10)
    assert car.rect.center == (11, 15)


@pytest.mark.parametrize("character", ["mbl", "fgd"])
def test_player_bounds_match_original_frames(character: str) -> None:
    player = Player(100, 120, character=character)
    for facing in range(ANGLE_BINS):
        player._set_facing_bin(facing)
        base = player.directional_images[facing]
        assert player.rect.size == base.get_size()
        player._update_bounds(1.25)
        assert player.rect.size == tuple(int(n * 1.25) for n in base.get_size())
        assert player.rect.center == (100, 120)
        assert player.image.get_size() == player.rect.size
    player.set_zombified_visual()
    assert player.rect.size == player.directional_images[player.facing_bin].get_size()


@pytest.mark.parametrize("buddy", [True, False])
def test_survivor_jump_preserves_center(buddy: bool) -> None:
    survivor = Survivor(11, 15, is_buddy=buddy)
    assert survivor.rect.size == survivor.directional_images[0].get_size()
    survivor._update_bounds(1.25)
    assert survivor.image.get_size() == survivor.rect.size
    survivor._set_facing_bin(1)
    assert survivor.rect.size == survivor.directional_images[1].get_size()
    assert survivor.rect.center == (11, 15)


@pytest.mark.parametrize("appearance", ["default", "disabled"])
def test_car_bounds_and_damage_colors(appearance: str) -> None:
    car = Car(100, 120, appearance=appearance)
    for facing in range(ANGLE_BINS):
        car._set_facing_bin(facing)
        assert car.rect.size == car.image.get_size()
        assert car.rect.center == (100, 120)
    healthy = gfx.image.tobytes(car.image, "RGBA")
    car._take_damage(car.max_health * 0.5)
    damaged = gfx.image.tobytes(car.image, "RGBA")
    car._take_damage(car.max_health * 0.3)
    critical = gfx.image.tobytes(car.image, "RGBA")
    assert len({healthy, damaged, critical}) == 3
    car.health = car.max_health
    assert gfx.image.tobytes(car.image, "RGBA") == healthy
