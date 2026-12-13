from __future__ import annotations

from collections.abc import Iterable
from enum import IntFlag
from typing import Any

from ..entities.base import RectSprite
from ..world_rect import WorldRect

SPATIAL_INDEX_CELL_SIZE = 32


class SpatialKind(IntFlag):
    NONE = 0
    PLAYER = 1 << 0
    CAR = 1 << 1
    ZOMBIE = 1 << 2
    ZOMBIE_DOG = 1 << 3
    TRAPPED_ZOMBIE = 1 << 4
    SURVIVOR = 1 << 5
    PATROL_BOT = 1 << 6
    ALL = PLAYER | CAR | ZOMBIE | ZOMBIE_DOG | TRAPPED_ZOMBIE | SURVIVOR | PATROL_BOT


_KIND_BY_TYPE: dict[type[Any], int] | None = None
_KIND_BASES: tuple[tuple[type[Any], int], ...] = ()


def _init_kind_lookup() -> dict[type[Any], int]:
    global _KIND_BY_TYPE, _KIND_BASES
    from ..entities import (
        Car,
        PatrolBot,
        Player,
        Survivor,
        TrappedZombie,
        Zombie,
        ZombieDog,
    )

    _KIND_BASES = (
        (Player, int(SpatialKind.PLAYER)),
        (Car, int(SpatialKind.CAR)),
        (ZombieDog, int(SpatialKind.ZOMBIE_DOG)),
        (Zombie, int(SpatialKind.ZOMBIE)),
        (TrappedZombie, int(SpatialKind.TRAPPED_ZOMBIE)),
        (Survivor, int(SpatialKind.SURVIVOR)),
        (PatrolBot, int(SpatialKind.PATROL_BOT)),
    )
    _KIND_BY_TYPE = dict(_KIND_BASES)
    return _KIND_BY_TYPE


def _kind_bits_for_entity(entity: RectSprite) -> int:
    lookup = _KIND_BY_TYPE
    if lookup is None:
        lookup = _init_kind_lookup()
    bits = lookup.get(type(entity))
    if bits is not None:
        return bits
    for cls, kind_bits in _KIND_BASES:
        if isinstance(entity, cls):
            lookup[type(entity)] = kind_bits
            return kind_bits
    return 0


def kind_for_entity(entity: RectSprite) -> SpatialKind:
    return SpatialKind(_kind_bits_for_entity(entity))


class SpatialIndex:
    def __init__(self, cell_size: int = SPATIAL_INDEX_CELL_SIZE) -> None:
        self.cell_size = max(1, int(cell_size))
        self._cells: dict[tuple[int, int], list[tuple[RectSprite, int]]] = {}

    def clear(self) -> None:
        self._cells.clear()

    def rebuild(self, entities: Iterable[RectSprite]) -> None:
        cells = self._cells
        cells.clear()
        cell_size = self.cell_size
        lookup = _KIND_BY_TYPE
        if lookup is None:
            lookup = _init_kind_lookup()
        for entity in entities:
            if not entity.alive():
                continue
            kind_bits = lookup.get(type(entity))
            if kind_bits is None:
                kind_bits = _kind_bits_for_entity(entity)
            if kind_bits == 0:
                continue
            rect = entity.rect
            cell = (rect.centerx // cell_size, rect.centery // cell_size)
            bucket = cells.get(cell)
            if bucket is None:
                cells[cell] = [(entity, kind_bits)]
            else:
                bucket.append((entity, kind_bits))

    def insert(self, entity: RectSprite, kind: SpatialKind) -> None:
        rect = entity.rect
        cell = (rect.centerx // self.cell_size, rect.centery // self.cell_size)
        bucket = self._cells.get(cell)
        entry = (entity, int(kind))
        if bucket is None:
            self._cells[cell] = [entry]
        else:
            bucket.append(entry)

    def query_radius(
        self,
        center: tuple[float, float],
        radius: float,
        *,
        kinds: SpatialKind = SpatialKind.ALL,
    ) -> list[RectSprite]:
        mask = int(kinds)
        if mask == 0 or radius <= 0:
            return []
        cx, cy = center
        cell_size = self.cell_size
        min_x = int((cx - radius) // cell_size)
        max_x = int((cx + radius) // cell_size)
        min_y = int((cy - radius) // cell_size)
        max_y = int((cy + radius) // cell_size)
        radius_sq = radius * radius
        results: list[RectSprite] = []
        seen: set[int] = set()
        cells_get = self._cells.get
        for cell_y in range(min_y, max_y + 1):
            for cell_x in range(min_x, max_x + 1):
                bucket = cells_get((cell_x, cell_y))
                if not bucket:
                    continue
                for entity, kind in bucket:
                    if not (kind & mask):
                        continue
                    ent_id = id(entity)
                    if ent_id in seen:
                        continue
                    rect = entity.rect
                    dx = rect.centerx - cx
                    dy = rect.centery - cy
                    if dx * dx + dy * dy <= radius_sq:
                        results.append(entity)
                        seen.add(ent_id)
        return results

    def query_aabb(
        self,
        rect: WorldRect,
        *,
        kinds: SpatialKind = SpatialKind.ALL,
    ) -> list[RectSprite]:
        mask = int(kinds)
        if mask == 0:
            return []
        cell_size = self.cell_size
        min_x = rect.left // cell_size
        max_x = rect.right // cell_size
        min_y = rect.top // cell_size
        max_y = rect.bottom // cell_size
        results: list[RectSprite] = []
        seen: set[int] = set()
        cells_get = self._cells.get
        for cell_y in range(min_y, max_y + 1):
            for cell_x in range(min_x, max_x + 1):
                bucket = cells_get((cell_x, cell_y))
                if not bucket:
                    continue
                for entity, kind in bucket:
                    if not (kind & mask):
                        continue
                    ent_id = id(entity)
                    if ent_id in seen:
                        continue
                    if rect.colliderect(entity.rect):
                        results.append(entity)
                        seen.add(ent_id)
        return results

    def query_cells(
        self,
        *,
        min_cell_x: int,
        max_cell_x: int,
        min_cell_y: int,
        max_cell_y: int,
        kinds: SpatialKind = SpatialKind.ALL,
    ) -> list[RectSprite]:
        mask = int(kinds)
        if mask == 0:
            return []
        if min_cell_x > max_cell_x or min_cell_y > max_cell_y:
            return []
        results: list[RectSprite] = []
        seen: set[int] = set()
        cells_get = self._cells.get
        for cell_y in range(min_cell_y, max_cell_y + 1):
            for cell_x in range(min_cell_x, max_cell_x + 1):
                bucket = cells_get((cell_x, cell_y))
                if not bucket:
                    continue
                for entity, kind in bucket:
                    if not (kind & mask):
                        continue
                    ent_id = id(entity)
                    if ent_id in seen:
                        continue
                    results.append(entity)
                    seen.add(ent_id)
        return results
