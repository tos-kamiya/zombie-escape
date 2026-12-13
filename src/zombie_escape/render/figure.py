"""Articulated low-poly figures in world units."""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import lru_cache
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image, ImageDraw

from ..engine import gfx
from ..entities.player import Player
from ..entities.survivor import Survivor
from ..entities_constants import (
    HUMANOID_WALL_BASH_CYCLE_FRAMES,
    PATROL_BOT_PARALYZE_BLINK_MS,
    PATROL_BOT_PARALYZE_MARKER_COLOR,
    ZombieKind,
)
from ..render_assets.characters import _HAIR_COLORS, _SKIN_COLORS
from ..render_assets.common import ANGLE_STEP, scale_color
from ..render_constants import BUDDY_COLOR, SURVIVOR_COLOR, ZOMBIE_NOSE_COLOR
from .entity_overlays import apply_zombie_kind_overlay, draw_paralyze_marker_overlay

if TYPE_CHECKING:
    from ..entities.zombie import Zombie
    from ..entities.zombie_dog import ZombieDog

Color = tuple[int, int, int]

# Each face's shade depends only on its color and a light ratio from a few
# facing directions, so the same pairs recur in every frame.
_shade = lru_cache(maxsize=8192)(
    lambda color, ratio: scale_color(color, ratio=ratio)
)


