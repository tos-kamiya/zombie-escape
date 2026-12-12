"""Outlines of opaque areas (pygame.mask.from_surface(...).outline())."""

from __future__ import annotations

import numpy as np

from .surface import Surface

# Clockwise neighbor order starting east (image y grows downward).
_NEIGHBORS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def outline(surface: Surface, threshold: int = 127) -> list[tuple[int, int]]:
    """Boundary pixels of the first opaque blob, in tracing order.

    Pixels with alpha above ``threshold`` are solid (opaque surfaces are all
    solid). Tracing starts at the topmost-leftmost solid pixel and follows
    the 8-connected border clockwise (Moore neighborhood tracing).
    """
    image = surface.image
    if image.mode == "RGBA":
        solid = np.asarray(image.getchannel("A")) > threshold
    else:
        solid = np.ones((image.height, image.width), dtype=bool)
    ys, xs = np.nonzero(solid)
    if len(xs) == 0:
        return []
    height, width = solid.shape

    def filled(x: int, y: int) -> bool:
        return 0 <= x < width and 0 <= y < height and bool(solid[y, x])

    start = (int(xs[0]), int(ys[0]))
    points = [start]
    current = start
    # We arrived at start moving east along the row, so search from north-west.
    direction = 5
    for _ in range(4 * solid.size + 4):
        for turn in range(8):
            d = (direction + turn) % 8
            nx, ny = current[0] + _NEIGHBORS[d][0], current[1] + _NEIGHBORS[d][1]
            if filled(nx, ny):
                current = (nx, ny)
                # Backtrack: start the next search just after where we came from.
                direction = (d + 5) % 8
                break
        else:
            return points  # isolated pixel
        if current == start:
            break
        points.append(current)
    return points
