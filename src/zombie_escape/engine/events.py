"""A small event queue fed by the native window and input devices."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from typing import Any

QUIT = 1
KEYDOWN = 2
KEYUP = 3
MOUSEMOTION = 4
MOUSEBUTTONDOWN = 5
MOUSEBUTTONUP = 6
MOUSEWHEEL = 7
WINDOWSIZECHANGED = 8
WINDOWFOCUSGAINED = 9
WINDOWFOCUSLOST = 10
GAMEPADADDED = 11
GAMEPADREMOVED = 12
GAMEPADBUTTONDOWN = 13
GAMEPADBUTTONUP = 14


class Event:
    """An event with a type and keyword attributes (key, pos, button, ...)."""

    def __init__(self, type: int, **attrs: Any) -> None:
        self.type = type
        self.__dict__.update(attrs)

    def __getattr__(self, name: str) -> Any:
        raise AttributeError(f"event {self.type} has no attribute {name!r}")

    def __repr__(self) -> str:
        attrs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items() if k != "type")
        return f"Event({self.type}{', ' if attrs else ''}{attrs})"


_queue: deque[Event] = deque()


def post(event: Event) -> None:
    _queue.append(event)


def get() -> list[Event]:
    events = list(_queue)
    _queue.clear()
    return events


def clear(types: Iterable[int] | None = None) -> None:
    if types is None:
        _queue.clear()
        return
    drop = set(types)
    kept = [event for event in _queue if event.type not in drop]
    _queue.clear()
    _queue.extend(kept)
