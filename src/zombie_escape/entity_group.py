"""World membership and deterministic iteration without a rendering backend."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, Generic, TypeVar


class Entity:
    """An entity is active while registered in at least one world group."""

    def __init__(self) -> None:
        self._groups: set[EntityGroup[Any]] = set()

    def alive(self) -> bool:
        return bool(self._groups)

    def kill(self) -> None:
        for group in tuple(self._groups):
            group.remove(self)

    def groups(self) -> list[EntityGroup[Any]]:
        return list(self._groups)


T = TypeVar("T", bound=Entity)


class EntityGroup(Generic[T]):
    """Unique members ordered by layer, then by insertion within each layer."""

    def __init__(self, members: Iterable[T] = ()) -> None:
        self._members: dict[T, int] = {}
        self._snapshot: tuple[T, ...] | None = None
        self.extend(members)

    def add(self, *members: T, layer: int = 0) -> None:
        self.extend(members, layer=layer)

    def extend(self, members: Iterable[T], *, layer: int = 0) -> None:
        for entity in members:
            if entity in self._members:
                continue
            entity._groups.add(self)
            self._members[entity] = layer
            self._snapshot = None

    def remove(self, entity: T) -> None:
        if entity in self._members:
            del self._members[entity]
            entity._groups.remove(self)
            self._snapshot = None

    def __contains__(self, entity: object) -> bool:
        return entity in self._members

    def __len__(self) -> int:
        return len(self._members)

    def __iter__(self) -> Iterator[T]:
        # Updates can kill or spawn entities. Existing iterators finish their
        # original snapshot, while the next query observes the new membership.
        if self._snapshot is None:
            self._snapshot = tuple(sorted(self._members, key=self._members.__getitem__))
        return iter(self._snapshot)
