from types import SimpleNamespace
from typing import Any

import pytest

from zombie_escape.colors import get_environment_palette
from zombie_escape.engine.rect import Rect
from zombie_escape.entities import (
    Car,
    Player,
    SteelBeam,
    Survivor,
    Wall,
    spritecollideany_walls,
)
from zombie_escape.entity_group import EntityGroup
from zombie_escape.gameplay import entity_interactions
from zombie_escape.gameplay.spawn import place_new_car
from zombie_escape.hitboxes import Hitbox, collide_circle_custom
from zombie_escape.render_constants import ANGLE_BINS
from zombie_escape.world_grid import build_wall_index


def test_circle_contact_uses_custom_center_and_includes_tangency() -> None:
    actor = SimpleNamespace(
        rect=SimpleNamespace(center=(0, 0), width=10, height=10),
        radius=5,
        collision_radius=4,
    )
    target = SimpleNamespace(get_collision_circle=lambda: ((7, 0), 3))
    assert collide_circle_custom(actor, target)
    assert Hitbox.scaled(actor, 0.8).touches(target)
    target.get_collision_circle = lambda: ((8, 0), 3)
    assert not collide_circle_custom(actor, target)
    assert not Hitbox.scaled(actor, 0.8).touches(target)


@pytest.mark.parametrize("size", [(1, 1), (3, 4), (4, 3), (0, 4)])
def test_scaled_overlap_matches_rect_edges(size: tuple[int, int]) -> None:
    source = SimpleNamespace(rect=Rect(-9, -11, 11, 15))
    box = Hitbox.scaled(source, 0.8, scale_y=0.4)
    expected = Rect(0, 0, 8, 6)
    expected.center = source.rect.center
    other = SimpleNamespace(rect=Rect(0, 0, *size))
    for x in range(-15, 5):
        for y in range(-15, 5):
            other.rect.center = x, y
            assert box.overlaps(other) == expected.colliderect(other.rect)


def test_boarding_uses_car_bounds_in_every_direction() -> None:
    car = Car(30, 40)
    for facing in range(ANGLE_BINS):
        car._set_facing_bin(facing)
        box = Hitbox.scaled(car, 0.8)
        assert box.center == car.rect.center
        assert box.radius == int(max(car.rect.size) * 0.8) / 2


def test_boarding_removes_all_contacts_without_changing_other_groups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    car = Car(100, 100)
    survivors = [Survivor(x, 100) for x in (99, 101, 200)]
    group = EntityGroup(survivors)
    ctx: Any = SimpleNamespace(
        survivor_boarding_enabled=True,
        player_in_active_car=True,
        active_car=car,
        shrunk_car=Hitbox.scaled(car, 0.8),
        game_data=None,
        state=SimpleNamespace(survivors_onboard=0, survivor_capacity=3),
    )
    monkeypatch.setattr(
        entity_interactions, "apply_passenger_speed_penalty", lambda _: None
    )
    entity_interactions._board_survivors_if_colliding(ctx=ctx, survivor_group=group)
    assert ctx.state.survivors_onboard == 2
    assert list(group) == survivors[2:]
    assert survivors[2].groups() == [group]


def test_car_placement_does_not_register_temporary_wall_groups() -> None:
    wall = Wall(70, 70, 20, 20, palette=get_environment_palette(None))
    walls = EntityGroup([wall])
    assert place_new_car(walls, Player(500, 500), [(0, 0)], 50) is not None
    assert wall.groups() == [walls]


def test_wall_search_supports_iterators_and_spatial_index() -> None:
    palette = get_environment_palette(None)
    car = Car(25, 25)
    beam = SteelBeam(0, 0, 50, palette=palette)
    wall = Wall(0, 0, 50, 50, palette=palette)
    blockers: list[Wall | SteelBeam] = [beam, wall]
    assert spritecollideany_walls(car, iter(blockers)) is beam
    index = build_wall_index([wall], cell_size=50)
    assert (
        spritecollideany_walls(
            car, (), wall_index=index, cell_size=50, grid_cols=2, grid_rows=2
        )
        is wall
    )
