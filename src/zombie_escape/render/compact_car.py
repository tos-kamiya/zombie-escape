"""Compact hatchback projected onto the perspective floor."""

import math
from collections.abc import Callable

from ..engine import gfx
from ..entities.car import Car
from ..entities_constants import CAR_HEIGHT, CAR_WIDTH
from ..render_assets import resolve_car_color
from ..render_assets.common import ANGLE_STEP, scale_color
from .figure import draw_silhouette_rim


def draw_compact_car(
    surface: gfx.Surface,
    car: Car,
    center: tuple[int, int],
    camera_height: float,
    camera_y: float,
    *,
    outline: tuple[int, int, int] | None = None,
    outline_opacity: int = 255,
) -> None:
    """Draw the car; ``outline`` adds a rim to its silhouette (the focus)."""
    cx, cy = surface.get_rect().center
    dx, dy = center[0] - cx, center[1] - cy
    angle = car.facing_bin * ANGLE_STEP
    c, s = math.cos(angle), math.sin(angle)
    length, width = CAR_HEIGHT / 2, CAR_WIDTH / 2
    paint = resolve_car_color(
        health_ratio=car.health / car.max_health, appearance=car.appearance
    )
    trim = (36, 40, 49)

    def point(x: float, y: float, z: float) -> tuple[int, int]:
        scale = camera_height / (camera_height - z)
        return (
            round(cx + (dx + x * c - y * s) * scale),
            round(cy + camera_y + (dy + x * s + y * c - camera_y) * scale),
        )

    # Camera in car coordinates. Only the near side and end expose details.
    eye_x = -dx * c + (camera_y - dy) * s
    eye_y = dx * s + (camera_y - dy) * c
    end = math.copysign(length, eye_x)
    side = math.copysign(width, eye_y)
    polygon = gfx.draw.polygon
    tire = (19, 21, 29)
    tire_polys: list[list[tuple[int, int]]] = []
    for axle in (-7, 7):
        for sign in (-1, 1):
            outer, inner = sign * width, sign * (width - 3)
            edge = axle + math.copysign(2, eye_x - axle)
            tire_polys.append(
                [
                    point(axle, outer, 0),
                    point(axle, inner, 0),
                    point(edge, inner, 2),
                    point(edge, outer, 2),
                ]
            )
    side_wheel_polys: list[list[tuple[int, int]]] = []
    if abs(eye_y) > width:
        for axle in (-7, 7):
            side_wheel_polys.append(
                [
                    point(
                        axle + 3 * math.cos(a * math.pi / 4),
                        side,
                        3 + 3 * math.sin(a * math.pi / 4),
                    )
                    for a in range(8)
                ]
            )
    if outline is not None:
        # Match the drawn body (z=2..8), cabin (z=8..13), and wheels so no
        # false plate fills the ground clearance under the chassis.
        draw_silhouette_rim(
            surface,
            _box_faces(point, (-length, length, width, 2), (-length, length, width, 8))
            + _box_faces(point, (-10, 7, 7, 8), (-8, 3, 6, 13))
            + tire_polys
            + side_wheel_polys,
            outline,
            outline_opacity,
        )
    for poly in tire_polys:
        polygon(surface, tire, poly)

    if abs(eye_x) > length:

        def panel(
            y1: float, y2: float, low: float, high: float, color: tuple[int, int, int]
        ) -> None:
            polygon(
                surface,
                color,
                [
                    point(end, y1, low),
                    point(end, y2, low),
                    point(end, y2, high),
                    point(end, y1, high),
                ],
            )

        panel(-width, width, 2, 8, scale_color(paint, ratio=0.78))
        panel(-width, width, 2, 4, trim)
        lamp = (255, 252, 214) if end > 0 else (255, 49, 39)
        for sign in (-1, 1):
            panel(sign * 4, sign * 7, 5, 7, lamp)
        panel(-3, 3, 4, 6, trim)

    if abs(eye_y) > width:
        polygon(
            surface,
            scale_color(paint, ratio=0.64),
            [
                point(x, side, z)
                for x, z in ((-length, 2), (length, 2), (length, 8), (-length, 8))
            ],
        )
        for axle, wheel_poly in zip((-7, 7), side_wheel_polys, strict=True):
            polygon(surface, tire, wheel_poly)
            polygon(
                surface,
                (165, 177, 188),
                [
                    point(
                        axle + 1.4 * math.cos(a * math.pi / 4),
                        side,
                        3 + 1.4 * math.sin(a * math.pi / 4),
                    )
                    for a in range(8)
                ],
            )

    def ring(
        rear: float, front: float, half_width: float, z: float
    ) -> list[tuple[int, int]]:
        return [
            point(x, y, z)
            for x, y in (
                (rear, -half_width),
                (front, -half_width),
                (front, half_width),
                (rear, half_width),
            )
        ]

    polygon(surface, paint, ring(-length, length, width, 8))
    sill = ring(-10, 7, 7, 8)
    roof = ring(-8, 3, 6, 13)
    # Sloped glass can be visible on both sides from above.
    for i, glass in enumerate(
        ((39, 65, 83), (87, 134, 160), (39, 65, 83), (46, 78, 99))
    ):
        j = (i + 1) % 4
        a, b, d = sill[i], sill[j], roof[i]
        if (b[0] - a[0]) * (d[1] - a[1]) <= (b[1] - a[1]) * (d[0] - a[0]):
            continue
        polygon(surface, glass, [a, b, roof[j], d])
        gfx.draw.line(surface, paint, a, d)
        gfx.draw.line(surface, paint, b, roof[j])
        if i in (0, 2):
            sign = -1 if i == 0 else 1
            gfx.draw.line(
                surface, trim, point(-3, 7 * sign, 8), point(-3, 6 * sign, 13)
            )
    polygon(surface, paint, roof)


def _box_faces(
    point: Callable[[float, float, float], tuple[int, int]],
    bottom: tuple[float, float, float, float],
    top: tuple[float, float, float, float],
) -> list[list[tuple[int, int]]]:
    """Projected faces of a box (or frustum) between two horizontal rings.

    Each ring is ``(rear, front, half_width, z)`` in car coordinates.
    """

    def ring(rear: float, front: float, half: float, z: float) -> list[tuple[int, int]]:
        return [
            point(x, y, z)
            for x, y in ((rear, -half), (front, -half), (front, half), (rear, half))
        ]

    low, high = ring(*bottom), ring(*top)
    sides = [[low[i], low[i - 1], high[i - 1], high[i]] for i in range(4)]
    return [low, high, *sides]
