"""Native pyglet window and OpenGL presentation of the logical game frame."""

from __future__ import annotations

from collections import defaultdict

import pygame
import pyglet

from .screen_constants import SCREEN_HEIGHT, SCREEN_WIDTH


def viewport(width: int, height: int) -> tuple[int, int, int, int]:
    """Letterboxed viewport in window coordinates, measured from bottom left."""
    scale = min(width / SCREEN_WIDTH, height / SCREEN_HEIGHT)
    w, h = max(1, int(SCREEN_WIDTH * scale)), max(1, int(SCREEN_HEIGHT * scale))
    return (width - w) // 2, (height - h) // 2, w, h


def logical_position(x: int, y: int, width: int, height: int) -> tuple[int, int]:
    left, bottom, w, h = viewport(width, height)
    return (int(x) - left) * SCREEN_WIDTH // w, (
        bottom + h - 1 - int(y)
    ) * SCREEN_HEIGHT // h


class PygletWindow:
    """Translate native input into the event format consumed by the screens."""

    def __init__(self, width: int, height: int, *, vsync: bool) -> None:
        pyglet.options["shadow_window"] = False
        from pyglet import gl
        from pyglet.window import Window, key, mouse

        self.keys: defaultdict[int, bool] = defaultdict(bool)
        self.focused = True
        self.inside = False
        self._pointer: tuple[int, int] | None = None
        self._switching_fullscreen = False
        self.position = (-1, -1)
        self.buttons = [False, False, False]
        self._button_ids = {mouse.LEFT: 1, mouse.MIDDLE: 2, mouse.RIGHT: 3}
        self._key_ids = {
            getattr(key, name): getattr(pygame, "K_" + name)
            for name in (
                "UP",
                "DOWN",
                "LEFT",
                "RIGHT",
                "ESCAPE",
                "RETURN",
                "BACKSPACE",
                "LSHIFT",
                "RSHIFT",
                "F10",
            )
        }
        self._key_ids[key.NUM_ENTER] = pygame.K_RETURN
        for digit in range(10):
            self._key_ids[getattr(key, f"NUM_{digit}")] = ord("0") + digit
        self.window = Window(
            width=width,
            height=height,
            caption="Zombie Escape",
            resizable=True,
            vsync=vsync,
            visible=False,
        )
        try:
            self.texture = pyglet.image.Texture.create(
                SCREEN_WIDTH,
                SCREEN_HEIGHT,
                min_filter=gl.GL_NEAREST,
                mag_filter=gl.GL_NEAREST,
            )
            self.window.push_handlers(self)
            self.window.set_visible(True)
        except Exception:
            self.window.close()
            raise

    def close(self) -> None:
        self.window.switch_to()
        self.texture.delete()
        self.window.close()

    def present(self, frame: pygame.Surface) -> None:
        window = self.window
        window.switch_to()
        pixels = pygame.image.tobytes(frame, "RGBA", True)
        source = pyglet.image.ImageData(*frame.get_size(), "RGBA", pixels)
        self.texture.blit_into(source, 0, 0, 0)
        window.clear()
        x, y, w, h = viewport(*window.get_size())
        self.texture.blit(x, y, width=w, height=h)
        window.flip()

    def toggle_fullscreen(self) -> None:
        window = self.window
        self._switching_fullscreen = True
        try:
            if window.fullscreen:
                window.set_fullscreen(False)
            else:
                window.set_fullscreen(True, screen=self._windowed_screen())
        finally:
            self._switching_fullscreen = False
        # Not every platform reports the final size through on_resize.
        self.on_resize(*window.get_size())

    def _windowed_screen(self) -> object:
        """The screen showing most of the window (same rule as arlq)."""
        window = self.window
        screens = window.display.get_screens()
        if pyglet.compat_platform == "darwin" and not pyglet.options.headless:
            # Cocoa's window location uses the current screen's height.
            native_screen = window._nswindow.screen()  # type: ignore[attr-defined]
            return next(
                (
                    screen
                    for screen in screens
                    if native_screen and native_screen.isEqual_(screen.get_nsscreen())  # type: ignore[attr-defined]
                ),
                window.screen,
            )
        location = window.get_location()
        if location is None:
            return window.screen
        x, y = location
        width, height = window.get_framebuffer_size()

        def overlap(screen: object) -> int:
            w = min(x + width, screen.x + screen.width) - max(x, screen.x)  # type: ignore[attr-defined]
            h = min(y + height, screen.y + screen.height) - max(y, screen.y)  # type: ignore[attr-defined]
            return max(0, w) * max(0, h)

        screen = max(screens, key=overlap, default=window.screen)
        return screen if overlap(screen) > 0 else window.screen

    def on_close(self) -> bool:
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        return True

    def on_resize(self, width: int, height: int) -> None:
        # Intermediate sizes while switching are reported once afterwards.
        if self._switching_fullscreen:
            return
        if width > 0 and height > 0:
            if self._pointer is not None:
                self._point(*self._pointer)
            pygame.event.post(
                pygame.event.Event(pygame.WINDOWSIZECHANGED, size=(width, height))
            )

    def on_activate(self) -> None:
        self.focused = True
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSGAINED))

    def on_deactivate(self) -> None:
        self.focused = False
        self.keys.clear()
        self.buttons[:] = [False] * 3
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))

    def on_key_press(self, symbol: int, modifiers: int) -> bool:
        code = self._key_ids.get(symbol, symbol)
        if not self.keys[code]:
            self.keys[code] = True
            text = chr(code) if 32 <= code <= 126 else ""
            pygame.event.post(
                pygame.event.Event(pygame.KEYDOWN, key=code, unicode=text)
            )
        # Escape is handled by the active game screen.
        return True

    def on_key_release(self, symbol: int, modifiers: int) -> None:
        code = self._key_ids.get(symbol, symbol)
        self.keys[code] = False
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=code))

    def _point(self, x: int, y: int) -> None:
        self._pointer = x, y
        self.position = logical_position(x, y, *self.window.get_size())
        px, py = self.position
        self.inside = 0 <= px < SCREEN_WIDTH and 0 <= py < SCREEN_HEIGHT

    def on_mouse_enter(self, x: int, y: int) -> None:
        self._point(x, y)

    def on_mouse_leave(self, x: int, y: int) -> None:
        self.inside = False
        self._pointer = None
        self.buttons[:] = [False] * 3

    def on_mouse_motion(self, x: int, y: int, dx: int, dy: int) -> None:
        self._point(x, y)
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=self.position))

    def on_mouse_drag(
        self, x: int, y: int, dx: int, dy: int, buttons: int, modifiers: int
    ) -> None:
        self.on_mouse_motion(x, y, dx, dy)

    def _button(self, x: int, y: int, button: int, pressed: bool) -> None:
        self._point(x, y)
        number = self._button_ids.get(button)
        if number is None or (pressed and not self.inside):
            return
        self.buttons[number - 1] = pressed
        kind = pygame.MOUSEBUTTONDOWN if pressed else pygame.MOUSEBUTTONUP
        pygame.event.post(pygame.event.Event(kind, button=number, pos=self.position))

    def on_mouse_press(self, x: int, y: int, button: int, modifiers: int) -> None:
        self._button(x, y, button, True)

    def on_mouse_release(self, x: int, y: int, button: int, modifiers: int) -> None:
        self._button(x, y, button, False)

    def on_mouse_scroll(self, x: int, y: int, scroll_x: float, scroll_y: float) -> None:
        self._point(x, y)
        pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=scroll_x, y=scroll_y))
