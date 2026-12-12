import math
from collections import defaultdict

import pytest

from zombie_escape.engine import keys as K
from zombie_escape.entities import Car, Player
from zombie_escape.entities_constants import PLAYER_SPEED
from zombie_escape.entity_group import EntityGroup
from zombie_escape.gameplay import process_player_input
from zombie_escape.screens.gameplay import GameplayScreenRunner


def test_keyboard_and_pad_are_combined_before_normalizing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = object.__new__(GameplayScreenRunner)
    monkeypatch.setattr(
        runner,
        "_read_mouse_steering_vector",
        lambda _: pytest.fail("unexpected mouse input"),
    )
    player = Player(10, 20)
    direction = runner._resolve_steering_direction(
        player=player,
        keys=defaultdict(bool, {K.K_w: True, K.K_UP: True}),
        pad_vector=(1.0, 0.0),
    )
    assert direction == (1.0, -1.0)
    dx, dy, car_dx, car_dy = process_player_input(direction, player, None)
    assert math.hypot(dx, dy) == pytest.approx(PLAYER_SPEED)
    assert dx == -dy
    assert (car_dx, car_dy) == (0, 0)


def test_mouse_fallback_steers_mounted_car(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = object.__new__(GameplayScreenRunner)
    monkeypatch.setattr(runner, "_read_mouse_steering_vector", lambda _: (0.0, 0.3))
    player = Player(10, 20)
    car = Car(10, 20)
    EntityGroup([car])
    player.mounted_vehicle = car
    direction = runner._resolve_steering_direction(
        player=player, keys=defaultdict(bool), pad_vector=(0.0, 0.0)
    )
    assert process_player_input(direction, player, car) == (0, 0, 0, car.speed)
    assert process_player_input((0, 0), player, car) == (0, 0, 0, 0)
