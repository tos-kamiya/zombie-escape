"""The game window (pyglet) and the input state it reports."""

from __future__ import annotations

import os
import sys
from collections import defaultdict
from typing import TYPE_CHECKING, Protocol

from .engine import events, gamepad
from .engine.events import Event
from .screen_constants import (
    DEFAULT_WINDOW_SCALE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    WINDOW_SCALE_MAX,
    WINDOW_SCALE_MIN,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .engine.surface import Surface
    from .models import GameData
    from .pyglet_window import PygletWindow

current_window_scale = DEFAULT_WINDOW_SCALE  # Applied to the OS window only
current_fullscreen = False
current_window_size = (
    int(SCREEN_WIDTH * DEFAULT_WINDOW_SCALE),
    int(SCREEN_HEIGHT * DEFAULT_WINDOW_SCALE),
)
_VSYNC_ENV = os.environ.get("ZOMBIE_ESCAPE_VSYNC")
_VSYNC = _VSYNC_ENV is None or _VSYNC_ENV not in ("0", "false", "False")

__all__ = [
    "apply_window_scale",
    "close_window",
    "keyboard_focused",
    "mouse_buttons",
    "mouse_focused",
    "mouse_position",
    "nudge_window_scale",
    "open_window",
    "poll_events",
    "present",
    "pressed_keys",
    "pump_events",
    "set_mouse_visible",
    "sync_window_size",
    "toggle_fullscreen",
    "window_size",
]


_native: PygletWindow | None = None
# Without a window (headless tools and tests) no key is ever held.
_NO_KEYS: defaultdict[int, bool] = defaultdict(bool)


def _headless() -> bool:
    if os.environ.get("ZOMBIE_ESCAPE_HEADLESS") not in (None, "", "0"):
        return True
    return sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    )


def open_window() -> None:
    """Open the window; the platform window manager places it."""
    global _native
    if _native is not None or _headless():
        return
    from .pyglet_window import PygletWindow

    _native = PygletWindow(*current_window_size, vsync=_VSYNC)


def close_window() -> None:
    global _native
    gamepad.stop()
    if _native is not None:
        _native.close()
        _native = None


def pump_events() -> None:
    if _native is not None:
        _native.window.dispatch_events()
    gamepad.pump()


def poll_events() -> list[Event]:
    pump_events()
    return events.get()


class KeyState(Protocol):
    def __getitem__(self, code: int, /) -> bool: ...


def pressed_keys() -> KeyState:
    return _native.keys if _native is not None else _NO_KEYS


def keyboard_focused() -> bool:
    return _native.focused if _native is not None else False


def mouse_focused() -> bool:
    return _native is not None and _native.focused and _native.inside


def mouse_position() -> tuple[int, int]:
    return _native.position if _native is not None else (-1, -1)


def mouse_buttons(count: int) -> tuple[bool, ...]:
    if _native is not None:
        return tuple(_native.buttons[:count])
    return (False,) * count


def set_mouse_visible(visible: bool) -> None:
    if _native is not None:
        _native.window.set_mouse_visible(visible)


def window_size() -> tuple[int, int] | None:
    """The window's drawable size, or None without a window."""
    if _native is None:
        return None
    return _native.window.get_size()


def present(logical_surface: Surface) -> None:
    """Show the logical frame, letterboxed, in the window."""
    if _native is not None:
        _native.present(logical_surface)


def apply_window_scale(scale: float, *, game_data: GameData | None = None) -> None:
    """Resize the OS window; the logical frame stays 400x300."""
    global current_window_scale, current_fullscreen
    current_window_scale = max(WINDOW_SCALE_MIN, min(WINDOW_SCALE_MAX, scale))
    width = max(1, int(SCREEN_WIDTH * current_window_scale))
    height = max(1, int(SCREEN_HEIGHT * current_window_scale))
    if _native is not None:
        if _native.window.fullscreen:
            _native.toggle_fullscreen()
        _native.window.set_size(width, height)
    current_fullscreen = False
    if game_data is not None:
        game_data.state.overview_created = False


def nudge_window_scale(multiplier: float, *, game_data: GameData | None = None) -> None:
    """Grow or shrink the window by one step of the zoom level."""
    delta = 1.0 if multiplier >= 1.0 else -1.0
    apply_window_scale(current_window_scale + delta, game_data=game_data)


def toggle_fullscreen(*, game_data: GameData | None = None) -> None:
    """Toggle fullscreen without persisting the setting."""
    global current_fullscreen
    if _native is not None:
        _native.toggle_fullscreen()
        current_fullscreen = _native.window.fullscreen
    if game_data is not None:
        game_data.state.overview_created = False


def sync_window_size(event: Event, *, game_data: GameData | None = None) -> None:
    """Track the size the window manager gave the window (maximize, drag)."""
    global current_window_scale, current_window_size
    size = getattr(event, "size", None)
    if not size:
        return
    width, height = max(1, int(size[0])), max(1, int(size[1]))
    current_window_size = (width, height)
    if not current_fullscreen:
        scale = min(width / SCREEN_WIDTH, height / SCREEN_HEIGHT)
        current_window_scale = max(WINDOW_SCALE_MIN, min(WINDOW_SCALE_MAX, scale))
    if game_data is not None:
        game_data.state.overview_created = False
