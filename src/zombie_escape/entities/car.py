"""Car entity logic."""

from __future__ import annotations

import math
import sys
from typing import Collection, Iterable

from ..engine import gfx

if sys.version_info >= (3, 11):
    from typing import Self
else:  # pragma: no cover - Python 3.10 fallback
    from typing_extensions import Self

from ..directions import angle_bin_from_vector
from ..entities_constants import (
    CAR_HEALTH,
    CAR_HEIGHT,
    CAR_PITFALL_FALL_CENTER_RATIO,
    CAR_SPEED,
    CAR_WALL_DAMAGE,
    CAR_WIDTH,
)
from ..render_constants import ANGLE_BINS
from ..world_rect import WorldRect
from .base import RectSprite
from .movement import _circle_wall_collision, separate_circle_from_walls
from .walls import SteelBeam, Wall


class Car(RectSprite):
    def __init__(self: Self, x: int, y: int, *, appearance: str = "default") -> None:
        super().__init__()
        self.facing_bin = ANGLE_BINS * 3 // 4
        self.input_facing_bin = self.facing_bin
        self.appearance = appearance
        self.rect = WorldRect(0, 0, CAR_WIDTH, CAR_HEIGHT)
        self.rect.center = x, y
        self.speed: float = CAR_SPEED
        self.x = float(self.rect.centerx)
        self.y = float(self.rect.centery)
        self.health: float = CAR_HEALTH
        self.max_health = CAR_HEALTH
        self.collision_radius = float(CAR_WIDTH) / 2.0
        self.shadow_radius = max(1, int(self.collision_radius * 1.2))
        self.shadow_offset_scale = 1.0
        self.last_move_dx = 0.0
        self.last_move_dy = 0.0
        self.last_safe_pos: tuple[float, float] = (self.x, self.y)
        self.pending_pitfall_fall = False
        self.pitfall_eject_pos: tuple[int, int] | None = None

    def _take_damage(self: Self, amount: float) -> None:
        if self.health > 0:
            self.health -= amount

    @property
    def image(self: Self) -> gfx.Surface:
        from ..render.actor_visuals import car_image

        return car_image(
            self.appearance, max(0, self.health / self.max_health), self.facing_bin
        )

    def update_facing_from_input(self: Self, dx: float, dy: float) -> None:
        new_bin = angle_bin_from_vector(dx, dy)
        if new_bin is None:
            return
        self.input_facing_bin = new_bin
        self._set_facing_bin(self.input_facing_bin)

    def _set_facing_bin(self: Self, new_bin: int) -> None:
        if new_bin == self.facing_bin:
            return
        center = self.rect.center
        self.facing_bin = new_bin
        angle = new_bin * math.tau / ANGLE_BINS
        c, s = abs(math.cos(angle)), abs(math.sin(angle))
        self.rect = WorldRect(
            0,
            0,
            int(CAR_HEIGHT * c + CAR_WIDTH * s),
            int(CAR_HEIGHT * s + CAR_WIDTH * c),
        )
        self.rect.center = center

    def _collision_center(self: Self, x: float, y: float) -> tuple[float, float]:
        angle = (self.facing_bin % ANGLE_BINS) * (math.tau / ANGLE_BINS)
        offset = (CAR_HEIGHT / 2.0) - self.collision_radius
        return (
            x + math.cos(angle) * offset,
            y + math.sin(angle) * offset,
        )

    def get_collision_circle(self: Self) -> tuple[tuple[int, int], float]:
        cx, cy = self._collision_center(self.x, self.y)
        return (int(round(cx)), int(round(cy))), float(self.collision_radius)

    def _cell_at_position(
        self: Self,
        x: float,
        y: float,
        *,
        cell_size: int,
        cells: Collection[tuple[int, int]],
    ) -> tuple[int, int] | None:
        cx, cy = self._collision_center(x, y)
        cell = (int(cx // cell_size), int(cy // cell_size))
        if cell in cells:
            return cell
        return None

    def _is_pitfall_fall_position(
        self: Self,
        x: float,
        y: float,
        *,
        cell_size: int,
        pitfall_cell: tuple[int, int],
    ) -> bool:
        cx, cy = self._collision_center(x, y)
        pit_x = (pitfall_cell[0] + 0.5) * cell_size
        pit_y = (pitfall_cell[1] + 0.5) * cell_size
        threshold = cell_size * CAR_PITFALL_FALL_CENTER_RATIO
        return math.hypot(cx - pit_x, cy - pit_y) <= threshold

    def move(
        self: Self,
        dx: float,
        dy: float,
        walls: Iterable[Wall | SteelBeam],
        *,
        walls_nearby: bool = False,
        cell_size: int,
        pitfall_cells: Collection[tuple[int, int]] = (),
        blocked_cells: Collection[tuple[int, int]] = (),
    ) -> None:
        if self.health <= 0:
            return
        self.pending_pitfall_fall = False
        self.pitfall_eject_pos = None
        if dx == 0 and dy == 0:
            self.rect.center = (int(self.x), int(self.y))
            self.last_move_dx = 0.0
            self.last_move_dy = 0.0
            return
        new_x = self.x + dx
        new_y = self.y + dy

        hit_walls = []
        if walls_nearby:
            possible_walls = list(walls)
        else:
            possible_walls = [
                w
                for w in walls
                if abs(w.rect.centery - self.y) < 100
                and abs(w.rect.centerx - new_x) < 100
            ]
        car_center = self._collision_center(new_x, new_y)
        for wall in possible_walls:
            if _circle_wall_collision(car_center, self.collision_radius, wall):
                hit_walls.append(wall)

        entered_pitfall = False
        if pitfall_cells:
            entered_pitfall = (
                self._cell_at_position(
                    new_x,
                    new_y,
                    cell_size=cell_size,
                    cells=pitfall_cells,
                )
                is not None
            )
        entered_blocked = False
        if blocked_cells:
            entered_blocked = (
                self._cell_at_position(
                    new_x,
                    new_y,
                    cell_size=cell_size,
                    cells=blocked_cells,
                )
                is not None
            )

        if hit_walls or entered_blocked or entered_pitfall:
            if hit_walls:
                self._take_damage(CAR_WALL_DAMAGE)
                hit_walls.sort(
                    key=lambda w: (
                        (w.rect.centery - self.y) ** 2 + (w.rect.centerx - self.x) ** 2
                    )
                )
                nearest_wall = hit_walls[0]
                ordered_walls = [nearest_wall] + [
                    wall for wall in hit_walls if wall is not nearest_wall
                ]
                center_before = self._collision_center(new_x, new_y)
                center_after, separated = separate_circle_from_walls(
                    center_before,
                    float(self.collision_radius),
                    ordered_walls,
                    scale=2.1,
                    max_attempts=4,
                    first_extra_clearance=6.0,
                )
                new_x += center_after[0] - center_before[0]
                new_y += center_after[1] - center_before[1]
                if not separated:
                    new_x, new_y = self.last_safe_pos
            elif entered_blocked:
                # Wall-equivalent grid blockers (e.g. materials): stop without pitfall behavior.
                new_x = self.x
                new_y = self.y
            else:
                # Pitfall only: bounce back from current position
                new_x = self.x - dx * 0.5
                new_y = self.y - dy * 0.5

        if pitfall_cells:
            pitfall_cell = self._cell_at_position(
                new_x,
                new_y,
                cell_size=cell_size,
                cells=pitfall_cells,
            )
            if pitfall_cell is not None:
                if self._is_pitfall_fall_position(
                    new_x,
                    new_y,
                    cell_size=cell_size,
                    pitfall_cell=pitfall_cell,
                ):
                    self.pending_pitfall_fall = True
                    safe_x, safe_y = self.last_safe_pos
                    self.pitfall_eject_pos = (int(safe_x), int(safe_y))
                else:
                    bounce_x = self.x - dx * 0.5
                    bounce_y = self.y - dy * 0.5
                    bounce_cell = self._cell_at_position(
                        bounce_x,
                        bounce_y,
                        cell_size=cell_size,
                        cells=pitfall_cells,
                    )
                    if bounce_cell is None:
                        new_x = bounce_x
                        new_y = bounce_y
                    else:
                        safe_x, safe_y = self.last_safe_pos
                        new_x = safe_x
                        new_y = safe_y

        self.x = new_x
        self.y = new_y
        self.rect.center = (int(self.x), int(self.y))
        if not (
            pitfall_cells
            and self._cell_at_position(
                self.x,
                self.y,
                cell_size=cell_size,
                cells=pitfall_cells,
            )
        ):
            self.last_safe_pos = (self.x, self.y)
        self.last_move_dx = dx
        self.last_move_dy = dy
