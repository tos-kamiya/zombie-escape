import random

from zombie_escape.entities.survivor import (
    SURVIVOR_GENDERS,
    SURVIVOR_HAIRS,
    SURVIVOR_SKINS,
    Survivor,
    random_survivor_character,
)
from zombie_escape.rng import get_rng, seed_rng


def test_survivors_get_valid_varied_looks() -> None:
    random.seed(1)
    looks = {Survivor(0, 0, is_buddy=i % 2 == 0).character for i in range(60)}
    for look in looks:
        assert look[0] in SURVIVOR_GENDERS
        assert look[1] in SURVIVOR_HAIRS
        assert look[2] in SURVIVOR_SKINS
    assert len(looks) > 10
    assert {look[0] for look in looks} == set(SURVIVOR_GENDERS)


def test_survivor_look_does_not_consume_seeded_rng() -> None:
    seed_rng(42)
    expected = get_rng().random()
    seed_rng(42)
    random_survivor_character()
    assert get_rng().random() == expected
