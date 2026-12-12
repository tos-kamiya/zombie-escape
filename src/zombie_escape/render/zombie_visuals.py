from __future__ import annotations

import math
from functools import lru_cache
from typing import TYPE_CHECKING

import numpy as np  # type: ignore
import pygame

from ..directions import angle_bin_from_vector
from ..entities_constants import (
    PATROL_BOT_PARALYZE_BLINK_MS,
    PATROL_BOT_PARALYZE_MARKER_COLOR,
    ZOMBIE_DOG_LONG_AXIS_RATIO,
    ZOMBIE_DOG_SHORT_AXIS_RATIO,
    ZOMBIE_RADIUS,
    ZombieKind,
)
from ..render_assets import (
    build_zombie_directional_surfaces,
    build_zombie_dog_directional_surfaces,
    draw_tracker_nose,
)
from ..render_constants import ANGLE_BINS, ZOMBIE_NOSE_COLOR
from .entity_overlays import apply_zombie_kind_overlay, draw_paralyze_marker_overlay

if TYPE_CHECKING:
    from ..entities.zombie import TrappedZombie, Zombie
    from ..entities.zombie_dog import ZombieDog


def build_grayscale_image(source: pygame.Surface) -> pygame.Surface:
    image = source.copy()
    rgb = pygame.surfarray.pixels3d(image)
    alpha = pygame.surfarray.pixels_alpha(image)
    gray = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]).astype(
        np.uint8
    )
    rgb[:, :, 0] = gray
    rgb[:, :, 1] = gray
    rgb[:, :, 2] = gray
    del rgb, alpha
    return image


@lru_cache(maxsize=512)
def zombie_frame(
    kind: ZombieKind,
    radius: int,
    facing: int,
    side: int,
    target_bin: int | None,
    trapped: bool = False,
) -> pygame.Surface:
    base = build_zombie_directional_surfaces(
        radius, draw_hands=False, is_trapped=trapped
    )[facing]
    if trapped or kind == ZombieKind.NORMAL:
        return base
    target = None
    if target_bin is not None:
        angle = target_bin * (math.tau / ANGLE_BINS)
        target = (math.cos(angle), math.sin(angle))
    return apply_zombie_kind_overlay(
        base_surface=base,
        kind=kind,
        facing_bin=facing,
        collision_radius=radius,
        wall_hug_side=side,
        wall_hug_last_side_has_wall=bool(side),
        lineformer_target_pos=target,
        zombie_pos=(0.0, 0.0),
    )


@lru_cache(maxsize=128)
def dog_frame(
    long_axis: float,
    short_axis: float,
    facing: int,
    variant: str,
    tail_side: float,
    trapped: bool = False,
) -> pygame.Surface:
    base = build_zombie_dog_directional_surfaces(
        long_axis, short_axis, is_trapped=trapped
    )[facing]
    if trapped or variant == "normal":
        return base
    image = base.copy()
    angle = facing * (math.tau / ANGLE_BINS)
    if variant == "nimble":
        radius = max(1, round(short_axis / 3.0))
        rear = max(1, round(long_axis * 0.35))
        side = max(1, round(radius * 0.9))
        forward_x, forward_y = math.cos(angle), math.sin(angle)
        # "right" is forward rotated by +90 degrees: (-forward_y, forward_x).
        center_x, center_y = image.get_rect().center
        tail_x = center_x - forward_x * rear - forward_y * tail_side * side
        tail_y = center_y - forward_y * rear + forward_x * tail_side * side
        pygame.draw.circle(image, (230, 40, 40), (round(tail_x), round(tail_y)), radius)
    elif variant == "tracker":
        draw_tracker_nose(
            image,
            radius=max(1, round(short_axis * 0.5)),
            angle_rad=angle,
            color=ZOMBIE_NOSE_COLOR,
            offset_scale=0.55,
        )
    return image


def with_status(
    frame: pygame.Surface, size: float, paralyzed_at_ms: int | None, carbonized: bool
) -> pygame.Surface:
    if paralyzed_at_ms is None and not carbonized:
        return frame
    phase = (
        None
        if paralyzed_at_ms is None
        else (paralyzed_at_ms // PATROL_BOT_PARALYZE_BLINK_MS) % 2
    )
    return _status_frame(frame, size, phase, carbonized)


@lru_cache(maxsize=128)
def _status_frame(
    frame: pygame.Surface, size: float, phase: int | None, carbonized: bool
) -> pygame.Surface:
    if phase is not None:
        frame = frame.copy()
        draw_paralyze_marker_overlay(
            surface_out=frame,
            now_ms=phase * PATROL_BOT_PARALYZE_BLINK_MS,
            blink_ms=PATROL_BOT_PARALYZE_BLINK_MS,
            center=frame.get_rect().center,
            size=max(6, int(size * 0.8)),
            color=PATROL_BOT_PARALYZE_MARKER_COLOR,
            offset=int(size * 0.4),
        )
    return build_grayscale_image(frame) if carbonized else frame


def zombie_image(actor: Zombie) -> pygame.Surface:
    side = 0
    if (
        actor.kind == ZombieKind.WALL_HUGGER
        and actor.wall_hug_last_side_has_wall
        and actor.wall_hug_side
    ):
        side = 1 if actor.wall_hug_side > 0 else -1
    target = None
    if actor.kind == ZombieKind.LINEFORMER:
        target = actor.facing_bin
        if actor.lineformer_target_pos is not None:
            x, y = actor.lineformer_target_pos
            direction = angle_bin_from_vector(x - actor.x, y - actor.y)
            if direction is not None:
                target = direction
    frame = zombie_frame(actor.kind, actor.radius, actor.facing_bin, side, target)
    return with_status(frame, actor.radius, actor.paralyzed_at_ms, actor.carbonized)


def trapped_image(actor: TrappedZombie) -> pygame.Surface:
    if actor.kind == ZombieKind.DOG:
        base = ZOMBIE_RADIUS * 2.0
        frame = dog_frame(
            base * ZOMBIE_DOG_LONG_AXIS_RATIO,
            base * ZOMBIE_DOG_SHORT_AXIS_RATIO,
            actor.facing_bin,
            "normal",
            0,
            trapped=True,
        )
    else:
        frame = zombie_frame(
            actor.kind, int(actor.radius), actor.facing_bin, 0, None, trapped=True
        )
    return with_status(frame, actor.radius, None, actor.carbonized)


def dog_image(actor: ZombieDog) -> pygame.Surface:
    frame = dog_frame(
        actor.long_axis,
        actor.short_axis,
        actor.facing_bin,
        actor.variant.value,
        actor.nimble_tail_side,
    )
    return with_status(frame, actor.short_axis, actor.paralyzed_at_ms, actor.carbonized)
