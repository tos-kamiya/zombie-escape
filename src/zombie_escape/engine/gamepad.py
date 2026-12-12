"""Gamepads through :mod:`pyglet.input`, as named buttons and axes.

A device with a controller mapping (``pyglet.input.Controller``) is preferred;
any other joystick falls back to the common XInput button layout. Either way
the game sees the button names below, and the D-pad (or hat) as the four
``dp*`` buttons. Presses and releases are posted to :mod:`.events`.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from . import events

logger = logging.getLogger(__name__)

A = "a"
BACK = "back"
START = "start"
RIGHT_SHOULDER = "rightshoulder"
DPAD_UP = "dpup"
DPAD_DOWN = "dpdown"
DPAD_LEFT = "dpleft"
DPAD_RIGHT = "dpright"

# Plain joysticks: XInput order (A, B, X, Y, LB, RB, Back, Start).
_JOYSTICK_BUTTONS = {0: A, 5: RIGHT_SHOULDER, 6: BACK, 7: START}
_JOYSTICK_INDEX = {name: index for index, name in _JOYSTICK_BUTTONS.items()}


def _dpad_buttons(x: float, y: float) -> set[str]:
    """D-pad buttons held for a direction (y up is positive)."""
    held = set()
    if x < -0.5:
        held.add(DPAD_LEFT)
    elif x > 0.5:
        held.add(DPAD_RIGHT)
    if y > 0.5:
        held.add(DPAD_UP)
    elif y < -0.5:
        held.add(DPAD_DOWN)
    return held


class Gamepad:
    """One opened device; ``device`` is a pyglet Controller or Joystick."""

    def __init__(self, device: Any, *, is_controller: bool) -> None:
        self.device = device
        self.is_controller = is_controller
        self._dpad: set[str] = set()
        device.push_handlers(self)

    # State, polled from the device.

    def button(self, name: str) -> bool:
        if name.startswith("dp"):
            return name in self._dpad_state()
        if self.is_controller:
            return bool(getattr(self.device, name, False))
        index = _JOYSTICK_INDEX.get(name)
        buttons = self.device.buttons
        return index is not None and index < len(buttons) and bool(buttons[index])

    def stick(self) -> tuple[float, float]:
        """Left stick, -1..1 with y down positive."""
        device = self.device
        if self.is_controller:
            return float(device.leftx), float(device.lefty)
        return float(device.x), float(device.y)

    def right_trigger(self) -> float:
        device = self.device
        if self.is_controller:
            return float(device.righttrigger)
        return float(getattr(device, "rz", 0.0))

    def _dpad_state(self) -> set[str]:
        device = self.device
        if self.is_controller:
            return _dpad_buttons(device.dpadx, device.dpady)
        return _dpad_buttons(device.hat_x, device.hat_y)

    # Transitions, from pyglet's device events.

    def _post(self, pressed: bool, name: str) -> None:
        kind = events.GAMEPADBUTTONDOWN if pressed else events.GAMEPADBUTTONUP
        events.post(events.Event(kind, button=name))

    def _dpad_motion(self, x: float, y: float) -> None:
        held = _dpad_buttons(x, y)
        for name in sorted(self._dpad - held):
            self._post(False, name)
        for name in sorted(held - self._dpad):
            self._post(True, name)
        self._dpad = held

    def on_button_press(self, controller: Any, button: str) -> None:
        self._post(True, button)

    def on_button_release(self, controller: Any, button: str) -> None:
        self._post(False, button)

    def on_dpad_motion(self, controller: Any, vector: Any) -> None:
        self._dpad_motion(vector[0], vector[1])

    def on_joybutton_press(self, joystick: Any, button: int) -> None:
        name = _JOYSTICK_BUTTONS.get(button)
        if name is not None:
            self._post(True, name)

    def on_joybutton_release(self, joystick: Any, button: int) -> None:
        name = _JOYSTICK_BUTTONS.get(button)
        if name is not None:
            self._post(False, name)

    def on_joyhat_motion(self, joystick: Any, hat_x: float, hat_y: float) -> None:
        self._dpad_motion(hat_x, hat_y)

    def close(self) -> None:
        from pyglet.input import DeviceException

        self.device.remove_handlers(self)
        try:
            self.device.close()
        except DeviceException as exc:
            logger.debug("closing gamepad failed: %s", exc)


_gamepad: Gamepad | None = None
_manager: Any = None
_started = False


def _open(device: Any, *, is_controller: bool) -> Gamepad | None:
    from pyglet.input import DeviceException

    try:
        device.open()
    except DeviceException as exc:
        logger.info("cannot open gamepad %s: %s", getattr(device, "name", "?"), exc)
        return None
    return Gamepad(device, is_controller=is_controller)


def _open_first() -> Gamepad | None:
    import pyglet.input

    for controller in pyglet.input.get_controllers():
        if (pad := _open(controller, is_controller=True)) is not None:
            return pad
    for joystick in pyglet.input.get_joysticks():
        if (pad := _open(joystick, is_controller=False)) is not None:
            return pad
    return None


def _on_connect(controller: Any) -> None:
    global _gamepad
    if _gamepad is None:
        _gamepad = _open(controller, is_controller=True)
    events.post(events.Event(events.GAMEPADADDED))


def _on_disconnect(controller: Any) -> None:
    global _gamepad
    if _gamepad is not None and _gamepad.device is controller:
        _gamepad.close()
        _gamepad = _open_first()
    events.post(events.Event(events.GAMEPADREMOVED))


def start() -> None:
    """Open the first gamepad and watch for hot-plugging (once)."""
    global _gamepad, _manager, _started
    if _started:
        return
    _started = True
    try:
        import pyglet.input

        _gamepad = _open_first()
        _manager = pyglet.input.ControllerManager()
        _manager.push_handlers(on_connect=_on_connect, on_disconnect=_on_disconnect)
    except (ImportError, OSError) as exc:
        # No input backend on this system: keyboard and mouse only.
        logger.info("gamepads unavailable: %s", exc)
        _manager = None


def stop() -> None:
    global _gamepad, _manager, _started
    if _gamepad is not None:
        _gamepad.close()
    _gamepad = None
    _manager = None
    _started = False


def current() -> Gamepad | None:
    return _gamepad


def pump() -> None:
    """Deliver pending device events (the game runs its own loop)."""
    if not _started:
        return
    import pyglet.app

    loop = pyglet.app.platform_event_loop
    # XInput (Windows) and hot-plug notices arrive as posted events.
    loop.dispatch_posted_events()
    if sys.platform.startswith("linux") and _gamepad is not None:
        # evdev devices are serviced by the X event loop's select().
        loop.step(0)