def _dog_pose(
    draw_block: Callable[[float, float, float, float, float, float, Color], None],
    dog: ZombieDog,
    elapsed_ms: int,
    moving: bool,
    *,
    lod: int = 0,
) -> float:
    from ..entities.zombie_dog import ZombieDogMode, ZombieDogVariant

    nimble = dog.variant == ZombieDogVariant.NIMBLE
    tracker = dog.variant == ZombieDogVariant.TRACKER
    size = 0.8 if nimble else 1.2 if tracker else 1.0

    def block(
        x: float,
        y: float,
        z: float,
        length: float,
        width: float,
        height: float,
        color: Color,
    ) -> None:
        draw_block(
            x * size,
            y * size,
            z * size,
            length * size,
            width * size,
            height * size,
            color,
        )

    charging = dog.mode == ZombieDogMode.CHARGE
    crouching = charging and dog.charge_windup_frames_remaining > 0
    # Footprint following uses WANDER, even while the dog has a scent.
    following = tracker and dog.tracker_target_pos is not None and not charging
    running = moving and (charging or following) and not crouching
    phase = elapsed_ms * (1.55 if nimble else 1.0) / (63 if running else 112)
    stride = math.sin(phase) if moving and not crouching else 0.0
    stretch = 1.3 if running else 0.0
    back = 5.0 + abs(stride) * (1.3 if running else 0.6)
    if tracker:
        back += -0.5 if crouching else 1
    chest = back - (2.6 if crouching else 0)
    fur, dark, pale = (175, 44, 39), (78, 29, 29), (218, 126, 97)
    if nimble:
        fur, dark, pale = (56, 25, 35), (142, 21, 34), (232, 49, 43)
    elif tracker:
        fur, dark, pale = (44, 32, 41), (119, 23, 32), (192, 42, 37)

    head = 5.5 + stretch
    if lod >= 2:
        # Far LOD (4-5 blocks): single body, merged leg base, head + variant cue.
        block(0, 0, back, 11 + stretch, 5.2 if nimble else 6.0, 4.8, dark if nimble else fur)
        block(-0.5, 0, 0, 9.5 + stretch, 4.8, max(2.0, back), dark)
        if tracker:
            alert = following or (charging and not crouching)
            jaw = chest + 2 if alert else max(1.4, chest - 2 + stride * 0.5)
            block(head + 0.5, 0, jaw, 5.5, 5, 5, fur)
            muzzle = jaw if alert else max(0.4, jaw - 1)
            block(head + 6.0, 0, muzzle, 3.2, 3, 2.5, ZOMBIE_NOSE_COLOR)
            return (jaw + 5) * size
        block(head, 0, chest + 2, 5.2, 6.2 if nimble else 5.8, 5.2, fur)
        if nimble:
            tail = dog.nimble_tail_side + stride * 0.5
            block(-7, tail, back + 3, 1.8, 1.8, 5, (230, 40, 40))
        else:
            block(-7, stride * 0.7, back + 2.5, 2.4, 1.8, 3, dark)
        return (chest + 5) * size

    block(
        -1, 0, back, 9 + stretch, 4.5 if nimble else 5.5, 4.5, dark if nimble else fur
    )
    if tracker:
        block(3 + stretch, 0, chest - 0.8, 5, 7, 6, dark)
    else:
        block(3 + stretch, 0, chest, 4, 6, 5, fur)

    if lod == 1:
        # Medium LOD (9-11 blocks): 1 block per leg, skip eyes and fine ear tips.
        for end in (-1, 1):
            for side in (-1, 1):
                step = stride * end * (1 if running else side)
                lift = max(0, step) * 1.6
                hip = 3 + stretch if end == 1 else -4
                shoulder = chest if end == 1 else back
                paw = hip + step * (3 if running else (1.5 if nimble else 1.8))
                block((hip + paw) * 0.5, side * 2, lift, 2.6, 2.0, max(1.5, shoulder + 1.0 - lift), dark)
        if tracker:
            alert = following or (charging and not crouching)
            jaw = chest + 2 if alert else max(1.4, chest - 2 + stride * 0.5)
            block(head + 0.5, 0, jaw, 5.5, 5, 5.5, fur)
            muzzle = jaw if alert else max(0.4, jaw - 1)
            block(head + 5.8, 0, muzzle, 3.5, 3, 2.5, ZOMBIE_NOSE_COLOR)
            block(-6, 0, back + 2, 2.5, 1.6, 2, fur)
            return (jaw + 5) * size
        if nimble:
            block(head, 0, chest + 2, 5.5, 6.6, 5.5, fur)
            for side in (-1, 1):
                block(head - 1, side * 2.6, chest + 7, 2.4, 2.4, 4.5, fur)
            tail = dog.nimble_tail_side + stride * 0.5
            block(-7, tail, back + 3, 1.8, 1.8, 5, (230, 40, 40))
            return (chest + 5) * size
        block(head, 0, chest + 2, 4.8, 5.8, 5, fur)
        block(head + 3.2, 0, chest + 2, 3.2, 3.5, 2.4, pale)
        block(-7, stride * 0.7, back + 2.5, 2.6, 1.7, 3, dark)
        return chest + 5

    for end in (-1, 1):
        for side in (-1, 1):
            # Diagonal pairs trot together. In a bound the front legs reach out together.
            step = stride * end * (1 if running else side)
            lift = max(0, step) * 1.6
            hip = 3 + stretch if end == 1 else -4
            shoulder = chest if end == 1 else back
            paw = hip + step * (3 if running else (1.5 if nimble else 1.8))
            knee = (hip + paw) / 2 + 0.25
            block(hip, side * 2, shoulder - 1.6, 2.8, 2, 4, fur)
            block(knee, side * 2, 1 + lift, 2, 1.7, max(1, shoulder - 1.4 - lift), dark)
            block(paw + 0.5, side * 2, lift, 2.6, 1.9, 1.6, pale)

    if tracker:
        # Drop the muzzle to search, then raise it when following a trail.
        alert = following or (charging and not crouching)
        jaw = chest + 2 if alert else max(1.4, chest - 2 + stride * 0.5)
        block(head - 1, 0, min(jaw, chest), 4, 5, 6, fur)
        block(head + 1, 0, jaw, 5, 5, 5, fur)
        for side in (-1, 1):
            block(head, side * 2, jaw + 4, 2, 1.5, 3, dark)
            block(head - 0.5, side * 2, jaw + 7, 1, 1, 1.8, fur)
            block(head + 3.5, side * 1.6, jaw + 3, 1, 1.3, 1, (255, 190, 50))
        muzzle = jaw if alert else max(0.4, jaw - 1)
        block(head + 4.5, 0, muzzle, 4, 3, 2.5, dark)
        block(head + 6.6, 0, muzzle, 2, 3, 2.5, ZOMBIE_NOSE_COLOR)
        block(-6, 0, back + 2, 2.5, 1.6, 2, fur)
        return (jaw + 5) * size

    if nimble:
        # Oversized head and tapered upright ears stay legible at sprite scale.
        block(head, 0, chest + 2, 5.5, 6.6, 5.5, fur)
        for side in (-1, 1):
            block(head - 1, side * 2.5, chest + 7, 2.6, 2.6, 3, fur)
            block(head - 1.4, side * 3, chest + 10, 1.5, 1.4, 2, fur)
            block(head + 0.4, side * 2.5, chest + 7.5, 0.6, 1.5, 2, pale)
            block(head + 2.8, side * 1.9, chest + 5, 1, 1.6, 1.5, (255, 171, 53))
        block(head + 3.5, 0, chest + 2, 3, 3.4, 2.6, pale)
        block(head + 5, 0, chest + 3, 1, 2.5, 1.6, fur)
        block(-6, 0, back + 2, 3, 1.5, 2, fur)
        tail = dog.nimble_tail_side + stride * 0.5
        block(-7, tail, back + 3, 1.6, 1.6, 5, (230, 40, 40))
        return (chest + 5) * size

    # Broad head, hanging ears, short muzzle and a raised tail.
    block(head, 0, chest + 2, 4.8, 5.8, 5, fur)
    for side in (-1, 1):
        block(head - 1, side * 3, chest + 2.5, 2.6, 1.7, 4.6, dark)
        block(head + 2.4, side * 1.7, chest + 5, 1, 1.3, 1.3, (255, 204, 57))
    block(head + 3, 0, chest + 2, 3, 3.5, 2.4, pale)
    block(head + 4.5, 0, chest + 3, 1, 2.8, 1.6, (36, 23, 25))
    block(-6, 0, back + 2, 3, 1.7, 2, fur)
    block(-7.7, stride * 0.7, back + 3, 2, 1.6, 3, dark)
    return chest + 5


