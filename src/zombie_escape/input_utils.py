from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any, ClassVar

from . import windowing
from .engine import events, gamepad
from .engine import keys as K
from .engine.events import Event

DEADZONE = 0.25


class CommonAction(Enum):
    CONFIRM = auto()
    BACK = auto()
    START = auto()
    UP = auto()
    DOWN = auto()
    LEFT = auto()
    RIGHT = auto()
    ACCEL = auto()


class KeyboardShortcut(Enum):
    RETRY = auto()
    WINDOW_SCALE_DOWN = auto()
    WINDOW_SCALE_UP = auto()
    TOGGLE_FULLSCREEN = auto()


@dataclass(frozen=True)
class ActionState:
    pressed: bool = False
    released: bool = False
    held: bool = False


@dataclass(frozen=True)
class InputSnapshot:
    actions: dict[CommonAction, ActionState]
    analog_vector: tuple[float, float]
    move_vector: tuple[float, float]
    text_input: str
    keyboard_pressed_keys: set[int]
    shortcuts_pressed: set[KeyboardShortcut]

    def pressed(self, action: CommonAction) -> bool:
        state = self.actions.get(action)
        return bool(state and state.pressed)

    def released(self, action: CommonAction) -> bool:
        state = self.actions.get(action)
        return bool(state and state.released)

    def held(self, action: CommonAction) -> bool:
        state = self.actions.get(action)
        return bool(state and state.held)

    def shortcut_pressed(self, shortcut: KeyboardShortcut) -> bool:
        return shortcut in self.shortcuts_pressed


@dataclass(frozen=True)
class ClickTarget:
    target_id: Any
    rect: Any
    enabled: bool = True


@dataclass(frozen=True)
class MouseState:
    pos: tuple[int, int]
    focused: bool
    buttons: tuple[bool, bool, bool]


def read_mouse_state(*, button_count: int = 3) -> MouseState:
    raw_pos = windowing.mouse_position()
    raw_buttons = windowing.mouse_buttons(button_count)
    left = bool(raw_buttons[0]) if len(raw_buttons) > 0 else False
    middle = bool(raw_buttons[1]) if len(raw_buttons) > 1 else False
    right = bool(raw_buttons[2]) if len(raw_buttons) > 2 else False
    return MouseState(
        pos=(int(raw_pos[0]), int(raw_pos[1])),
        focused=bool(windowing.mouse_focused()),
        buttons=(left, middle, right),
    )


class ClickableMap:
    """Simple rect-based target map for hover/click selection."""

    def __init__(self) -> None:
        self._targets: list[ClickTarget] = []

    def set_targets(self, targets: Iterable[ClickTarget]) -> None:
        self._targets = list(targets)

    def pick_hover(self, pos: tuple[int, int]) -> Any | None:
        for target in self._targets:
            if target.enabled and target.rect.collidepoint(pos):
                return target.target_id
        return None

    def pick_click(self, pos: tuple[int, int]) -> Any | None:
        return self.pick_hover(pos)


class MouseUiGuard:
    """Focus-aware mouse gate with one-frame suppression after focus regain."""

    def __init__(self, *, regain_guard_frames: int = 1) -> None:
        self._regain_guard_frames = max(0, int(regain_guard_frames))
        self._guard_frames = 0

    def handle_focus_event(self, event: Event) -> None:
        if event.type == events.WINDOWFOCUSGAINED:
            self._guard_frames = self._regain_guard_frames

    def can_process_mouse(self) -> bool:
        return bool(windowing.mouse_focused()) and self._guard_frames == 0

    def end_frame(self) -> None:
        if self._guard_frames > 0:
            self._guard_frames -= 1


