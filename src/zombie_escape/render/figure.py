"""Articulated low-poly figures in world units."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from ..entities.player import Player
from ..entities.survivor import Survivor
from ..render_assets.characters import _HAIR_COLORS, _SKIN_COLORS
from ..render_assets.common import ANGLE_STEP, scale_color
from ..render_constants import BUDDY_COLOR, SURVIVOR_COLOR

if TYPE_CHECKING:
    from ..entities.zombie import Zombie

Color = tuple[int, int, int]


def draw_figure(
    surface: pygame.Surface,
    actor: Player | Survivor | Zombie,
    feet: tuple[int, int],
    elapsed_ms: int,
    camera_height: float,
    camera_y: float,
) -> None:
    cx, cy = surface.get_rect().center
    angle = actor.facing_bin * ANGLE_STEP
    c, s = math.cos(angle), math.sin(angle)
    jump = 0.0
    skin, hair, shirt = (157, 184, 153), (77, 86, 72), (167, 50, 42)
    if isinstance(actor, (Player, Survivor)) and actor.is_jumping:
        jump = max(
            0,
            actor.rect.height - actor.directional_images[actor.facing_bin].get_height(),
        )
    if isinstance(actor, Player):
        infected = actor.is_zombified_visual
        moving = actor.input_active
        if not infected:
            skin = _SKIN_COLORS[actor.character[2]]
            hair = _HAIR_COLORS[actor.character[1]]
            shirt = (210, 225, 226)
    elif isinstance(actor, Survivor):
        infected = False
        moving = actor.following
        skin, hair = (195, 142, 106), (48, 41, 38)
        shirt = BUDDY_COLOR if actor.is_buddy else SURVIVOR_COLOR
    else:
        infected = True
        moving = bool(actor.last_move_dx or actor.last_move_dy)
    stride = math.sin(elapsed_ms / (125 if infected else 86)) if moving else 0.0
    bob = abs(stride) * 0.8
    faces: list[tuple[float, Color, list[tuple[int, int]]]] = []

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
        corners = []
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            u, v = forward + i * length / 2, lateral + j * width / 2
            corners.append((feet[0] - cx + u * c - v * s, feet[1] - cy + u * s + v * c))
        rings = []
        for level in (z + jump, z + jump + height):
            scale = camera_height / (camera_height - level)
            rings.append(
                [
                    (
                        round(cx + x * scale),
                        round(cy + camera_y + (y - camera_y) * scale),
                    )
                    for x, y in corners
                ]
            )
        bottom, top = rings
        depth = (
            sum(y for _, y in corners) / 4 + (z + height / 2) * camera_height / camera_y
        )
        for k in range(4):
            x, y = corners[k - 1]
            dx, dy = corners[k][0] - x, corners[k][1] - y
            if -x * dy - (camera_y - y) * dx <= 0:
                continue
            light = 0.74 + (-dy - dx) * 0.19 / math.hypot(dx, dy)
            faces.append(
                (
                    depth,
                    scale_color(color, ratio=light),
                    [bottom[k - 1], bottom[k], top[k], top[k - 1]],
                )
            )
        faces.append((depth + 0.1, scale_color(color, ratio=1.13), top))

    boots = (42, 39, 39)
    for side in (-1, 1):
        step = stride * side
        lift = max(0, step) * 2
        block(3 * step + 0.7, side * 2.1, lift, 5, 3.4, 2.6, boots)
        block(1.6 * step, side * 2.1, 2 + lift, 3.6, 3.4, 8 - lift + bob, (59, 79, 100))
        reach = 5 if infected else -step * 2.5
        block(reach / 2, side * 5, 12 + bob, 7 if infected else 3, 2.6, 5, shirt)
        block(reach, side * 5, 13 + bob if infected else 10 + bob, 3, 2.5, 3, skin)
    lean = 2 if infected else 0
    block(lean / 2, 0, 9 + bob, 5.5, 8, 9, shirt)
    block(0, 0, 9 + bob, 6, 8.4, 1.6, boots)
    if not infected:
        block(-3.3, 0, 11 + bob, 2.8, 6, 6, (37, 105, 110))
    block(lean, 0, 18 + bob, 6.8, 7, 6, skin)
    block(lean - 0.6, 0, 22.5 + bob, 7.5, 7.6, 2.8, hair)
    if isinstance(actor, Player) and actor.character[0] == "f":
        block(-4, 0, 17 + bob, 3, 4, 6, hair)
    block(lean + 3.6, 0, 19.3 + bob, 1.8, 2, 1.5, skin)
    block(lean - 3, 0, 20 + bob, 2.2, 7.5, 3, hair)
    for side in (-1, 1):
        block(
            lean + 3.5,
            side * 1.9,
            20.5 + bob,
            0.6,
            1.3,
            1.1,
            (255, 65, 28) if infected else boots,
        )
    for _, shade, points in sorted(faces, key=lambda face: face[0]):
        pygame.draw.polygon(surface, shade, points)