ZOMBIE_STRIDE_MS = 125

# Bite on the caught player: throw the arms forward around the player, lunge
# the head forward and down to the neck or shoulder, then gnaw.
ZOMBIE_BITE_LUNGE_MS = 160
_BITE_FORWARD = 3.5
_BITE_DROP = 3.0
# Hug pose of the hands (forward, inward, up) relative to the usual reach: the
# arms pass outside the player's body and the hands reach around its back.
_HUG_REACH = 6.5
_HUG_CLOSE = -0.8
_HUG_LIFT = 2.0
_BITE_GNAW_MS = 70
_BITE_GNAW_DEPTH = 0.6


def zombie_bite_offsets(started_ms: int | None, now_ms: int) -> tuple[float, float, float]:
    """(head forward, head drop, hug 0..1) for a biting zombie; zeros when idle."""
    if started_ms is None:
        return 0.0, 0.0, 0.0
    since = max(0, now_ms - started_ms)
    t = min(1.0, since / ZOMBIE_BITE_LUNGE_MS)
    t = 1 - (1 - t) ** 3  # snap in, then settle
    drop = _BITE_DROP * t
    if since >= ZOMBIE_BITE_LUNGE_MS:
        drop += _BITE_GNAW_DEPTH * abs(math.sin((since - ZOMBIE_BITE_LUNGE_MS) / _BITE_GNAW_MS))
    # The arms lead the head: they are fully around the player a bit sooner.
    return _BITE_FORWARD * t, drop, min(1.0, t * 1.25)

# Wall-bash swing, as (upper arm, forearm) angles in degrees from the gaze:
# 0 = level forward, 90 = straight up. The forearm angle is absolute, so the
# elbow bend is their difference. Cock the elbow with the wrench behind the
# head, swing it over, and stop dead when the jaw meets the wall face (about a
# body radius ahead) with the elbow still bent; then bounce back off it.
_BASH_READY = (-35.0, 72.0)
_BASH_RAISED = (60.0, 170.0)
_BASH_IMPACT = (-25.0, 72.0)
_BASH_RECOIL = (-17.0, 90.0)
_BASH_RECOIL_END = 0.35
_BASH_WINDUP_END = 0.55
_BASH_SLAM_END = 0.68
_BASH_UPPER_ARM = 4.5
_BASH_FOREARM = 3.5
# The swing plane tilts outward from vertical: arms open wide while winding
# up and close in toward the face as the blow lands.
_BASH_SPLAY_RAISED_DEG = 30.0
_BASH_SPLAY_IMPACT_DEG = 10.0
_BASH_TOOL_HANDLE = (168, 172, 180)
_BASH_TOOL_HEAD = (118, 124, 134)

BashPose = tuple[float, float]


def _lerp_pose(a: BashPose, b: BashPose, ta: float, tb: float) -> BashPose:
    return a[0] + (b[0] - a[0]) * ta, a[1] + (b[1] - a[1]) * tb


