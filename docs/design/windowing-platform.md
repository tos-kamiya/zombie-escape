# Windowing and Platform

## Window and input

The default desktop backend opens a resizable 800×600 pyglet window. Initial
placement follows the window manager. Maximizing never requests exclusive mouse
input. Pressing `F` (or `F11`) enters fullscreen on the monitor containing the window
center. Pyglet restores the previous window geometry on exit.

`windowing.py` dispatches native events, then screens read the queue in
`engine/events.py`. `pyglet_window.py` translates keyboard and mouse events.
Gamepads use `pyglet.input` through `engine/gamepad.py`.
Focus loss clears held keys and mouse buttons.
A resize or fullscreen transition pauses active gameplay.

## Presentation

Game and menu rendering draw a 400×300 surface from `engine/gfx.py`,
backed by a Pillow image, including the perspective scene and HUD. Pyglet
uploads each frame to a reusable OpenGL texture. Nearest-neighbor scaling
preserves the aspect ratio. The mouse uses the same viewport in reverse,
with coordinates outside the image excluded.

`gfx` follows the pygame drawing API that the code used. Rects, lines,
filled circles and rotation sizes match pygame. Polygon edges, circle
outlines and ellipses are close approximations. Alpha surfaces composite
with Pillow's "over" operator.

## Runtime environment switches

- `ZOMBIE_ESCAPE_HEADLESS=1` runs without opening a window (tests, exports).
  Linux without `DISPLAY` or `WAYLAND_DISPLAY` is treated the same way.
- `ZOMBIE_ESCAPE_VSYNC=0` disables vertical sync. Pyglet enables it by default.
- `ZOMBIE_ESCAPE_BUSY_LOOP=1` uses `Clock.tick_busy_loop()` for frame timing.

## Profiling Mode

- `--profile` enables runtime profiling toggled by `F10`.
- Saves `profile.prof` and top summary text `profile.txt` on stop.
