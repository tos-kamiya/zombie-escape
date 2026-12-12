"""Static low-poly models baked onto the floor at the fixed camera pitch."""

from __future__ import annotations

import math
from functools import lru_cache

import pygame

from ..render_assets.common import ANGLE_STEP, scale_color
from ..render_constants import (
    ANGLE_BINS,
    SPIKY_PLANT_BODY_COLOR,
    SPIKY_PLANT_SPIKE_COLOR,
    TRAPPED_OUTLINE_COLOR,
)

_ANCHOR = (15, 33)
_SIZE = (30, 46)


def blit_model(
    surface: pygame.Surface, model: pygame.Surface, center: tuple[int, int]
) -> None:
    surface.blit(model, (center[0] - _ANCHOR[0], center[1] - _ANCHOR[1]))


@lru_cache(maxsize=1)
def plant_model(slope: float) -> pygame.Surface:
    image = pygame.Surface(_SIZE, pygame.SRCALPHA)

    def point(x: float, y: float, z: float) -> tuple[int, int]:
        return round(_ANCHOR[0] + x), round(_ANCHOR[1] + y - z * slope)

    angles = [i * math.tau / 10 for i in range(10)]

    def ring(radius: float, z: float) -> list[tuple[int, int]]:
        return [point(radius * math.cos(a), radius * math.sin(a), z) for a in angles]

    bottom = ring(5, 0)
    for radius, z, color in (
        (6.5, 6, (161, 73, 41)),
        (7.5, 6, (103, 48, 32)),
        (7.5, 8, (205, 103, 56)),
    ):
        top = ring(radius, z)
        for i in range(1, 6):
            shade = scale_color(color, ratio=0.88 - 0.26 * math.cos(angles[i] - 0.3))
            pygame.draw.polygon(
                image, shade, [bottom[i - 1], bottom[i], top[i], top[i - 1]]
            )
        bottom = top
    pygame.draw.polygon(image, (70, 43, 31), bottom)
    pygame.draw.lines(image, (226, 135, 78), True, bottom)

    # Two tiers of folded, lance-shaped leaves. Paint the nearest blades last.
    leaves = [(a, 10, 13 + i % 3) for i, a in enumerate(angles)]
    leaves += [(a + 0.3, 5, 19 + i % 2) for i, a in enumerate(angles[::2])]
    for angle, radius, height in sorted(
        leaves, key=lambda leaf: math.sin(leaf[0]) * leaf[1]
    ):
        c, s = math.cos(angle), math.sin(angle)

        def blade(
            r: float, w: float, z: float, c: float = c, s: float = s
        ) -> tuple[int, int]:
            return point(c * r - s * w, s * r + c * w, z)

        root = blade(0, 0, 8)
        tip = blade(radius, 0, height)
        ridge = blade(radius * 0.45, 0, height * 0.8 + 3)
        for side, color in ((-1, SPIKY_PLANT_BODY_COLOR), (1, (46, 162, 76))):
            edge = blade(radius * 0.43, side * 2.5, height * 0.8 + 1)
            pygame.draw.polygon(image, color, [root, edge, tip, ridge])
        pygame.draw.line(image, SPIKY_PLANT_SPIKE_COLOR, ridge, tip)
        pygame.draw.line(image, (194, 228, 123), tip, blade(radius + 1, 0, height + 1))
    return image


@lru_cache(maxsize=4 * ANGLE_BINS)
def trapped_model(
    slope: float, facing: int, dog: bool, carbonized: bool
) -> pygame.Surface:
    """Three solids, at most nine visible faces. No per-frame geometry."""
    image = pygame.Surface(_SIZE, pygame.SRCALPHA)
    angle = facing * ANGLE_STEP
    c, s = math.cos(angle), math.sin(angle)

    def block(
        x: float,
        z: float,
        length: float,
        width: float,
        height: float,
        color: tuple[int, int, int],
    ) -> None:
        def ring(level: float) -> list[tuple[int, int]]:
            return [
                (
                    round(_ANCHOR[0] + u * c - v * s),
                    round(_ANCHOR[1] + u * s + v * c - level * slope),
                )
                for u in (x - length / 2, x + length / 2)
                for v in (-width / 2, width / 2)
            ]

        low, high = ring(z), ring(z + height)
        for i, j in ((0, 2), (2, 3), (3, 1), (1, 0)):
            if low[i][0] > low[j][0]:
                shade = scale_color(color, ratio=0.65 if i in (0, 3) else 0.83)
                pygame.draw.polygon(image, shade, [low[i], low[j], high[j], high[i]])
        pygame.draw.polygon(image, color, [high[i] for i in (0, 2, 3, 1)])

    def detail(x: float, y: float, z: float) -> tuple[int, int]:
        return round(_ANCHOR[0] + x * c - y * s), round(
            _ANCHOR[1] + x * s + y * c - z * slope
        )

    if dog:
        block(-1, 0, 11, 6, 5, (160, 43, 39))
        block(5, 2, 5, 6, 5, (193, 61, 47))
        block(8, 2, 3, 3, 2, (53, 34, 35))
        for side in (-1, 1):
            pygame.draw.line(
                image, (88, 28, 31), detail(4, side * 2, 6), detail(3, side * 2, 8), 2
            )
            pygame.draw.line(
                image, (65, 32, 29), detail(-5, side * 2, 1), detail(-7, side * 3, 0), 2
            )
    else:
        block(-2, 0, 7, 7, 5, (60, 73, 88))
        block(0, 4, 7, 11, 7, (161, 50, 45))
        for side in (-1, 1):
            pygame.draw.line(
                image,
                (146, 172, 139),
                detail(2, side * 4, 9),
                detail(7, side * 4, 7),
                3,
            )
        block(3, 10, 7, 7, 6, (146, 172, 139))
        pygame.draw.line(image, (68, 81, 62), detail(2, -2, 16), detail(2, 2, 16), 4)
        if s > 0:
            for side in (-1, 1):
                image.set_at(detail(6, side * 2, 13), (255, 65, 28))
    pygame.draw.lines(
        image, TRAPPED_OUTLINE_COLOR, True, pygame.mask.from_surface(image).outline()
    )
    return pygame.transform.grayscale(image) if carbonized else image
