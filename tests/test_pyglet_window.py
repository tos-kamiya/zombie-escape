from collections import defaultdict
from types import SimpleNamespace

import pyglet
import pytest

from zombie_escape import windowing
from zombie_escape.engine import events as ev
from zombie_escape.engine import keys as K
from zombie_escape.pyglet_window import PygletWindow, logical_position, viewport


@pytest.mark.parametrize("size", [(800, 600), (1366, 768), (801, 901), (1000, 600)])
def test_viewport_and_mouse_use_the_same_letterbox(size: tuple[int, int]) -> None:
    left, bottom, width, height = viewport(*size)
    assert logical_position(left, bottom + height - 1, *size) == (0, 0)
    assert logical_position(left + width - 1, bottom, *size) == (399, 299)
    assert logical_position(left - 1, bottom, *size)[0] < 0
    assert logical_position(left, bottom - 1, *size)[1] == 300


@pytest.fixture
def native(monkeypatch: pytest.MonkeyPatch) -> PygletWindow:
    # Exercise the event adapter without requiring a window server.
    backend = object.__new__(PygletWindow)
    backend.window = SimpleNamespace(get_size=lambda: (1000, 600))
    backend.keys = defaultdict(bool)
    backend._button_ids = {1: 1}
    backend.buttons = [False] * 3
    backend.inside = False
    backend.focused = True
    backend._pointer = None
    backend._switching_fullscreen = False
    monkeypatch.setattr(windowing, "_native", backend)
    return backend


def test_native_events_and_focus_loss(
    native: PygletWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[ev.Event] = []
    monkeypatch.setattr(ev, "post", events.append)
    assert native.on_key_press(K.K_ESCAPE, 0)
    native.on_key_press(K.K_ESCAPE, 0)
    assert windowing.pressed_keys()[K.K_ESCAPE]
    assert len(events) == 1 and events[0].key == K.K_ESCAPE
    native.on_key_release(K.K_ESCAPE, 0)
    native.on_key_press(ord("7"), 0)
    assert events[-1].unicode == "7"
    native.on_mouse_press(500, 299, 1, 0)
    assert windowing.mouse_position() == (200, 150)
    assert windowing.mouse_buttons(3) == (True, False, False)
    native.on_deactivate()
    assert not windowing.keyboard_focused()
    assert not windowing.mouse_focused()
    assert not windowing.pressed_keys()[ord("7")]
    assert not any(windowing.mouse_buttons(3))
    native.on_activate()
    assert windowing.keyboard_focused()
    native.on_mouse_leave(1000, 300)
    assert not windowing.mouse_focused()
    native.on_close()
    assert events[-1].type == ev.QUIT


@pytest.mark.parametrize(
    "location, expected_screen",
    [((-900, 100), 0), ((-300, 100), 1), ((100, 100), 1), ((3000, 100), 1)],
)
def test_fullscreen_uses_screen_with_most_window_overlap(
    native: PygletWindow,
    monkeypatch: pytest.MonkeyPatch,
    location: tuple[int, int],
    expected_screen: int,
) -> None:
    monkeypatch.setattr(pyglet, "compat_platform", "linux")
    events: list[ev.Event] = []
    monkeypatch.setattr(ev, "post", events.append)
    screens = [
        SimpleNamespace(x=-1280, y=0, width=1280, height=1024),
        SimpleNamespace(x=0, y=0, width=1920, height=1080),
    ]
    calls = []

    def set_fullscreen(enable: bool, **kwargs: object) -> None:
        # Intermediate sizes reported while switching must be ignored.
        native.on_resize(123, 45)
        calls.append((enable, kwargs))

    native.window = SimpleNamespace(
        display=SimpleNamespace(get_screens=lambda: screens),
        screen=screens[1],
        fullscreen=False,
        get_location=lambda: location,
        get_size=lambda: (800, 600),
        get_framebuffer_size=lambda: (800, 600),
        set_fullscreen=set_fullscreen,
    )
    native.toggle_fullscreen()
    native.window.fullscreen = True
    native.toggle_fullscreen()
    assert calls == [(True, {"screen": screens[expected_screen]}), (False, {})]
    assert [e.size for e in events] == [(800, 600), (800, 600)]