def wall_bash_pose(counter: int) -> BashPose | None:
    """(upper arm, forearm) swing angles for a humanoid bashing a wall."""
    if counter <= 0:
        return None
    phase = ((counter - 1) % HUMANOID_WALL_BASH_CYCLE_FRAMES) / HUMANOID_WALL_BASH_CYCLE_FRAMES
    if phase < _BASH_WINDUP_END:
        t = phase / _BASH_WINDUP_END
        t = 1 - (1 - t) ** 2  # ease out: decelerate at the top
        return _lerp_pose(_BASH_READY, _BASH_RAISED, t, t)
    if phase < _BASH_SLAM_END:
        # Contact comes before the slam window ends: the wall stops it dead.
        t = min(1.0, (phase - _BASH_WINDUP_END) / (_BASH_SLAM_END - _BASH_WINDUP_END) / 0.8)
        # The upper arm leads; the forearm follows and is fastest at contact.
        upper = 1 - (1 - min(1.0, t * 1.4)) ** 2
        return _lerp_pose(_BASH_RAISED, _BASH_IMPACT, upper, t**2.2)
    t = (phase - _BASH_SLAM_END) / (1 - _BASH_SLAM_END)
    if t < _BASH_RECOIL_END:
        # Knocked back by the wall, then settle against it again.
        k = math.sin(math.pi * t / _BASH_RECOIL_END)
        return _lerp_pose(_BASH_IMPACT, _BASH_RECOIL, k, k)
    t = (t - _BASH_RECOIL_END) / (1 - _BASH_RECOIL_END)
    return _lerp_pose(_BASH_IMPACT, _BASH_READY, t, t)


def wall_bash_arm_poses(counter: int) -> dict[int, BashPose] | None:
    """Per-side (-1 left, 1 right) swing poses: the arms strike alternately.

    The left arm runs half a cycle ahead, so the first blow lands quickly and
    each arm winds up while the other one slams.
    """
    if counter <= 0:
        return None
    half = HUMANOID_WALL_BASH_CYCLE_FRAMES // 2
    poses = {-1: wall_bash_pose(counter + half), 1: wall_bash_pose(counter)}
    return {side: pose for side, pose in poses.items() if pose is not None}


class LineFollower(NamedTuple):
    """Render-only pose for a member represented by a train marker."""

    facing_bin: int


# Hair of the classic zombie look (lineformer trains keep it).
_ZOMBIE_HAIR: Color = (77, 86, 72)


def _zombie_hair(color: Color) -> Color:
    """Slightly dull a living hair color: less saturated, dimmer, faintly green."""
    gray = sum(color) / 3

    def dull(channel: int, tint: int) -> int:
        return round((0.65 * channel + 0.35 * gray) * 0.85 + 0.1 * tint)

    (r, g, b), (tr, tg, tb) = color, _ZOMBIE_HAIR
    return dull(r, tr), dull(g, tg), dull(b, tb)


