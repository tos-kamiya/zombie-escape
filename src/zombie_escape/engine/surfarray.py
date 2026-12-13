"""numpy access to surface pixels, indexed ``[x, y]`` like pygame.surfarray.

Arrays are copies. To change pixels, edit inside :func:`pixels`, which
writes the arrays back when the block ends.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .surface import SRCALPHA, Surface


@dataclass
class PixelView:
    """Views into one pixel array: ``rgb[x, y, c]`` and ``alpha[x, y]``."""

    rgb: np.ndarray
    alpha: np.ndarray | None


@contextmanager
def pixels(surface: Surface) -> Iterator[PixelView]:
    """Edit pixels in place; the surface is updated on exit."""
    image = surface.image
    data = np.array(image)  # (h, w, 3|4), writable copy
    rgb = data[..., :3].transpose(1, 0, 2)
    alpha = data[..., 3].T if image.mode == "RGBA" else None
    yield PixelView(rgb, alpha)
    surface.replace_image(Image.fromarray(data, image.mode))


def array3d(surface: Surface) -> np.ndarray:
    """RGB as a (w, h, 3) uint8 array."""
    return np.asarray(surface.image)[..., :3].transpose(1, 0, 2).copy()


def array_alpha(surface: Surface) -> np.ndarray:
    """Alpha as a (w, h) uint8 array (255 for opaque surfaces)."""
    image = surface.image
    if image.mode != "RGBA":
        return np.full((image.width, image.height), 255, dtype=np.uint8)
    return np.asarray(image.getchannel("A")).T.copy()


def make_surface(array: np.ndarray) -> Surface:
    """An opaque surface from a (w, h, 3) array."""
    data = np.ascontiguousarray(np.asarray(array, dtype=np.uint8).transpose(1, 0, 2))
    return Surface.from_image(Image.fromarray(data, "RGB"))


def make_alpha_surface(rgb: np.ndarray, alpha: np.ndarray) -> Surface:
    """A surface with per-pixel alpha from (w, h, 3) and (w, h) arrays."""
    w, h = alpha.shape
    data = np.empty((h, w, 4), dtype=np.uint8)
    data[..., :3] = np.asarray(rgb).transpose(1, 0, 2)
    data[..., 3] = np.asarray(alpha).T
    surface = Surface((w, h), SRCALPHA)
    surface.replace_image(Image.fromarray(data, "RGBA"))
    return surface


def rows(surface: Surface) -> np.ndarray:
    """Pixels as an (h, w, channels) array (row-major, Pillow's layout)."""
    return np.asarray(surface.image)


def set_rows(surface: Surface, data: np.ndarray) -> None:
    """Replace all pixels from an (h, w, channels) array of the same mode."""
    surface.replace_image(
        Image.fromarray(np.ascontiguousarray(data, dtype=np.uint8), surface.image.mode)
    )


def alpha_rows(surface: Surface) -> np.ndarray:
    """Alpha as an (h, w) uint8 array."""
    image = surface.image
    if image.mode != "RGBA":
        return np.full((image.height, image.width), 255, dtype=np.uint8)
    return np.asarray(image.getchannel("A")).copy()


def set_alpha_rows(surface: Surface, alpha: np.ndarray) -> None:
    """Set the alpha of an alpha surface from an (h, w) array."""
    image = surface.image
    if image.mode != "RGBA":
        raise ValueError("surface has no per-pixel alpha")
    band = Image.fromarray(np.ascontiguousarray(alpha, dtype=np.uint8), "L")
    image.putalpha(band)
    surface.replace_image(image)
