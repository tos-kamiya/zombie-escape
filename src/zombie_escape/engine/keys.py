"""Key codes: the values of :mod:`pyglet.window.key` (X11 keysyms).

Defined here so that headless code and tests need no window system.
"""

K_BACKSPACE = 0xFF08
K_RETURN = 0xFF0D
K_ESCAPE = 0xFF1B
K_SPACE = 0x020
K_LEFT = 0xFF51
K_UP = 0xFF52
K_RIGHT = 0xFF53
K_DOWN = 0xFF54
K_LSHIFT = 0xFFE1
K_RSHIFT = 0xFFE2
K_F10 = 0xFFC7
K_F11 = 0xFFC8
K_LEFTBRACKET = 0x05B
K_RIGHTBRACKET = 0x05D
K_a = 0x061
K_d = 0x064
K_f = 0x066
K_m = 0x06D
K_o = 0x06F
K_p = 0x070
K_r = 0x072
K_s = 0x073
K_w = 0x077
K_0 = 0x030
K_9 = 0x039
# Keypad keys are reported as their main-keyboard counterparts.
K_NUM_ENTER = 0xFF8D
K_NUM_0 = 0xFFB0
K_NUM_9 = 0xFFB9


def normalize(symbol: int) -> int:
    """Fold keypad Enter and digits into the main-keyboard codes."""
    if symbol == K_NUM_ENTER:
        return K_RETURN
    if K_NUM_0 <= symbol <= K_NUM_9:
        return K_0 + symbol - K_NUM_0
    return symbol
