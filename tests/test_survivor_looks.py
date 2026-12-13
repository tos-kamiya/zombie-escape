import random

from zombie_escape.entities.humanoid import (
    CHARACTER_GENDERS,
    CHARACTER_HAIRS,
    CHARACTER_SKINS,
    random_character,
)
from zombie_escape.entities.survivor import Survivor
from zombie_escape.entities.zombie import Zombie
from zombie_escape.entities_constants import ZombieKind
from zombie_escape.render.figure import _zombie_hair
from zombie_escape.render_assets.characters import _HAIR_COLORS
from zombie_escape.rng import get_rng, seed_rng


def test_survivors_get_valid_varied_looks() -> None:
    random.seed(1)
    looks = {Survivor(0, 0, is_buddy=i % 2 == 0).character for i in range(60)}
    for look in looks:
        assert look[0] in CHARACTER_GENDERS
        assert look[1] in CHARACTER_HAIRS
        assert look[2] in CHARACTER_SKINS
    assert len(looks) > 10
    assert {look[0] for look in looks} == set(CHARACTER_GENDERS)


def test_survivor_look_does_not_consume_seeded_rng() -> None:
    seed_rng(42)
    expected = get_rng().random()
    seed_rng(42)
    random_character()
    assert get_rng().random() == expected


def test_zombies_get_looks_except_lineformers() -> None:
    random.seed(2)
    looks = {Zombie(0, 0).character for _ in range(40)}
    assert None not in looks
    assert len(looks) > 5
    assert Zombie(0, 0, kind=ZombieKind.LINEFORMER).character is None
    assert Zombie(0, 0, character="fyl").character == "fyl"


def test_zombie_hair_is_duller_than_living_hair() -> None:
    def spread(color: tuple[int, int, int]) -> int:
        return max(color) - min(color)

    for color in _HAIR_COLORS.values():
        dull = _zombie_hair(color)
        assert dull != color
        if spread(color) > 20:  # colorful hair loses some saturation
            assert spread(dull) < spread(color)
            assert sum(dull) < sum(color)
    # Distinct hair colors stay distinguishable after dulling.
    assert len({_zombie_hair(c) for c in _HAIR_COLORS.values()}) == len(_HAIR_COLORS)
