from __future__ import annotations

import math

from ..render_constants import ANGLE_BINS

ANGLE_STEP = math.tau / ANGLE_BINS


def brighten_color(
    color: tuple[int, int, int], *, factor: float = 1.125
) -> tuple[int, int, int]:
    r, g, b = (min(255, int(c * factor + 0.5)) for c in color)
    return r, g, b


def scale_color(color: tuple[int, int, int], *, ratio: float) -> tuple[int, int, int]:
    r, g, b = (max(0, min(255, int(c * ratio + 0.5))) for c in color)
    return r, g, b
