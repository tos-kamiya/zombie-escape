from zombie_escape.engine import keys as K
from zombie_escape.input_utils import InputHelper, KeyboardShortcut


def test_f_and_f11_both_toggle_fullscreen() -> None:
    for key in (K.K_f, K.K_F11):
        found: set[KeyboardShortcut] = set()
        InputHelper._mark_keyboard_shortcut(
            InputHelper.__new__(InputHelper), found, key
        )
        assert found == {KeyboardShortcut.TOGGLE_FULLSCREEN}
