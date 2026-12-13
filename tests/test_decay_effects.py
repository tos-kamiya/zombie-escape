
from zombie_escape.engine import gfx
from zombie_escape.render.decay_effects import (
    BURNED_DECAY_EFFECT_DURATION_FRAMES,
    DECAY_EFFECT_DURATION_FRAMES,
    DecayingEntityEffect,
)


def test_burned_tone_is_warmer_than_grayscale() -> None:
    src = gfx.Surface((4, 4), gfx.SRCALPHA)
    src.fill((120, 120, 120, 255))

    gray = DecayingEntityEffect(src, (2, 2), tone="grayscale")
    burned = DecayingEntityEffect(src, (2, 2), tone="burned")

    gr, gg, _gb, _ga = gray.surface.get_at((1, 1))
    br, bg, bb, _ba = burned.surface.get_at((1, 1))
    assert br > bg >= bb
    assert br > gr or bg < gg


def test_burned_tone_default_duration_is_extended() -> None:
    src = gfx.Surface((6, 6), gfx.SRCALPHA)
    src.fill((120, 120, 120, 255))

    gray = DecayingEntityEffect(src, (3, 3), tone="grayscale")
    burned = DecayingEntityEffect(src, (3, 3), tone="burned")

    assert gray.duration_frames == DECAY_EFFECT_DURATION_FRAMES
    assert burned.duration_frames == BURNED_DECAY_EFFECT_DURATION_FRAMES
