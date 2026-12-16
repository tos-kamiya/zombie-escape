# Zombie Escape

Zombie Escape is a 3D action game: escape a dark, zombie-infested
factory by finding a car and driving it out of the building.

For detailed game information, controls, stage notes, and settings, see the
[README on GitHub](https://github.com/tos-kamiya/zombie-escape#readme).

<p align="center">
  <a href="https://pypi.org/project/zombie-escape/">
    <img alt="PyPI version" src="https://img.shields.io/pypi/v/zombie-escape" />
  </a>
  <a href="https://www.python.org/">
    <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" />
  </a>
</p>

![](https://github.com/tos-kamiya/zombie-escape/blob/main/imgs/gameplay.png?raw=True)

The city is overrun with zombies. You have no weapons, the power is out, and
your only tool is a flashlight. Evade zombies, break through walls to find a
path, and escape by car. The first stages are:

- Stage 1: Find the Car — find the car and escape.
- Stage 2: Fuel Run — find a fuel can first, then find the car and escape.
- Stage 3: Rescue Buddy — find fuel, pick up your buddy with the car, and escape together.
- Stage 4: Evacuate Survivors — gather survivors in the car and escape before zombies reach them.
- Stage 5: Survive Until Dawn — cars are unusable; survive until sunrise, then leave on foot.

More stages unlock as you clear them, introducing zombie variants, zombie dogs,
robots, materials, fuel stations, and new obstacles.

Features include:

- Fog of war with flashlight pickups that widen your view.
- Destructible inner walls, car durability, and car capacity for rescues.
- Shared numeric seeds so friends can play exactly the same stage.
- Optional assists: footprints, car hints, fast zombies, and steel beams.
- Keyboard, gamepad, and mouse controls; resizable window and fullscreen.

## Installation

Zombie Escape requires Python 3.10 or later. Install it from PyPI with pipx:

```bash
pipx install zombie-escape
```

or with pip in a virtual environment:

```bash
pip install zombie-escape
```

The required pyglet, Pillow, and NumPy dependencies are installed automatically.

Start the game with:

```bash
zombie-escape
```

Optional flags:

- `--seed <number>`: play the stage layout for a given seed.
- `--show-fps`: show an FPS overlay.
- `--debug`: enable debug aids (also implies `--show-fps`).
- `--character GHS` (`-c GHS`): choose gender, hair, and skin with one letter each (default `mbl`).

## Controls

- Move: `W` `A` `S` `D` / arrow keys / gamepad, or hold the left mouse button toward the cursor.
- Enter the car: overlap the player with the car.
- Pause: `P` / Start or `ESC` / Select. Quit from the pause menu.
- Restart: `R` on the Game Over / Clear screen.
- Time acceleration (4x): hold `Shift` or `R1`.
- Window: `[` / `]` to shrink / enlarge, `F` or `F11` to toggle fullscreen.

## Background Music

Both tracks were generated using [ACE Music V1 Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash).

- **Last Light** plays on the title and settings screens.
- **No Way Out** plays during gameplay, both on foot and in a vehicle.

## License

The Zombie Escape game code is released under the MIT License.

The model provider claims no rights in generated outputs, including the bundled background music. See Section 6.2 of the [ACE Music V1 Flash Community License Agreement](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE) for this statement and Section 5 and Exhibit A for restrictions on how outputs may be used.
