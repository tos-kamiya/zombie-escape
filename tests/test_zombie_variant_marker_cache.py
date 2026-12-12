import pytest

from zombie_escape.engine import gfx
from zombie_escape.entities import TrappedZombie, Zombie, ZombieDog
from zombie_escape.entities_constants import ZombieKind
from zombie_escape.entity_group import EntityGroup
from zombie_escape.render import zombie_visuals


@pytest.mark.parametrize("actor_type", [Zombie, ZombieDog])
def test_logic_does_not_request_sprites(actor_type, monkeypatch) -> None:
    def unexpected_frame(*args, **kwargs):
        pytest.fail("simulation requested a sprite")

    monkeypatch.setattr(zombie_visuals, "zombie_frame", unexpected_frame)
    monkeypatch.setattr(zombie_visuals, "dog_frame", unexpected_frame)
    actor = actor_type(100.8, 110.6)
    group = EntityGroup([actor])
    bounds = actor.rect.copy()
    actor._update_facing_from_movement(0, 1)
    assert actor.rect == bounds
    assert actor.rect.center == (100, 110)
    actor.carbonize()
    assert actor.carbonized
    assert actor in group


def test_wall_hugger_marker_cache_uses_three_states() -> None:
    zombie = Zombie(100, 100, kind=ZombieKind.WALL_HUGGER)
    zombie.wall_hug_side = 1.0
    idle = zombie.image
    zombie.wall_hug_last_side_has_wall = True
    right = zombie.image
    zombie.wall_hug_side = -1.0
    left = zombie.image
    assert len({idle, right, left}) == 3
    zombie.wall_hug_side = 1.0
    assert zombie.image is right


def test_lineformer_marker_cache_quantizes_target_to_16_bins() -> None:
    zombie = Zombie(100, 100, kind=ZombieKind.LINEFORMER)
    zombie.lineformer_target_pos = (200, 100)
    east = zombie.image
    zombie.lineformer_target_pos = (200, 101)
    assert zombie.image is east
    zombie.lineformer_target_pos = (100, 200)
    assert zombie.image is not east


@pytest.mark.parametrize("kind", [ZombieKind.NORMAL, ZombieKind.DOG])
def test_sprite_bounds_and_status_are_independent(kind: ZombieKind) -> None:
    actor = ZombieDog(50, 50) if kind == ZombieKind.DOG else Zombie(50, 50)
    trapped = TrappedZombie(
        50, 50, kind, 100, 100, 0, actor.radius, actor.collision_radius, 600
    )
    assert actor.rect.size == actor.image.get_size()
    assert trapped.rect.size == trapped.image.get_size()
    original = actor.image
    pixels = gfx.image.tobytes(original, "RGBA")
    actor.paralyzed_at_ms = 0
    assert actor.image is not original
    actor.paralyzed_at_ms = None
    assert actor.image is original
    actor.carbonize()
    assert actor.image is not original
    assert gfx.image.tobytes(original, "RGBA") == pixels
