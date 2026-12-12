
from zombie_escape.engine import gfx
from zombie_escape.entities.base import RectSprite
from zombie_escape.entities.carrier_bot import CarrierBot
from zombie_escape.entities.material import Material
from zombie_escape.level_constants import (
    DEFAULT_CELL_SIZE,
    DEFAULT_GRID_COLS,
    DEFAULT_GRID_ROWS,
)
from zombie_escape.models import LevelLayout
from zombie_escape.world_rect import WorldRect


def _make_layout(*, width: int, height: int) -> LevelLayout:
    cols = max(1, width // DEFAULT_CELL_SIZE)
    rows = max(1, height // DEFAULT_CELL_SIZE)
    if cols <= 0:
        cols = DEFAULT_GRID_COLS
    if rows <= 0:
        rows = DEFAULT_GRID_ROWS
    return LevelLayout(
        field_rect=WorldRect(0, 0, width, height),
        grid_cols=cols,
        grid_rows=rows,
        outside_cells=set(),
        walkable_cells=[],
        outer_wall_cells=set(),
        wall_cells=set(),
        steel_beam_cells=set(),
        pitfall_cells=set(),
        car_walkable_cells=set(),
        car_spawn_cells=[],
        fall_spawn_cells=set(),
        spiky_plant_cells=set(),
        puddle_cells=set(),
        bevel_corners={},
        moving_floor_cells={},
    )


class _Blocker(RectSprite):
    """A minimal 1x1 sprite with a collision radius and float position."""

    def __init__(self, *, center: tuple[int, int], collision_radius: float) -> None:
        super().__init__()
        self._image = gfx.Surface((1, 1))
        self.rect = WorldRect(0, 0, 1, 1)
        self.rect.center = center
        self.collision_radius = collision_radius
        self.x = float(self.rect.centerx)
        self.y = float(self.rect.centery)

    @property
    def image(self) -> gfx.Surface:
        return self._image


def test_carrier_bot_loads_only_after_overlap_and_reverses() -> None:
    layout = _make_layout(width=200, height=200)
    bot = CarrierBot(25, 25, axis="x", direction_sign=1, speed=10.0)
    material = Material(55, 25)

    # Not overlapping yet: should just move forward.
    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )
    assert bot.carried_material is None
    assert bot.rect.center == (35, 25)

    # Overlap becomes complete enough after movement, then it should load/reverse.
    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )
    assert bot.carried_material is material
    assert material.carried_by is bot
    assert bot.direction == (-1, 0)
    assert bot.rect.center == (45, 25)


def test_carrier_bot_drops_material_when_blocked_then_reverses() -> None:
    layout = _make_layout(width=100, height=100)
    bot = CarrierBot(95, 25, axis="x", direction_sign=1, speed=10.0)
    material = Material(95, 25)
    bot.carried_material = material
    material.carried_by = bot

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )

    assert bot.carried_material is None
    assert material.carried_by is None
    assert material.rect.center == (75, 25)
    assert bot.direction == (-1, 0)


def test_carrier_bot_moves_with_carried_material() -> None:
    layout = _make_layout(width=200, height=200)
    bot = CarrierBot(25, 25, axis="x", direction_sign=1, speed=10.0)
    material = Material(25, 25)
    bot.carried_material = material
    material.carried_by = bot

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )

    assert bot.rect.center == (35, 25)
    assert material.rect.center == bot.rect.center


def test_carrier_bot_moves_away_after_drop_at_outer_wall() -> None:
    layout = _make_layout(width=100, height=100)
    bot = CarrierBot(95, 25, axis="x", direction_sign=1, speed=10.0)
    material = Material(95, 25)
    bot.carried_material = material
    material.carried_by = bot

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )
    assert bot.direction == (-1, 0)
    assert material.carried_by is None
    assert bot.carried_material is None
    assert material.rect.center == (75, 25)
    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
    )
    assert bot.rect.centerx < 95
    assert bot.carried_material is None


def test_carrier_bot_does_not_repickup_dropped_material_until_separated() -> None:
    layout = _make_layout(width=100, height=100)
    bot = CarrierBot(95, 25, axis="x", direction_sign=1, speed=10.0)
    carried = Material(95, 25)
    bot.carried_material = carried
    carried.carried_by = bot

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[carried],
    )

    assert bot.carried_material is None
    assert carried.carried_by is None
    assert carried.rect.center == (75, 25)
    # Next tick while still close: should not instantly re-pick.
    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[carried],
    )
    assert bot.carried_material is None


def test_carrier_bot_y_axis_drop_selects_y_axis_cells() -> None:
    layout = _make_layout(width=200, height=200)
    bot = CarrierBot(75, 75, axis="y", direction_sign=1, speed=10.0)
    carried = Material(75, 75)
    bot.carried_material = carried
    carried.carried_by = bot

    # Block base drop cell with another grounded material.
    grounded = Material(75, 75)

    # Block backward Y cell so the bot must choose forward Y cell.
    pitfall_cells = {(1, 0)}

    blocker = _Blocker(center=(75, 105), collision_radius=20.0)

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=pitfall_cells,
        materials=[carried, grounded],
        blockers=[blocker],
    )

    assert bot.carried_material is None
    assert carried.carried_by is None
    assert carried.rect.center == (75, 175)


def test_carrier_bot_pushes_overlapping_targets() -> None:
    layout = _make_layout(width=200, height=200)
    bot = CarrierBot(25, 25, axis="x", direction_sign=1, speed=10.0)
    material = Material(150, 150)

    target = _Blocker(center=(35, 25), collision_radius=16.0)

    bot.update(
        [],
        layout=layout,
        cell_size=DEFAULT_CELL_SIZE,
        pitfall_cells=set(),
        materials=[material],
        blockers=[],
        push_targets=[target],
    )

    assert bot.rect.center == (35, 25)
    assert target.rect.centerx > 35
