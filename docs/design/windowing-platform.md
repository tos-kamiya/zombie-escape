# Windowing and Platform

## Window and input

The default desktop backend opens a resizable 800×600 pyglet window. Initial
placement follows the window manager. Maximizing never requests exclusive mouse
input. Pressing `F` enters fullscreen on the monitor containing the window
center. Pyglet restores the previous window geometry on exit.

`windowing.py` dispatches native events before polling the pygame event queue.
`pyglet_window.py` translates keyboard and mouse events for existing screens.
Gamepads continue to use SDL. Focus loss clears held keys and mouse buttons.
A resize or fullscreen transition pauses active gameplay.

## Presentation

Game and menu rendering still produce a 400×300 pygame surface, including
the perspective scene and HUD. Pyglet uploads each frame to a reusable OpenGL
texture. Nearest-neighbor scaling preserves the aspect ratio. The mouse uses
the same viewport in reverse, with coordinates outside the image excluded.
The native path does not open a second SDL display window.

## Runtime environment switches

- `ZOMBIE_ESCAPE_WINDOW_BACKEND=pygame` selects the previous SDL window path.
  It is also used for the SDL dummy driver or if pyglet fails to open.
- `ZOMBIE_ESCAPE_VSYNC=0` disables vertical sync. Pyglet enables it by default.
- `ZOMBIE_ESCAPE_BUSY_LOOP=1` uses `Clock.tick_busy_loop()` for frame timing.

## Profiling Mode

- `--profile` enables runtime profiling toggled by `F10`.
- Saves `profile.prof` and top summary text `profile.txt` on stop.
