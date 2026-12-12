"""Read-only robot frames selected from the current movement state."""

from functools import lru_cache

import pygame

from ..entities_constants import CARRIER_BOT_HEIGHT, CARRIER_BOT_WIDTH
from ..render_assets import build_patrol_bot_directional_surfaces
from ..render_constants import (
    PATROL_BOT_ARROW_COLOR,
    PATROL_BOT_BODY_COLOR,
    PATROL_BOT_OUTLINE_COLOR,
)


def patrol_image(size: int, mode: str, facing: int) -> pygame.Surface:
    frames = build_patrol_bot_directional_surfaces(
        size,
        arrow_scale=2.0 / 3.0 if mode == "auto" else 1.0,
        marker_mode="diamond" if mode == "waiting" else "single",
    )
    return frames[facing]


@lru_cache(maxsize=4)
def carrier_image(axis: str, direction: tuple[int, int]) -> pygame.Surface:
    surface = pygame.Surface((CARRIER_BOT_WIDTH, CARRIER_BOT_HEIGHT), pygame.SRCALPHA)
    rect = surface.get_rect()
    pygame.draw.rect(surface, PATROL_BOT_BODY_COLOR, rect)
    pygame.draw.rect(surface, PATROL_BOT_OUTLINE_COLOR, rect, width=2)
    # Slightly rounded corners: clear one pixel at each corner.
    surface.set_at((rect.left, rect.top), (0, 0, 0, 0))
    surface.set_at((rect.right - 1, rect.top), (0, 0, 0, 0))
    surface.set_at((rect.left, rect.bottom - 1), (0, 0, 0, 0))
    surface.set_at((rect.right - 1, rect.bottom - 1), (0, 0, 0, 0))

    cx = rect.width // 2
    cy = rect.height // 2
    marker_depth = max(2, min(rect.width, rect.height) // 6)
    marker_half = max(3, marker_depth * 2)
    offset = max(3, marker_depth + 2) + 1
    active_color = PATROL_BOT_ARROW_COLOR
    inactive_color = tuple(
        min(255, int((c * 0.35) + (255 * 0.65))) for c in PATROL_BOT_ARROW_COLOR
    )

    if axis == "y":
        up_tip_y = cy - offset
        up_base_y = up_tip_y + marker_depth
        up = [
            (cx, up_tip_y),
            (cx - marker_half, up_base_y),
            (cx + marker_half, up_base_y),
        ]
        # Mirror the same integer-grid triangle to keep up/down shape identical.
        down = [(px, rect.height - 1 - py) for px, py in up]
        up_color = active_color if direction[1] < 0 else inactive_color
        down_color = active_color if direction[1] > 0 else inactive_color
        pygame.draw.polygon(surface, up_color, up)
        pygame.draw.polygon(surface, down_color, down)
    else:
        left_tip_x = cx - offset
        left_base_x = left_tip_x + marker_depth
        left = [
            (left_tip_x, cy),
            (left_base_x, cy - marker_half),
            (left_base_x, cy + marker_half),
        ]
        # Mirror the same integer-grid triangle to keep left/right shape identical.
        right = [(rect.width - 1 - px, py) for px, py in left]
        left_color = active_color if direction[0] < 0 else inactive_color
        right_color = active_color if direction[0] > 0 else inactive_color
        pygame.draw.polygon(surface, left_color, left)
        pygame.draw.polygon(surface, right_color, right)
    return surface
