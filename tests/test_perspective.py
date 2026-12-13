import math

import pytest

from zombie_escape.engine import gfx
from zombie_escape.engine.rect import Rect
from zombie_escape.render.perspective import (
    GroundCamera,
    ground_offset,
    perspective,
    raised,
)


def test_camera_keeps_target_centered_at_map_boundary() -> None:
    camera = GroundCamera((4, 9), (480, 510))
    assert camera.apply_rect(Rect(0, 0, 8, 18)).center == (240, 255)


@pytest.mark.parametrize("cursor", [(0, 0), (399, 299), (200, 150), (120, 80)])
def test_mouse_ray_matches_floor_sample(cursor: tuple[int, int]) -> None:
    view = perspective((400, 300))
    cx, cy = view.floor.get_rect().center
    dx, dy = ground_offset(cursor[0] - 200, cursor[1] - 150)
    view.floor.fill("black")
    view.floor.set_at((round(cx + dx), round(cy + dy)), "red")
    screen = gfx.Surface((400, 300))
    view.present(screen)
    assert screen.get_at(cursor) == (255, 0, 0, 255)


def test_wall_roofs_meet_and_rise_toward_top_of_view() -> None:
    base = Rect(130, 180, 50, 50)
    center = (200, 250)
    roof = raised(base, 24, center)
    assert roof.right == raised(base.move(50, 0), 24, center).left
    assert roof.top < base.top
    assert roof.width > base.width
    assert raised(base, 0, center) == base


def test_near_ground_appears_larger() -> None:
    assert math.dist(ground_offset(0, 100), ground_offset(50, 100)) < math.dist(
        ground_offset(0, -100), ground_offset(50, -100)
    )


@pytest.mark.parametrize("appearance", ["default", "disabled"])
@pytest.mark.parametrize("ratio", [1.0, 0.6, 0.59, 0.3, 0.29])
def test_compact_car_preserves_paint_and_heading(appearance: str, ratio: float) -> None:
    from zombie_escape.entities.car import Car
    from zombie_escape.render.perspective import draw_object
    from zombie_escape.render_assets import resolve_car_color

    car = Car(40, 40, appearance=appearance)
    car.max_health = 100
    car.health = round(100 * ratio)
    paint = resolve_car_color(health_ratio=ratio, appearance=appearance)
    floor = gfx.Surface((80, 80))
    for dy, lamp in ((1, (255, 252, 214)), (-1, (255, 49, 39))):
        floor.fill("black")
        car.update_facing_from_input(0, dy)
        draw_object(floor, car, car.rect, 0)
        assert floor.get_at((40, 22))[:3] == paint
        assert floor.get_at((45, 44))[:3] == lamp


def test_rubble_has_uneven_height_and_sinks_with_damage() -> None:
    from zombie_escape.colors import get_environment_palette
    from zombie_escape.entities.walls import RubbleWall
    from zombie_escape.render.perspective import draw_object

    wall = RubbleWall(50, 50, 48, 48, health=10, palette=get_environment_palette(None))
    floor = gfx.Surface((148, 148), gfx.SRCALPHA)
    draw_object(floor, wall, wall.rect, 0)
    left = floor.subsurface((50, 0, 24, 98)).get_bounding_rect()
    right = floor.subsurface((74, 0, 24, 98)).get_bounding_rect()
    assert left.top < right.top < wall.rect.top

    floor.fill((0, 0, 0, 0))
    wall._take_damage(amount=8)
    draw_object(floor, wall, wall.rect, 0)
    assert left.top < floor.get_bounding_rect().top < wall.rect.top
    assert floor.get_bounding_rect().contains(wall.rect)


@pytest.mark.parametrize("kind", ["tracker", "wall_hugging", "lineformer", "solitary"])
def test_variant_walks_only_when_moving(kind: str) -> None:
    from zombie_escape.entities.zombie import Zombie
    from zombie_escape.entities_constants import ZombieKind
    from zombie_escape.render.perspective import draw_object

    zombie = Zombie(50, 60, kind=ZombieKind(kind))
    floor = gfx.Surface((100, 100))

    def frame(ms: int) -> bytes:
        floor.fill("black")
        draw_object(floor, zombie, zombie.rect, ms)
        return floor.image.tobytes()

    assert frame(0) == frame(196)
    zombie.last_move_dx = 1.0
    assert frame(0) != frame(196)
    assert frame(196) != frame(589)


