from collections import defaultdict
from types import SimpleNamespace
from typing import Any

import pytest
from pyglet.window import key as pyglet_key

from zombie_escape.engine import events as ev
from zombie_escape.engine import gamepad
from zombie_escape.engine import keys as K
from zombie_escape.input_utils import CommonAction, InputHelper, read_gamepad_move


def test_key_codes_match_pyglet() -> None:
    for name in ("BACKSPACE", "RETURN", "ESCAPE", "SPACE", "LEFT", "UP", "RIGHT"):
        assert getattr(K, "K_" + name) == getattr(pyglet_key, name)
    for name in ("DOWN", "LSHIFT", "RSHIFT", "F10", "F11", "BRACKETLEFT"):
        expected = getattr(pyglet_key, name)
        assert getattr(K, "K_" + name.replace("BRACKETLEFT", "LEFTBRACKET")) == expected
    assert K.K_RIGHTBRACKET == pyglet_key.BRACKETRIGHT
    for letter in "adfoprsw":
        assert getattr(K, "K_" + letter) == getattr(pyglet_key, letter.upper())
    assert K.normalize(pyglet_key.NUM_ENTER) == K.K_RETURN
    assert K.normalize(pyglet_key.NUM_7) == ord("7")
    assert K.normalize(pyglet_key._7) == ord("7")


def test_event_queue_clear_by_type() -> None:
    ev.clear()
    ev.post(ev.Event(ev.KEYDOWN, key=1))
    ev.post(ev.Event(ev.QUIT))
    ev.clear([ev.KEYDOWN])
    assert [e.type for e in ev.get()] == [ev.QUIT]
    assert ev.get() == []
    with pytest.raises(AttributeError):
        _ = ev.Event(ev.QUIT).size


class FakeDevice(SimpleNamespace):
    def push_handlers(self, handler: Any) -> None:
        self.handler = handler


@pytest.fixture
def controller(monkeypatch: pytest.MonkeyPatch) -> FakeDevice:
    device = FakeDevice(
        a=False, back=False, start=False, rightshoulder=False,
        leftx=0.0, lefty=0.0, righttrigger=0.0, dpadx=0.0, dpady=0.0,
    )  # fmt: skip
    pad = gamepad.Gamepad(device, is_controller=True)
    monkeypatch.setattr(gamepad, "_started", True)
    monkeypatch.setattr(gamepad, "_gamepad", pad)
    ev.clear()
    return device


def test_controller_buttons_and_dpad_become_actions(controller: FakeDevice) -> None:
    helper = InputHelper()
    handler = controller.handler
    handler.on_button_press(controller, "a")
    controller.a = True
    controller.dpadx, controller.dpady = 0.0, 1.0
    handler.on_dpad_motion(controller, (0.0, 1.0))
    snap = helper.snapshot(ev.get(), defaultdict(bool))
    assert snap.pressed(CommonAction.CONFIRM) and snap.held(CommonAction.CONFIRM)
    assert snap.pressed(CommonAction.UP) and snap.held(CommonAction.UP)
    assert snap.move_vector == (0.0, -1.0)

    controller.dpadx, controller.dpady = 0.0, 0.0
    handler.on_dpad_motion(controller, (0.0, 0.0))
    snap = helper.snapshot(ev.get(), defaultdict(bool))
    assert snap.released(CommonAction.UP) and not snap.held(CommonAction.UP)

    controller.leftx, controller.lefty = 0.1, 0.8
    controller.righttrigger = 0.9
    snap = helper.snapshot([], defaultdict(bool))
    assert snap.analog_vector == (0.0, 0.8)
    assert snap.held(CommonAction.ACCEL)


def test_plain_joystick_uses_xinput_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    device = FakeDevice(buttons=[False] * 8, x=0.0, y=0.0, hat_x=0, hat_y=0, rz=0.0)
    pad = gamepad.Gamepad(device, is_controller=False)
    ev.clear()
    pad.on_joybutton_press(device, 7)
    pad.on_joybutton_press(device, 3)  # unmapped
    pad.on_joyhat_motion(device, -1, 0)
    assert [(e.type, e.button) for e in ev.get()] == [
        (ev.GAMEPADBUTTONDOWN, gamepad.START),
        (ev.GAMEPADBUTTONDOWN, gamepad.DPAD_LEFT),
    ]
    device.buttons[6] = True
    device.hat_x, device.hat_y = 0, -1
    assert pad.button(gamepad.BACK) and pad.button(gamepad.DPAD_DOWN)
    assert read_gamepad_move(pad) == (0.0, 1.0)
