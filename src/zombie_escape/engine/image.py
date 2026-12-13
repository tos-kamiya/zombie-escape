"""Loading and saving surfaces as image files."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from .surface import Surface


def load(path: str | Path) -> Surface:
    """Load an image; files with transparency get per-pixel alpha."""
    with Image.open(path) as image:
        image.load()
        return Surface.from_image(image)


def save(surface: Surface, path: str | Path) -> None:
    surface.image.save(path)