@pytest.mark.parametrize("variant", ["normal", "nimble", "tracker"])
def test_dog_walk_windup_and_charge(variant: str) -> None:
    from zombie_escape.entities.zombie_dog import (
        ZombieDog,
        ZombieDogMode,
        ZombieDogVariant,
    )
    from zombie_escape.render.perspective import draw_object

    dog = ZombieDog(50, 60, variant=ZombieDogVariant(variant))
    floor = gfx.Surface((100, 100), gfx.SRCALPHA)

    def frame(ms: int) -> bytes:
        floor.fill((0, 0, 0, 0))
        draw_object(floor, dog, dog.rect, ms)
        return floor.image.tobytes()

    assert frame(0) == frame(150)
    standing = floor.get_bounding_rect()
    dog.last_move_dx = 1
    assert frame(0) != frame(150)
    if dog.variant == ZombieDogVariant.TRACKER:
        searching = frame(100)
        dog.tracker_target_pos = (100, 60)
        assert frame(100) != searching
        assert floor.get_bounding_rect().top < standing.top
        dog.tracker_target_pos = None
        assert frame(100) == searching
    dog.mode = ZombieDogMode.CHARGE
    dog.charge_windup_frames_remaining = 2
    assert frame(0) == frame(150)
    assert floor.get_bounding_rect().top > standing.top
    dog.charge_windup_frames_remaining = 0
    assert frame(0) != frame(100)
    assert floor.get_bounding_rect().width > standing.width


def test_patrol_deck_preserves_indicator_modes() -> None:
    from zombie_escape.entities.patrol_bot import PatrolBot
    from zombie_escape.render.perspective import draw_object

    bot = PatrolBot(50, 60)
    floor = gfx.Surface((100, 100), gfx.SRCALPHA)
    frames = set()
    for mode in ("auto", "player", "waiting"):
        bot._set_indicator_mode(mode)
        floor.fill((0, 0, 0, 0))
        draw_object(floor, bot, bot.rect, 0)
        assert floor.get_bounding_rect().top < bot.rect.top
        frames.add(floor.image.tobytes())
    assert len(frames) == 3


@pytest.mark.parametrize("axis", ["x", "y"])
def test_carrier_renders_load_once_and_shows_direction(axis: str) -> None:
    from zombie_escape.entities.carrier_bot import CarrierBot
    from zombie_escape.entities.material import Material
    from zombie_escape.render.perspective import draw_object

    bot = CarrierBot(50, 60, axis=axis)
    cargo = Material(50, 60)
    floor = gfx.Surface((100, 100), gfx.SRCALPHA)
    draw_object(floor, bot, bot.rect, 0)
    empty = floor.get_bounding_rect()
    bot.carried_material = cargo
    cargo.carried_by = bot
    floor.fill((0, 0, 0, 0))
    draw_object(floor, cargo, cargo.rect, 0)
    assert not floor.get_bounding_rect()
    draw_object(floor, bot, bot.rect, 0)
    assert floor.get_bounding_rect().top < empty.top
    loaded = floor.image.tobytes()
    bot._reverse_direction()
    floor.fill((0, 0, 0, 0))
    draw_object(floor, bot, bot.rect, 0)
    assert loaded != floor.image.tobytes()


def test_ground_material_projects_plates_above_footprint() -> None:
    from zombie_escape.entities.material import Material
    from zombie_escape.render.perspective import draw_object

    cargo = Material(80, 80, size=40)
    floor = gfx.Surface((160, 160), gfx.SRCALPHA)
    draw_object(floor, cargo, cargo.rect, 0)
    bounds = floor.get_bounding_rect()
    assert bounds.top < cargo.rect.top
    assert bounds.bottom <= cargo.rect.bottom
    # A vertical slice between the straps crosses four separate plate edges.
    column = [floor.get_at((80, y)) for y in range(cargo.rect.centery, bounds.bottom)]
    assert column.count(column[-1]) == 4


def test_plant_projects_above_pot_and_reuses_image() -> None:
    from zombie_escape.entities.spiky_plant import SpikyPlant
    from zombie_escape.render.perspective import draw_object
    from zombie_escape.render.plant import plant_model

    plant = SpikyPlant(50, 60)
    floor = gfx.Surface((100, 100), gfx.SRCALPHA)
    draw_object(floor, plant, plant.rect, 0)
    assert floor.get_bounding_rect().top < plant.rect.top
    hits = plant_model.cache_info().hits
    draw_object(floor, plant, plant.rect, 120)
    assert plant_model.cache_info().hits == hits + 1


