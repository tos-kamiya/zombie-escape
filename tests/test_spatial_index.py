from types import SimpleNamespace
from typing import Any

from zombie_escape.engine.rect import Rect
from zombie_escape.entities import PatrolBot, Player, Survivor, Zombie, ZombieDog
from zombie_escape.entity_group import EntityGroup
from zombie_escape.gameplay.spatial_index import (
    SpatialIndex,
    SpatialKind,
    kind_for_entity,
)


def _make_sprite(center: tuple[int, int]) -> Any:
    spr = SimpleNamespace()
    spr.rect = Rect(0, 0, 10, 10)
    spr.rect.center = center
    return spr


def test_query_cells_filters_by_cell_window_and_kind() -> None:
    index = SpatialIndex(cell_size=32)
    zombie = _make_sprite((32, 32))  # (1,1)
    dog = _make_sprite((64, 32))  # (2,1)
    far = _make_sprite((160, 160))  # (5,5)
    index.insert(zombie, SpatialKind.ZOMBIE)
    index.insert(dog, SpatialKind.ZOMBIE_DOG)
    index.insert(far, SpatialKind.ZOMBIE)

    found = index.query_cells(
        min_cell_x=0,
        max_cell_x=2,
        min_cell_y=0,
        max_cell_y=2,
        kinds=SpatialKind.ZOMBIE,
    )
    assert zombie in found
    assert dog not in found
    assert far not in found


def test_query_cells_returns_empty_when_window_invalid() -> None:
    index = SpatialIndex(cell_size=32)
    found = index.query_cells(
        min_cell_x=2,
        max_cell_x=1,
        min_cell_y=0,
        max_cell_y=0,
        kinds=SpatialKind.ALL,
    )
    assert found == []


def test_rebuild_classifies_entities_and_filters_by_kind() -> None:
    player = Player(40, 40)
    zombie = Zombie(48, 40)
    dog = ZombieDog(52, 40)
    survivor = Survivor(44, 48)
    bot = PatrolBot(40, 56)
    group = EntityGroup([player, zombie, dog, survivor, bot])

    assert kind_for_entity(player) == SpatialKind.PLAYER
    assert kind_for_entity(zombie) == SpatialKind.ZOMBIE
    assert kind_for_entity(dog) == SpatialKind.ZOMBIE_DOG
    assert kind_for_entity(survivor) == SpatialKind.SURVIVOR
    assert kind_for_entity(bot) == SpatialKind.PATROL_BOT

    index = SpatialIndex(cell_size=32)
    index.rebuild(group)

    zombies = index.query_radius(
        (45, 45), 40, kinds=SpatialKind.ZOMBIE | SpatialKind.ZOMBIE_DOG
    )
    assert set(zombies) == {zombie, dog}
    assert index.query_radius((45, 45), 40, kinds=SpatialKind.SURVIVOR) == [survivor]

    zombie.kill()
    index.rebuild(group)
    assert index.query_radius(
        (45, 45), 40, kinds=SpatialKind.ZOMBIE | SpatialKind.ZOMBIE_DOG
    ) == [dog]
