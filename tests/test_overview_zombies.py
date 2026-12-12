from zombie_escape.engine import gfx
from zombie_escape.entities.zombie import TrappedZombie
from zombie_escape.entities_constants import ZombieKind
from zombie_escape.entity_group import EntityGroup
from zombie_escape.overview import _draw_overview_zombies
from zombie_escape.render_constants import (
    TRAPPED_ZOMBIE_OVERVIEW_COLOR,
    build_render_assets,
)


def test_overview_draws_trapped_zombie_at_its_position() -> None:
    trapped = TrappedZombie(
        x=50,
        y=50,
        kind=ZombieKind.NORMAL,
        health=10,
        max_health=10,
        facing_bin=0,
        radius=5,
        collision_radius=5.0,
        decay_duration_frames=100,
    )
    group = EntityGroup([trapped])  # alive() requires group membership
    surface = gfx.Surface((100, 100))
    surface.fill((0, 0, 0))

    _draw_overview_zombies(
        surface, assets=build_render_assets(32), zombies=list(group)
    )

    assert tuple(surface.get_at((50, 50)))[:3] == TRAPPED_ZOMBIE_OVERVIEW_COLOR