@pytest.mark.parametrize("kind", ["normal", "dog"])
def test_trapped_pose_reuses_geometry_during_jitter(kind: str) -> None:
    from zombie_escape.entities.zombie import TrappedZombie
    from zombie_escape.entities_constants import ZombieKind
    from zombie_escape.render.perspective import draw_object
    from zombie_escape.render.plant import trapped_model

    actor = TrappedZombie(50, 60, ZombieKind(kind), 100, 100, 0, 6, 6, 500)
    floor = gfx.Surface((100, 100), gfx.SRCALPHA)
    draw_object(floor, actor, actor.rect, 0)
    bounds = floor.get_bounding_rect()
    assert bounds.top < actor.rect.top
    hits = trapped_model.cache_info().hits
    floor.fill((0, 0, 0, 0))
    draw_object(floor, actor, actor.rect.move(-1, 1), 120)
    assert trapped_model.cache_info().hits == hits + 1
    assert floor.get_bounding_rect() == bounds.move(-1, 1)
    actor.carbonize()
    floor.fill((0, 0, 0, 0))
    draw_object(floor, actor, actor.rect, 240)
    assert floor.get_bounding_rect() == bounds
    rgb = floor.image.convert("RGB").tobytes()
    assert rgb[0::3] == rgb[1::3] == rgb[2::3]


@pytest.mark.parametrize("x", [55, 200, 345])
def test_fuel_station_projects_above_contact_point(x: int) -> None:
    from zombie_escape.entities import FuelStation
    from zombie_escape.render.perspective import draw_object

    station = FuelStation(40, 40)
    original = station.rect.copy()
    base = original.move(x - 40, 110)
    floor = gfx.Surface((400, 300), gfx.SRCALPHA)
    draw_object(floor, station, base, 0)
    bounds = floor.get_bounding_rect()
    assert bounds.top < base.top
    assert bounds.collidepoint(base.center)
    assert bounds.bottom <= base.bottom
    assert station.rect == original


def test_steel_beam_has_open_h_section_and_darkens_with_damage() -> None:
    from zombie_escape.colors import get_environment_palette
    from zombie_escape.entities.walls import SteelBeam
    from zombie_escape.render.perspective import draw_object

    beam = SteelBeam(75, 75, 50, health=100, palette=get_environment_palette(None))
    base = beam.rect.copy()
    floor = gfx.Surface((200, 200), gfx.SRCALPHA)
    draw_object(floor, beam, base, 0)
    bounds = floor.get_bounding_rect()
    assert bounds.top < base.top

    def opaque_runs(y: int) -> list[tuple[int, int]]:
        runs: list[tuple[int, int]] = []
        for x in range(floor.get_width()):
            if floor.get_at((x, y))[3] == 255:
                if runs and runs[-1][1] == x - 1:
                    runs[-1] = (runs[-1][0], x)
                else:
                    runs.append((x, x))
        return runs

    # The two flanges stand apart above the recessed central web.
    top_runs = opaque_runs(bounds.top + 2)
    assert len(top_runs) == 2
    gap = (top_runs[0][1] + top_runs[1][0]) // 2
    assert floor.get_at((gap, bounds.top + 14))[3] == 255
    original = gfx.transform.average_color(floor)
    beam._take_damage(amount=80)
    floor.fill((0, 0, 0, 0))
    draw_object(floor, beam, base, 0)
    assert floor.get_bounding_rect() == bounds
    assert gfx.transform.average_color(floor)[2] < original[2]
    assert beam.rect == base


@pytest.mark.parametrize("facing", [0, 4, 8, 16, 24])
def test_line_follower_matches_walking_head_and_reuses_pose(facing: int) -> None:
    from zombie_escape.entities.zombie import Zombie
    from zombie_escape.entities_constants import ZombieKind
    from zombie_escape.render.figure import LineFollower
    from zombie_escape.render.perspective import _follower_frame, draw_object

    head = Zombie(60, 60, kind=ZombieKind.LINEFORMER)
    head.facing_bin = facing
    head.last_move_dx = 1
    follower = LineFollower(facing)
    floor = gfx.Surface((120, 120), gfx.SRCALPHA)

    def frame(actor: Zombie | LineFollower, elapsed: int) -> bytes:
        floor.fill((0, 0, 0, 0))
        draw_object(floor, actor, head.rect, elapsed)
        return floor.image.tobytes()

    pose = frame(follower, 196)
    hits = _follower_frame.cache_info().hits
    assert frame(follower, 197) == pose
    assert _follower_frame.cache_info().hits == hits + 1
    assert pose == frame(head, 196)
    assert frame(follower, 0) != pose


