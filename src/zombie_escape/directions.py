import math

from .render_constants import ANGLE_BINS


def angle_bin_from_vector(
    dx: float, dy: float, *, bins: int = ANGLE_BINS
) -> int | None:
    if dx == 0 and dy == 0:
        return None
    angle = math.atan2(dy, dx)
    if angle < 0:
        angle += math.tau
    step = math.tau / bins
    return round(angle / step) % bins
