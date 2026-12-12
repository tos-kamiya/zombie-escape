from zombie_escape.entities import Zombie
from zombie_escape.entity_group import Entity, EntityGroup
from zombie_escape.models import Groups


def test_membership_and_kill_across_independent_groups() -> None:
    actor = Entity()
    world = EntityGroup[Entity]()
    subset = EntityGroup[Entity]()
    assert not actor.alive()
    world.add(actor)
    subset.add(actor)
    world.remove(actor)
    world.remove(actor)
    assert actor.alive() and actor in subset
    world.add(actor)
    actor.kill()
    actor.kill()
    assert not actor.alive()
    assert not world and not subset
    world.add(actor)
    assert actor.alive()


def test_layers_keep_insertion_order_and_ignore_duplicates() -> None:
    a, b, c, d = Entity(), Entity(), Entity(), Entity()
    group = EntityGroup[Entity]()
    group.add(a, layer=2)
    group.extend([b, c], layer=1)
    group.add(d, layer=-1)
    group.add(a, layer=0)
    assert list(group) == [d, b, c, a]
    group.remove(b)
    group.add(b, layer=1)
    assert list(group) == [d, c, b, a]


def test_iteration_snapshot_survives_removal_and_spawn() -> None:
    first, second, third = Entity(), Entity(), Entity()
    group = EntityGroup([first, second])
    it = iter(group)
    assert next(it) is first
    second.kill()
    group.add(third)
    assert list(it) == [second]
    assert list(group) == [first, third]


def test_zombie_death_removes_both_memberships_and_games_are_isolated() -> None:
    groups = Groups()
    zombie = Zombie(50, 50)
    groups.all_sprites.add(zombie, layer=1)
    groups.zombie_group.add(zombie)
    other = Groups()
    assert not other.all_sprites and not other.zombie_group
    zombie.take_damage(zombie.max_health, now_ms=10)
    assert not zombie.alive()
    assert not groups.zombie_group and not groups.all_sprites