def test_slab_texture_skips_outdoor_ground_and_pitfalls() -> None:
    from zombie_escape.render.perspective import light_floor

    size = 50
    view = perspective((400, 300))
    floor = view.floor
    camera = GroundCamera((size * 4, size * 4), floor.get_size())
    floor.fill((40, 120, 40))
    # Building floor covers cells x >= 4; cell (5, 3) is outside, (6, 3) a pit.
    slab_area = camera.apply_rect(Rect(4 * size, 0, 20 * size, 20 * size))
    before = floor.copy()
    light_floor(
        view,
        camera,
        size,
        None,
        bare_cells={(5, 3), (6, 3)},
        slab_area=slab_area,
    )
    light = view.light

    def rivet_changed(cell_x: int, cell_y: int) -> bool:
        # Rivets sit 4 px in from each corner of every slab.
        r = camera.apply_rect(Rect(cell_x * size + 4, cell_y * size + 4, 1, 1))
        lit = [
            before.get_at(r.topleft)[i] * light.get_at(r.topleft)[i] // 255
            for i in range(3)
        ]
        return any(abs(floor.get_at(r.topleft)[i] - lit[i]) > 2 for i in range(3))

    assert rivet_changed(4, 3)  # building floor keeps its slab rivets
    assert not rivet_changed(2, 3)  # beyond the building
    assert not rivet_changed(5, 3)  # outdoor cell inside the field
    assert not rivet_changed(6, 3)  # pitfall


def test_light_floor_respects_visible_rect() -> None:
    from zombie_escape.render.perspective import light_floor

    size = 50
    view = perspective((400, 300))
    floor = view.floor
    camera = GroundCamera((size * 4, size * 4), floor.get_size())
    floor.fill((120, 120, 120))
    before = floor.copy()
    visible = Rect(120, 160, 180, 180)
    light_floor(view, camera, size, None, visible_rect=visible)
    assert floor.get_at((10, 10)) == before.get_at((10, 10))
    assert floor.get_at(visible.center) != before.get_at(visible.center)


def test_figure_lod_reduces_polygons_while_preserving_silhouette(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from zombie_escape.entities import Survivor, Zombie, ZombieDog
    from zombie_escape.entities.zombie_dog import ZombieDogVariant
    from zombie_escape.entities_constants import ZombieKind
    from zombie_escape.render.perspective import draw_object

    counts: list[int] = []
    orig_filled = gfx.draw.filled_polygons

    def counting_filled(surface: gfx.Surface, faces: list[tuple[object, list[tuple[int, int]]]]) -> None:
        face_list = list(faces)
        counts.append(len(face_list))
        orig_filled(surface, face_list)

    monkeypatch.setattr(gfx.draw, "filled_polygons", counting_filled)

    survivor = Survivor(50, 50, character="fym")
    wall_hugger = Zombie(50, 50, kind=ZombieKind.WALL_HUGGER)
    wall_hugger.wall_hug_side = 1.0
    wall_hugger.wall_hug_last_side_has_wall = True
    dog = ZombieDog(50, 50, variant=ZombieDogVariant.TRACKER)

    for actor in (survivor, wall_hugger, dog):
        counts.clear()
        for lod in (0, 1, 2):
            floor = gfx.Surface((100, 100), gfx.SRCALPHA)
            draw_object(floor, actor, actor.rect, 200, lod=lod)
            assert floor.get_bounding_rect()
        assert counts[0] > counts[1] > counts[2] > 0


def test_outside_ground_is_grass_unless_backdrop_is_white() -> None:
    from zombie_escape.render.world_tiles import fill_outside_ground

    camera = GroundCamera((25, 25), (100, 100))
    surface = gfx.Surface((100, 100))
    fill_outside_ground(surface, camera.apply_rect, 50, (32, 60, 40))
    colors = {surface.get_at((x, y))[:3] for x in range(50) for y in range(50)}
    assert len(colors) > 20
    # The texture tiles on the world grid.
    origin = camera.apply_rect(Rect(0, 0, 1, 1)).topleft
    assert surface.get_at((origin[0] + 3, origin[1] + 7)) == surface.get_at(
        (origin[0] + 53, origin[1] + 57)
    )
    fill_outside_ground(surface, camera.apply_rect, 50, (255, 255, 255))
    assert {surface.get_at((x, 10))[:3] for x in range(100)} == {(255, 255, 255)}
