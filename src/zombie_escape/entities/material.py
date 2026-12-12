from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..engine import gfx

if sys.version_info >= (3, 11):
    from typing import Self
else:  # pragma: no cover - Python 3.10 fallback
    from typing_extensions import Self

from ..entities_constants import MATERIAL_SIZE

if TYPE_CHECKING:  # pragma: no cover - typing-only imports
    from .carrier_bot import CarrierBot
from .base import RectSprite, centered_square


class Material(RectSprite):
    """Passive carryable object for carrier bots."""

    def __init__(self: Self, x: float, y: float, *, size: int = MATERIAL_SIZE) -> None:
        super().__init__()
        safe_size = max(4, int(size))
        self.rect = centered_square(x, y, safe_size)
        self.x = float(self.rect.centerx)
        self.y = float(self.rect.centery)
        self.collision_radius = float(max(1.0, safe_size * 0.5))
        # Entity-shadow system uses radius; 0.8x icon width => 0.4x radius.
        self.shadow_radius = max(1, int(safe_size * 0.4))
        self.shadow_shape = "rect"
        self.shadow_size = (
            max(1, int(safe_size * 1.2)),
            max(1, int(safe_size * 1.2)),
        )
        self.shadow_offset_scale = 1.0
        self.carried_by: CarrierBot | None = None

    @property
    def image(self: Self) -> gfx.Surface:
        from ..render_assets.items import build_material_surface

        return build_material_surface(self.rect.width)

    def place_at(self: Self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.rect.center = (int(self.x), int(self.y))