class InputHelper:
    """Normalize keyboard/gamepad input into action-based snapshots."""

    _KEYBOARD_ACTION_KEYS: ClassVar[dict[CommonAction, tuple[int, ...]]] = {
        CommonAction.CONFIRM: (K.K_RETURN, K.K_SPACE),
        CommonAction.BACK: (K.K_ESCAPE,),
        CommonAction.START: (K.K_p,),
        CommonAction.UP: (K.K_UP, K.K_w),
        CommonAction.DOWN: (K.K_DOWN, K.K_s),
        CommonAction.LEFT: (K.K_LEFT, K.K_a),
        CommonAction.RIGHT: (K.K_RIGHT, K.K_d),
    }
    _KEYBOARD_SHORTCUT_KEYS: ClassVar[dict[KeyboardShortcut, tuple[int, ...]]] = {
        KeyboardShortcut.RETRY: (K.K_r,),
        KeyboardShortcut.WINDOW_SCALE_DOWN: (K.K_LEFTBRACKET,),
        KeyboardShortcut.WINDOW_SCALE_UP: (K.K_RIGHTBRACKET,),
        KeyboardShortcut.TOGGLE_FULLSCREEN: (K.K_f, K.K_F11),
    }
    _GAMEPAD_ACTION_BUTTONS: ClassVar[dict[str, CommonAction]] = {
        gamepad.A: CommonAction.CONFIRM,
        gamepad.BACK: CommonAction.BACK,
        gamepad.START: CommonAction.START,
        gamepad.DPAD_UP: CommonAction.UP,
        gamepad.DPAD_DOWN: CommonAction.DOWN,
        gamepad.DPAD_LEFT: CommonAction.LEFT,
        gamepad.DPAD_RIGHT: CommonAction.RIGHT,
    }

    def __init__(self) -> None:
        gamepad.start()

    @property
    def gamepad(self) -> gamepad.Gamepad | None:
        return gamepad.current()

    def snapshot(
        self,
        events_: Iterable[Event],
        keys: windowing.KeyState,
        *,
        include_text: bool = False,
    ) -> InputSnapshot:
        pressed: dict[CommonAction, bool] = {action: False for action in CommonAction}
        released: dict[CommonAction, bool] = {action: False for action in CommonAction}
        keyboard_pressed_keys: set[int] = set()
        shortcuts_pressed: set[KeyboardShortcut] = set()
        text_parts: list[str] = []

        for event in events_:
            if event.type == events.KEYDOWN:
                key = int(event.key)
                keyboard_pressed_keys.add(key)
                self._mark_keyboard_shortcut(shortcuts_pressed, key)
                if include_text and event.unicode:
                    text_parts.append(event.unicode)
                self._mark_keyboard_action(pressed, key)
            elif event.type == events.KEYUP:
                self._mark_keyboard_action(released, int(event.key))
            elif event.type in (events.GAMEPADBUTTONDOWN, events.GAMEPADBUTTONUP):
                action = self._GAMEPAD_ACTION_BUTTONS.get(event.button)
                if action is not None:
                    target = (
                        pressed if event.type == events.GAMEPADBUTTONDOWN else released
                    )
                    target[action] = True

        held = self._compute_held_states(keys)
        actions = {
            action: ActionState(
                pressed=pressed[action],
                released=released[action],
                held=held[action],
            )
            for action in CommonAction
        }
        return InputSnapshot(
            actions=actions,
            analog_vector=self.read_analog_vector(),
            move_vector=read_gamepad_move(self.gamepad),
            text_input=("".join(text_parts) if include_text else ""),
            keyboard_pressed_keys=keyboard_pressed_keys,
            shortcuts_pressed=shortcuts_pressed,
        )

    def read_analog_vector(self, *, deadzone: float = DEADZONE) -> tuple[float, float]:
        pad = self.gamepad
        if pad is None:
            return 0.0, 0.0
        x, y = pad.stick()
        return (0.0 if abs(x) < deadzone else x), (0.0 if abs(y) < deadzone else y)

    def is_confirm_held(self, keys: windowing.KeyState | None = None) -> bool:
        if keys is not None and (keys[K.K_RETURN] or keys[K.K_SPACE]):
            return True
        return self._button_held(gamepad.A)

    def is_select_held(self) -> bool:
        """Return True if gamepad Select/Back is currently held."""
        return self._button_held(gamepad.BACK)

    def _button_held(self, name: str) -> bool:
        pad = self.gamepad
        return pad is not None and pad.button(name)

    def _mark_keyboard_action(self, target: dict[CommonAction, bool], key: int) -> None:
        for action, action_keys in self._KEYBOARD_ACTION_KEYS.items():
            if key in action_keys:
                target[action] = True

    def _mark_keyboard_shortcut(self, target: set[KeyboardShortcut], key: int) -> None:
        for shortcut, shortcut_keys in self._KEYBOARD_SHORTCUT_KEYS.items():
            if key in shortcut_keys:
                target.add(shortcut)

    def _compute_held_states(
        self, keys: windowing.KeyState
    ) -> dict[CommonAction, bool]:
        held: dict[CommonAction, bool] = {action: False for action in CommonAction}
        for action, action_keys in self._KEYBOARD_ACTION_KEYS.items():
            held[action] = any(keys[key] for key in action_keys)
        for name, action in self._GAMEPAD_ACTION_BUTTONS.items():
            if self._button_held(name):
                held[action] = True
        if is_accel_active(keys, self.gamepad):
            held[CommonAction.ACCEL] = True
        return held


def read_gamepad_move(
    pad: gamepad.Gamepad | None, *, deadzone: float = DEADZONE
) -> tuple[float, float]:
    """Left stick, overridden per axis by the D-pad; y down is positive."""
    if pad is None:
        return 0.0, 0.0
    x, y = pad.stick()
    x = 0.0 if abs(x) < deadzone else x
    y = 0.0 if abs(y) < deadzone else y
    if pad.button(gamepad.DPAD_LEFT):
        x = -1.0
    elif pad.button(gamepad.DPAD_RIGHT):
        x = 1.0
    if pad.button(gamepad.DPAD_UP):
        y = -1.0
    elif pad.button(gamepad.DPAD_DOWN):
        y = 1.0
    return x, y


def is_accel_active(keys: windowing.KeyState, pad: gamepad.Gamepad | None) -> bool:
    if keys[K.K_LSHIFT] or keys[K.K_RSHIFT]:
        return True
    if pad is None:
        return False
    return pad.button(gamepad.RIGHT_SHOULDER) or pad.right_trigger() > DEADZONE