def draw_figure(
    surface: gfx.Surface,
    actor: Player | Survivor | Zombie | ZombieDog | LineFollower,
    feet: tuple[int, int],
    elapsed_ms: int,
    camera_height: float,
    camera_y: float,
    *,
    outline: Color | None = None,
    outline_opacity: int = 255,
    lod: int = 0,
    arm_reach: float = 1.0,
) -> None:
    """Draw a block figure; ``outline`` rims its silhouette, ``lod`` simplifies far actors.

    ``arm_reach`` (0..1) blends a zombie's arms from hanging at its sides to
    thrust forward at its prey.
    """
    from ..entities.zombie_dog import ZombieDog

    cx, cy = surface.get_rect().center
    angle = actor.facing_bin * ANGLE_STEP
    c, s = math.cos(angle), math.sin(angle)
    jump = 0.0
    wall_side = 0.0
    lineformer = False
    tracker = False
    carbonized = False
    paralyzed = False
    marker = None
    long_hair = False
    bash: dict[int, BashPose] | None = None
    bite_u = bite_drop = hug = 0.0
    skin, hair, shirt = (157, 184, 153), _ZOMBIE_HAIR, (167, 50, 42)
    if isinstance(actor, (Player, Survivor)) and actor.is_jumping:
        jump = max(
            0,
            actor.rect.height - actor.base_size[1],
        )
    if isinstance(actor, Player):
        infected = actor.is_zombified_visual
        moving = actor.input_active
        if not infected:
            skin = _SKIN_COLORS[actor.character[2]]
            hair = _HAIR_COLORS[actor.character[1]]
            shirt = (210, 225, 226)
        else:
            hair = _zombie_hair(_HAIR_COLORS[actor.character[1]])
        long_hair = actor.character[0] == "f"
        if not infected and actor.mounted_vehicle is None:
            bash = wall_bash_arm_poses(actor.wall_bump_counter)
    elif isinstance(actor, LineFollower):
        infected = moving = lineformer = True
    elif isinstance(actor, Survivor):
        infected = False
        moving = actor.following
        skin = _SKIN_COLORS[actor.character[2]]
        hair = _HAIR_COLORS[actor.character[1]]
        long_hair = actor.character[0] == "f"
        shirt = BUDDY_COLOR if actor.is_buddy else SURVIVOR_COLOR
        if actor.is_buddy:
            bash = wall_bash_arm_poses(actor.wall_bump_counter)
    else:
        infected = True
        carbonized = actor.carbonized
        paralyzed = elapsed_ms < actor.patrol_paralyze_until_ms
        moving = not (carbonized or paralyzed) and bool(
            actor.last_move_dx or actor.last_move_dy
        )
        bite_started_ms = getattr(actor, "bite_started_ms", None)
        if not isinstance(actor, ZombieDog) and bite_started_ms is not None:
            bite_u, bite_drop, hug = zombie_bite_offsets(bite_started_ms, elapsed_ms)
            moving = False
            arm_reach = 1.0
        tracker = actor.kind == ZombieKind.TRACKER
        if (
            not isinstance(actor, ZombieDog)
            and actor.kind == ZombieKind.WALL_HUGGER
            and actor.wall_hug_last_side_has_wall
        ):
            wall_side = actor.wall_hug_side
        lineformer = actor.kind == ZombieKind.LINEFORMER
        if not isinstance(actor, ZombieDog) and actor.character:
            hair = _zombie_hair(_HAIR_COLORS[actor.character[1]])
            long_hair = actor.character[0] == "f"
        if actor.kind == ZombieKind.SOLITARY:
            marker = apply_zombie_kind_overlay(
                base_surface=gfx.Surface((32, 32), gfx.SRCALPHA),
                kind=actor.kind,
                facing_bin=actor.facing_bin,
                collision_radius=round(actor.collision_radius * 1.6),
                wall_hug_side=0,
                wall_hug_last_side_has_wall=False,
                lineformer_target_pos=None,
                zombie_pos=(actor.x, actor.y),
            )
    stride = (
        math.sin(elapsed_ms / (ZOMBIE_STRIDE_MS if infected else 86))
        if moving and bash is None
        else 0.0
    )
    bob = abs(stride) * 0.8
    # Per side: elbow and fist positions (forward, height above the shoulder),
    # forearm direction, and how far the blow has come down (0..1).
    swing: dict[int, tuple[float, float, float, float, float, float, float, float]] = {}
    if bash is not None:
        for side, (upper_deg, fore_deg) in bash.items():
            uc, us = math.cos(math.radians(upper_deg)), math.sin(math.radians(upper_deg))
            fc, fs = math.cos(math.radians(fore_deg)), math.sin(math.radians(fore_deg))
            elbow_u, elbow_z = _BASH_UPPER_ARM * uc, _BASH_UPPER_ARM * us
            drive = (_BASH_RAISED[1] - fore_deg) / (_BASH_RAISED[1] - _BASH_IMPACT[1])
            drive = max(0.0, min(1.0, drive))
            splay = _BASH_SPLAY_RAISED_DEG + (
                _BASH_SPLAY_IMPACT_DEG - _BASH_SPLAY_RAISED_DEG
            ) * drive
            swing[side] = (
                elbow_u,
                elbow_z,
                elbow_u + _BASH_FOREARM * fc,
                elbow_z + _BASH_FOREARM * fs,
                fc,
                fs,
                drive,
                math.tan(math.radians(splay)),
            )
        # Brace slightly as a blow lands.
        bob = -0.6 * max(v[6] for v in swing.values()) ** 3
    faces: list[tuple[float, Color, list[tuple[int, int]]]] = []

    feet_dx = feet[0] - cx
    feet_dy = feet[1] - cy
    horizon_y = cy + camera_y

    def block(
        forward: float,
        lateral: float,
        z: float,
        length: float,
        width: float,
        height: float,
        color: Color,
    ) -> None:
        # Clockwise footprint, with local X pointing along the actor's gaze.
        # The arithmetic keeps the original operation order: rounding of
        # projected points must not change.
        back_u, front_u = forward + -1 * length / 2, forward + 1 * length / 2
        left_v, right_v = lateral + -1 * width / 2, lateral + 1 * width / 2
        corners = [
            (feet_dx + u * c - v * s, feet_dy + u * s + v * c)
            for u, v in (
                (back_u, left_v),
                (front_u, left_v),
                (front_u, right_v),
                (back_u, right_v),
            )
        ]
        low = z + jump
        bottom_scale = camera_height / (camera_height - low)
        top_scale = camera_height / (camera_height - (low + height))
        bottom = [
            (round(cx + x * bottom_scale), round(horizon_y + (y - camera_y) * bottom_scale))
            for x, y in corners
        ]
        top = [
            (round(cx + x * top_scale), round(horizon_y + (y - camera_y) * top_scale))
            for x, y in corners
        ]
        depth = (
            (corners[0][1] + corners[1][1] + corners[2][1] + corners[3][1]) / 4
            + (z + height / 2) * camera_height / camera_y
        )
        x, y = corners[3]
        for k in range(4):
            next_x, next_y = corners[k]
            dx, dy = next_x - x, next_y - y
            if -x * dy - (camera_y - y) * dx > 0:
                light = 0.74 + (-dy - dx) * 0.19 / math.hypot(dx, dy)
                faces.append(
                    (
                        depth,
                        _shade(color, light),
                        [bottom[k - 1], bottom[k], top[k], top[k - 1]],
                    )
                )
            x, y = next_x, next_y
        faces.append((depth + 0.1, _shade(color, 1.13), top))

    if isinstance(actor, ZombieDog):
        marker_height = _dog_pose(block, actor, elapsed_ms, moving, lod=lod)
    else:
        marker_height = 12 + bob
        boots = (42, 39, 39)
        pants = (59, 79, 100)
        lean = (2 if infected else 0) + bite_u
        # Head parts sink with the bite; the body only leans.
        head_bob = bob - bite_drop
        if swing:
            # Lean into whichever arm is striking.
            lean = 1.8 * max(v[6] for v in swing.values()) - 0.6
        if lod >= 2:
            # Far LOD (4-5 blocks): merged legs, torso, head, hair + variant cues.
            block(0, 0, 0, 4.8, 7.6, 9.5 + bob, pants)
            block(lean / 2, 0, 9 + bob, 5.8, 9.2, 9, shirt)
            if lineformer:
                block(6, 5, 14 + bob, 13, 3, 3.2, ZOMBIE_NOSE_COLOR)
            elif wall_side:
                block(0, wall_side * 8.2, 13 + bob, 3, 7.5, 3, ZOMBIE_NOSE_COLOR)
            block(lean, 0, 18 + head_bob, 6.8, 7, 6, skin)
            block(lean - 0.8, 0, 22.3 + head_bob, 7.8, 7.6, 3.2, hair)
            if tracker:
                block(lean + 5, 0, 19.3 + head_bob, 4, 3, 2.5, ZOMBIE_NOSE_COLOR)
        elif lod == 1:
            # Medium LOD (7-9 blocks): merge boots/hands, omit tiny face/belt accents.
            for side in (-1, 1):
                step = stride * side
                lift = max(0, step) * 2
                block(1.8 * step, side * 2.1, lift, 4.2, 3.4, 10 - lift + bob, pants)
                if lineformer and side == 1:
                    block(6, side * 5, 14 + bob, 13, 3, 3.2, ZOMBIE_NOSE_COLOR)
                    continue
                if side == wall_side:
                    block(0, side * 6.5, 12.5 + bob, 3, 6, 3.5, shirt)
                    block(0, side * 11, 13 + bob, 3, 3, 3, ZOMBIE_NOSE_COLOR)
                    continue
                if side in swing:
                    eu, ez, hu, hz, fc, fs, drive, splay = swing[side]
                    # The striking shoulder rolls forward with the blow.
                    su, sz = 0.2 + 0.5 * drive, 15.5 + bob
                    for u, z, size, color in (
                        (su + eu * 0.6, sz + ez * 0.6, 3.2, shirt),
                        (su + hu, sz + hz, 2.8, skin),
                        (su + hu + 3 * fc, sz + hz + 3 * fs, 2.4, _BASH_TOOL_HANDLE),
                        (su + hu + 6.2 * fc, sz + hz + 6.2 * fs, 3.2, _BASH_TOOL_HEAD),
                    ):
                        lat = side * (4.6 + splay * max(0.0, z - sz))
                        block(u, lat, z - size / 2, size, size, size, color)
                    continue
                if infected:
                    hang = -step * 1.5
                    reach = hang + (5 - hang) * arm_reach + _HUG_REACH * hug
                    length = 3.2 + 5.3 * arm_reach + _HUG_REACH * hug
                else:
                    reach, length = -step * 2.5, 3.2
                block(
                    reach * 0.6,
                    side * (5 - _HUG_CLOSE * hug),
                    11.5 + bob + _HUG_LIFT * hug,
                    length,
                    2.6,
                    5.5,
                    shirt,
                )
            block(lean / 2, 0, 9 + bob, 5.5, 8, 9, shirt)
            block(lean, 0, 18 + head_bob, 6.8, 7, 6, skin)
            block(lean - 0.8, 0, 22.3 + head_bob, 7.8, 7.6, 3.2, hair)
            if long_hair:
                block(-4 + bite_u, 0, 17 + head_bob, 3, 4, 6, hair)
            if tracker:
                block(lean + 5, 0, 19.3 + head_bob, 4, 3, 2.5, ZOMBIE_NOSE_COLOR)
        else:
            for side in (-1, 1):
                step = stride * side
                lift = max(0, step) * 2
                block(3 * step + 0.7, side * 2.1, lift, 5, 3.4, 2.6, boots)
                block(
                    1.6 * step,
                    side * 2.1,
                    2 + lift,
                    3.6,
                    3.4,
                    8 - lift + bob,
                    pants,
                )
                if lineformer and side == 1:
                    block(5, side * 5, 14 + bob, 12, 3, 3, ZOMBIE_NOSE_COLOR)
                    block(11, side * 5, 13.5 + bob, 3, 3, 3.5, ZOMBIE_NOSE_COLOR)
                    continue
                if side == wall_side:
                    block(0, side * 5, 12 + bob, 3, 3, 4, shirt)
                    block(0, side * 8, 13 + bob, 3, 3, 3, skin)
                    block(0, side * 11, 13 + bob, 3, 3, 3, ZOMBIE_NOSE_COLOR)
                    continue
                if side in swing:
                    eu, ez, hu, hz, fc, fs, drive, splay = swing[side]
                    su, sz = 0.2 + 0.5 * drive, 15.5 + bob
                    # Sleeve to the elbow, bare forearm to the fist, then a
                    # wrench along the forearm with its open jaw at the end.
                    for u, z, length, width, height, color in (
                        (su + eu * 0.45, sz + ez * 0.45, 3, 2.6, 3, shirt),
                        (su + eu, sz + ez, 2.6, 2.4, 2.6, shirt),
                        (su + eu + (hu - eu) * 0.5, sz + ez + (hz - ez) * 0.5, 2.2, 2.2, 2.2, skin),
                        (su + hu, sz + hz, 2.6, 2.6, 2.6, skin),
                        (su + hu + 2.2 * fc, sz + hz + 2.2 * fs, 2, 1.6, 2, _BASH_TOOL_HANDLE),
                        (su + hu + 4.2 * fc, sz + hz + 4.2 * fs, 2, 1.6, 2, _BASH_TOOL_HANDLE),
                        (su + hu + 6.6 * fc, sz + hz + 6.6 * fs, 3, 3.2, 3, _BASH_TOOL_HEAD),
                    ):
                        # Parts above the shoulder lean out with the swing plane.
                        lat = side * (4.6 + splay * max(0.0, z - sz))
                        block(u, lat, z - height / 2, length, width, height, color)
                    continue
                if infected and hug:
                    # Arms thrown forward to wrap the player: the sleeve runs
                    # from the shoulder to a hand closing in at chest height.
                    hand_u = 5 + _HUG_REACH * hug
                    hand_v = side * (5 - _HUG_CLOSE * hug)
                    hand_z = 13 + bob + _HUG_LIFT * hug
                    for k in (0.25, 0.6):
                        block(
                            0.5 + (hand_u - 0.5) * k,
                            side * 5 + (hand_v - side * 5) * k,
                            12 + bob + (hand_z - 13 - bob) * k,
                            3.8,
                            2.6,
                            4.5,
                            shirt,
                        )
                    block(hand_u, hand_v, hand_z, 3, 2.5, 3, skin)
                    continue
                if infected:
                    # Hanging arms swing a little; near prey they thrust forward.
                    hang = -step * 1.5
                    reach = hang + (5 - hang) * arm_reach
                    sleeve = 3 + 4 * arm_reach
                    hand_z = 10 + 3 * arm_reach
                else:
                    reach, sleeve, hand_z = -step * 2.5, 3, 10
                block(reach / 2, side * 5, 12 + bob, sleeve, 2.6, 5, shirt)
                block(reach, side * 5, hand_z + bob, 3, 2.5, 3, skin)
            block(lean / 2, 0, 9 + bob, 5.5, 8, 9, shirt)
            block(0, 0, 9 + bob, 6, 8.4, 1.6, boots)
            if not infected:
                block(-3.3, 0, 11 + bob, 2.8, 6, 6, (37, 105, 110))
            block(lean, 0, 18 + head_bob, 6.8, 7, 6, skin)
            block(lean - 0.6, 0, 22.5 + head_bob, 7.5, 7.6, 2.8, hair)
            if long_hair:
                block(-4 + bite_u, 0, 17 + head_bob, 3, 4, 6, hair)
            if tracker:
                block(lean + 5, 0, 19.3 + head_bob, 4, 3, 2.5, ZOMBIE_NOSE_COLOR)
            else:
                block(lean + 3.6, 0, 19.3 + head_bob, 1.8, 2, 1.5, skin)
            block(lean - 3, 0, 20 + head_bob, 2.2, 7.5, 3, hair)
            for side in (-1, 1):
                block(
                    lean + 3.5,
                    side * 1.9,
                    20.5 + head_bob,
                    0.6,
                    1.3,
                    1.1,
                    (255, 65, 28) if infected else boots,
                )
    faces.sort(key=lambda face: face[0])
    if outline is not None and faces:
        draw_silhouette_rim(
            surface, [points for _, _, points in faces], outline, outline_opacity
        )
    if carbonized:
        gfx.draw.filled_polygons(
            surface,
            ((((gray := sum(shade) // 3), gray, gray), points) for _, shade, points in faces),
        )
    else:
        gfx.draw.filled_polygons(surface, ((shade, points) for _, shade, points in faces))
    if marker is not None or paralyzed:
        if marker is None:
            marker = gfx.Surface((32, 32), gfx.SRCALPHA)
        if paralyzed:
            draw_paralyze_marker_overlay(
                surface_out=marker,
                now_ms=elapsed_ms,
                blink_ms=PATROL_BOT_PARALYZE_BLINK_MS,
                center=marker.get_rect().center,
                size=6,
                color=PATROL_BOT_PARALYZE_MARKER_COLOR,
                offset=2,
                width=2,
            )
        if carbonized:
            marker = gfx.transform.grayscale(marker)
        scale = camera_height / (camera_height - marker_height)
        anchor = (
            round(cx + (feet[0] - cx) * scale),
            round(cy + camera_y + (feet[1] - cy - camera_y) * scale),
        )
        surface.blit(marker, marker.get_rect(center=anchor))


# Rim growth in floor pixels. The floor is squashed vertically on its way to
# the screen (about 1.5 floor rows per screen row), so the rim reaches one
# pixel sideways but two up and down to stay visible all around.
_RIM_X, _RIM_Y = 1, 2


def draw_silhouette_rim(
    surface: gfx.Surface,
    polygons: list[list[tuple[int, int]]],
    color: Color,
    opacity: int = 255,
) -> None:
    """Blend ``color`` around the union of ``polygons``, under the figure."""
    xs = [x for points in polygons for x, _ in points]
    ys = [y for points in polygons for _, y in points]
    left, top = min(xs) - _RIM_X, min(ys) - _RIM_Y
    width = max(xs) - left + _RIM_X + 1
    height = max(ys) - top + _RIM_Y + 1
    mask = Image.new("1", (width, height))
    pen = ImageDraw.Draw(mask)
    for points in polygons:
        pen.polygon([(x - left, y - top) for x, y in points], fill=1)
    body = np.asarray(mask)
    rim = body.copy()
    for dy in range(-_RIM_Y, _RIM_Y + 1):
        for dx in range(-_RIM_X, _RIM_X + 1):
            if dx or dy:
                rim |= np.roll(body, (dy, dx), axis=(0, 1))
    coverage = Image.fromarray(rim.astype(np.uint8) * opacity, "L")
    surface.image.paste(surface.map_color(color), (left, top), coverage)
    surface._touch()
