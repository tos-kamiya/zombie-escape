from __future__ import annotations

import math
from types import MappingProxyType
from typing import TYPE_CHECKING, Collection, Mapping, Sequence

import pygame
from pygame import surface

from .colors import (
    BLACK,
    BLUE,
    FOOTPRINT_COLOR,
    LIGHT_GRAY,
    RED,
    WHITE,
    YELLOW,
    get_environment_palette,
)
from .engine.rect import Rect
from .entities import (
    Car,
    CarrierBot,
    EmptyFuelCan,
    Flashlight,
    FuelCan,
    FuelStation,
    Material,
    PatrolBot,
    Player,
    Shoes,
    SpikyPlant,
    SteelBeam,
    Survivor,
    TrappedZombie,
    Wall,
    Zombie,
    ZombieDog,
)
from .entities.base import RectSprite
from .entities_constants import PATROL_BOT_COLLISION_RADIUS
from .entity_group import EntityGroup
from .models import Footprint, GameData
from .render.hud import _draw_status_bar, _get_fog_scale
from .render.perspective import flashlight_beam, ground_offset
from .render.puddle import get_puddle_wave_color
from .render_assets import RenderAssets, resolve_steel_beam_colors, resolve_wall_colors
from .render_constants import (
    FIRE_FLOOR_FLAME_COLORS,
    LINEFORMER_MARKER_OVERVIEW_COLOR,
    MOVING_FLOOR_OVERVIEW_COLOR,
    TRAPPED_ZOMBIE_OVERVIEW_COLOR,
    WORLD_VIEW_SCALE,
)

if TYPE_CHECKING:  # pragma: no cover - typing-only imports
    from .gameplay.lineformer_trains import LineformerTrainManager

_EMPTY_CELL_MAPPING: Mapping[tuple[int, int], object] = MappingProxyType({})



def _unit_vector(degrees: float) -> tuple[float, float]:
    radians = math.radians(degrees)
    return math.cos(radians), math.sin(radians)

def compute_floor_cells(
    *,
    cols: int,
    rows: int,
    wall_cells: set[tuple[int, int]],
    outer_wall_cells: set[tuple[int, int]],
    pitfall_cells: set[tuple[int, int]],
) -> set[tuple[int, int]]:
    """Return floor cells for the minimap base pass."""
    # The layout wall sets are updated when walls are destroyed, so removing
    # those cells here makes the minimap treat destroyed walls as floor.
    blocked = wall_cells | outer_wall_cells | pitfall_cells
    return {(x, y) for y in range(rows) for x in range(cols) if (x, y) not in blocked}


def _draw_spiky_plant_spike_mark(
    surface: surface.Surface,
    center: tuple[int, int],
    radius: int,
) -> None:
    body_fill_color = (64, 132, 64)
    body_outline_color = (90, 180, 90)
    spike_color = (90, 180, 90)
    body_radius = max(2, radius - 2)
    pygame.draw.circle(surface, body_fill_color, center, body_radius)
    pygame.draw.circle(surface, body_outline_color, center, body_radius, width=1)
    inner = max(1, radius - 2)
    outer = max(inner + 1, radius + 1)
    for i in range(8):
        angle = i * (360 / 8)
        direction = _unit_vector(angle)
        start = (
            int(center[0] + direction[0] * inner),
            int(center[1] + direction[1] * inner),
        )
        end = (
            int(center[0] + direction[0] * outer),
            int(center[1] + direction[1] * outer),
        )
        pygame.draw.line(surface, spike_color, start, end, width=2)


def _draw_overview_floor_layers(
    surface: surface.Surface,
    *,
    cell_size: int,
    floor_cells: set[tuple[int, int]],
    floor_color: tuple[int, int, int],
    fall_floor: tuple[int, int, int],
    fall_spawn_cells: Collection[tuple[int, int]] = (),
    moving_floor_cells: Mapping[tuple[int, int], object] = _EMPTY_CELL_MAPPING,
    fire_floor_cells: Collection[tuple[int, int]] = (),
    puddle_cells: Collection[tuple[int, int]] = (),
    zombie_contaminated_cells: Collection[tuple[int, int]] = (),
) -> None:
    if cell_size <= 0:
        return

    def _cell_rect(x: int, y: int) -> Rect:
        return Rect(x * cell_size, y * cell_size, cell_size, cell_size)

    for x, y in floor_cells:
        pygame.draw.rect(surface, floor_color, _cell_rect(x, y))
    if fall_spawn_cells:
        for x, y in fall_spawn_cells:
            pygame.draw.rect(surface, fall_floor, _cell_rect(x, y))
    if moving_floor_cells:
        for x, y in moving_floor_cells.keys():
            pygame.draw.rect(surface, MOVING_FLOOR_OVERVIEW_COLOR, _cell_rect(x, y))
    if fire_floor_cells:
        fire_diamond = tuple(
            max(0, int(channel * 0.35)) for channel in FIRE_FLOOR_FLAME_COLORS[0]
        )
        for x, y in fire_floor_cells:
            cell_rect = _cell_rect(x, y)
            inset = max(1, int(cell_size * 0.22))
            cx = cell_rect.centerx
            cy = cell_rect.centery
            diamond = [
                (cx, cell_rect.top + inset),
                (cell_rect.right - inset, cy),
                (cx, cell_rect.bottom - inset),
                (cell_rect.left + inset, cy),
            ]
            pygame.draw.polygon(surface, fire_diamond, diamond)
    if puddle_cells:
        puddle_color = get_puddle_wave_color(alpha=120)
        radius = max(1, int(cell_size * 0.28))
        for x, y in puddle_cells:
            cell_rect = _cell_rect(x, y)
            pygame.draw.circle(surface, puddle_color, cell_rect.center, radius, width=1)
    if zombie_contaminated_cells:
        for x, y in zombie_contaminated_cells:
            inset = max(1, int(cell_size * 0.05))
            cell_rect = _cell_rect(x, y)
            pygame.draw.rect(
                surface,
                RED,
                Rect(
                    cell_rect.x + inset,
                    cell_rect.y + inset,
                    max(1, cell_size - inset * 2),
                    max(1, cell_size - inset * 2),
                ),
                width=1,
            )


def _draw_overview_walls(
    surface: surface.Surface,
    *,
    wall_group: EntityGroup,
    floor_color: tuple[int, int, int],
    palette: object,
) -> None:
    def _fade_to_floor(
        color: tuple[int, int, int], health_ratio: float
    ) -> tuple[int, int, int]:
        ratio = max(0.0, min(1.0, health_ratio))
        return (
            int(floor_color[0] + (color[0] - floor_color[0]) * ratio),
            int(floor_color[1] + (color[1] - floor_color[1]) * ratio),
            int(floor_color[2] + (color[2] - floor_color[2]) * ratio),
        )

    for wall in wall_group:
        if wall.max_health > 0:
            health_ratio = max(0.0, min(1.0, wall.health / wall.max_health))
        else:
            health_ratio = 0.0
        if isinstance(wall, Wall):
            if health_ratio <= 0.0:
                pygame.draw.rect(surface, floor_color, wall.rect)
            else:
                fill_color, _ = resolve_wall_colors(
                    health_ratio=health_ratio,
                    palette_category=wall.palette_category,
                    palette=palette,
                )
                pygame.draw.rect(
                    surface,
                    _fade_to_floor(fill_color, health_ratio),
                    wall.rect,
                )
        elif isinstance(wall, SteelBeam):
            if health_ratio <= 0.0:
                pygame.draw.rect(surface, floor_color, wall.rect)
            else:
                fill_color, _ = resolve_steel_beam_colors(
                    health_ratio=health_ratio,
                    palette=palette,
                )
                pygame.draw.rect(
                    surface,
                    _fade_to_floor(fill_color, health_ratio),
                    wall.rect,
                )


def _draw_overview_footprints(
    surface: surface.Surface,
    *,
    assets: RenderAssets,
    footprints: list[Footprint],
    now_ms: int,
) -> None:
    for fp in footprints:
        if not fp.visible:
            continue
        age = now_ms - fp.time
        fade = 1 - (age / assets.footprint_lifetime_ms)
        fade = max(assets.footprint_min_fade, fade)
        color = tuple(max(0, min(255, int(c * fade))) for c in FOOTPRINT_COLOR)
        pygame.draw.circle(
            surface,
            color,
            (int(fp.pos[0]), int(fp.pos[1])),
            assets.footprint_overview_radius,
        )


def _draw_overview_items(
    surface: surface.Surface,
    *,
    fuel: FuelCan | None,
    empty_fuel_can: EmptyFuelCan | None,
    fuel_station: FuelStation | None,
    flashlights: Sequence[Flashlight] = (),
    shoes: Sequence[Shoes] = (),
    materials: Sequence[Material] = (),
) -> None:
    if fuel and fuel.alive():
        pygame.draw.rect(surface, YELLOW, fuel.rect, border_radius=3)
        pygame.draw.rect(surface, BLACK, fuel.rect, width=2, border_radius=3)
    if empty_fuel_can and empty_fuel_can.alive():
        pygame.draw.rect(surface, LIGHT_GRAY, empty_fuel_can.rect, border_radius=3)
        pygame.draw.rect(surface, BLACK, empty_fuel_can.rect, width=2, border_radius=3)
    if fuel_station and fuel_station.alive():
        pygame.draw.rect(surface, YELLOW, fuel_station.rect, border_radius=2)
        pygame.draw.rect(surface, BLACK, fuel_station.rect, width=2, border_radius=2)
    if flashlights:
        for flashlight in flashlights:
            if flashlight.alive():
                pygame.draw.rect(surface, YELLOW, flashlight.rect, border_radius=2)
                pygame.draw.rect(
                    surface, BLACK, flashlight.rect, width=2, border_radius=2
                )
    if shoes:
        for item in shoes:
            if item.alive():
                surface.blit(item.image, item.rect)
    if materials:
        for material in materials:
            if not material.alive() or material.carried_by is not None:
                continue
            surface.blit(material.image, material.rect)


def _draw_overview_humanoids(
    surface: surface.Surface,
    *,
    assets: RenderAssets,
    player: Player | None,
    survivors: Sequence[Survivor] = (),
    buddies: Sequence[Survivor] = (),
    car: Car | None = None,
    waiting_cars: Sequence[Car] = (),
    patrol_bots: Sequence[PatrolBot] = (),
    carrier_bots: Sequence[CarrierBot] = (),
    spiky_plants: Sequence[SpikyPlant] = (),
) -> None:
    if survivors:
        for survivor in survivors:
            if survivor.alive():
                pygame.draw.circle(
                    surface,
                    (220, 220, 255),
                    survivor.rect.center,
                    assets.player_radius * 2,
                )
    if player:
        pygame.draw.circle(surface, BLUE, player.rect.center, assets.player_radius * 2)
    if buddies:
        buddy_color = (0, 200, 70)
        for buddy in buddies:
            if buddy.alive() and not buddy.rescued:
                pygame.draw.circle(
                    surface, buddy_color, buddy.rect.center, assets.player_radius * 2
                )
    drawn_cars: list[Car] = []
    if car and car.alive():
        car_rect = car.image.get_rect(center=car.rect.center)
        surface.blit(car.image, car_rect)
        drawn_cars.append(car)
    if waiting_cars:
        for parked in waiting_cars:
            if not parked.alive() or parked in drawn_cars:
                continue
            parked_rect = parked.image.get_rect(center=parked.rect.center)
            surface.blit(parked.image, parked_rect)
    if patrol_bots:
        for bot in patrol_bots:
            if bot.alive():
                pygame.draw.circle(
                    surface,
                    (90, 45, 120),
                    bot.rect.center,
                    int(PATROL_BOT_COLLISION_RADIUS),
                )
    if carrier_bots:
        for bot in carrier_bots:
            if not bot.alive():
                continue
            half = max(2, int(getattr(bot, "collision_radius", 5)))
            center_x, center_y = bot.rect.center
            bot_rect = Rect(
                center_x - half,
                center_y - half,
                half * 2,
                half * 2,
            )
            pygame.draw.rect(surface, (90, 45, 120), bot_rect)
    if spiky_plants:
        for hp in spiky_plants:
            if hp.alive():
                _draw_spiky_plant_spike_mark(
                    surface,
                    hp.rect.center,
                    max(2, int(hp.radius)),
                )


def _draw_overview_zombies(
    surface: surface.Surface,
    *,
    assets: RenderAssets,
    zombies: Sequence[RectSprite] = (),
    lineformer_trains: "LineformerTrainManager | None" = None,
) -> None:
    if not zombies:
        return
    zombie_color = (200, 80, 80)
    zombie_radius = max(2, int(assets.player_radius * 1.2))
    for zombie in zombies:
        if not zombie.alive():
            continue
        if isinstance(zombie, (Zombie, ZombieDog)):
            pygame.draw.circle(
                surface,
                zombie_color,
                zombie.rect.center,
                zombie_radius,
            )
        elif isinstance(zombie, TrappedZombie):
            pygame.draw.circle(
                surface,
                TRAPPED_ZOMBIE_OVERVIEW_COLOR,
    WORLD_VIEW_SCALE,
                zombie.rect.center,
                zombie_radius,
            )
    if lineformer_trains is not None:
        marker_radius = max(1, zombie_radius - 1)
        marker_draw_data = lineformer_trains.iter_marker_draw_data(zombies)
        for marker_x, marker_y, _ in marker_draw_data:
            pygame.draw.circle(
                surface,
                LINEFORMER_MARKER_OVERVIEW_COLOR,
                (int(marker_x), int(marker_y)),
                marker_radius,
            )


def draw_level_overview(
    assets: RenderAssets,
    surface: surface.Surface,
    wall_group: EntityGroup,
    floor_cells: set[tuple[int, int]],
    player: Player | None,
    car: Car | None,
    waiting_cars: Sequence[Car] = (),
    footprints: Sequence[Footprint] = (),
    *,
    now_ms: int,
    fuel: FuelCan | None = None,
    empty_fuel_can: EmptyFuelCan | None = None,
    fuel_station: FuelStation | None = None,
    flashlights: Sequence[Flashlight] = (),
    shoes: Sequence[Shoes] = (),
    materials: Sequence[Material] = (),
    buddies: Sequence[Survivor] = (),
    survivors: Sequence[Survivor] = (),
    patrol_bots: Sequence[PatrolBot] = (),
    carrier_bots: Sequence[CarrierBot] = (),
    spiky_plants: Sequence[SpikyPlant] = (),
    zombies: Sequence[RectSprite] = (),
    lineformer_trains: "LineformerTrainManager | None" = None,
    fall_spawn_cells: Collection[tuple[int, int]] = (),
    moving_floor_cells: Mapping[tuple[int, int], object] = _EMPTY_CELL_MAPPING,
    fire_floor_cells: Collection[tuple[int, int]] = (),
    puddle_cells: Collection[tuple[int, int]] = (),
    zombie_contaminated_cells: Collection[tuple[int, int]] = (),
    palette_key: str | None = None,
) -> None:
    palette = get_environment_palette(palette_key)
    base_floor = palette.floor_primary
    dark_floor = tuple(max(0, int(channel * 0.35)) for channel in base_floor)
    floor_color = tuple(max(0, int(channel * 0.65)) for channel in base_floor)
    fall_floor = tuple(
        max(0, int(channel * 0.55)) for channel in palette.fall_zone_primary
    )
    surface.fill(dark_floor)
    _draw_overview_floor_layers(
        surface,
        cell_size=assets.internal_wall_grid_snap,
        floor_cells=floor_cells,
        floor_color=floor_color,
        fall_floor=fall_floor,
        fall_spawn_cells=fall_spawn_cells,
        moving_floor_cells=moving_floor_cells,
        fire_floor_cells=fire_floor_cells,
        puddle_cells=puddle_cells,
        zombie_contaminated_cells=zombie_contaminated_cells,
    )
    _draw_overview_walls(
        surface,
        wall_group=wall_group,
        floor_color=floor_color,
        palette=palette,
    )
    _draw_overview_footprints(
        surface,
        assets=assets,
        footprints=footprints,
        now_ms=now_ms,
    )
    _draw_overview_items(
        surface,
        fuel=fuel,
        empty_fuel_can=empty_fuel_can,
        fuel_station=fuel_station,
        flashlights=flashlights,
        shoes=shoes,
        materials=materials,
    )
    _draw_overview_humanoids(
        surface,
        assets=assets,
        player=player,
        survivors=survivors,
        buddies=buddies,
        car=car,
        waiting_cars=waiting_cars,
        patrol_bots=patrol_bots,
        carrier_bots=carrier_bots,
        spiky_plants=spiky_plants,
    )
    _draw_overview_zombies(
        surface,
        assets=assets,
        zombies=zombies,
        lineformer_trains=lineformer_trains,
    )


def _draw_view_footprint(
    target: pygame.Surface,
    assets: RenderAssets,
    world_size: tuple[int, int],
    center: tuple[int, int],
    *,
    flashlight_count: int,
    facing: int | None,
    dawn: bool,
) -> None:
    """Mark the visible ground on the scaled map so outlines stay one pixel wide."""
    sx = target.get_width() / world_size[0]
    sy = target.get_height() / world_size[1]
    cx, cy = center
    # Use the gameplay viewport, independent of the space reserved for end-screen text.
    w, h = assets.screen_width // 2, assets.screen_height // 2
    corners = []
    for x, y in ((-w, -h), (w, -h), (w, h), (-w, h)):
        dx, dy = ground_offset(x, y)
        corners.append((round((cx + dx) * sx), round((cy + dy) * sy)))

    mask = pygame.Surface(target.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), corners)
    light = pygame.Surface(target.get_size(), pygame.SRCALPHA)
    if dawn:
        light.fill((255, 222, 124, 44))
    else:
        light.fill((8, 19, 44, 100))
        radius = int(assets.fov_radius * _get_fog_scale(assets, flashlight_count)) * WORLD_VIEW_SCALE
        pool = Rect(0, 0, round(2 * radius * sx), round(2 * radius * sy))
        pool.center = (round(cx * sx), round(cy * sy))
        pygame.draw.ellipse(light, (255, 218, 93, 51), pool)
        pygame.draw.ellipse(light, (255, 230, 132, 210), pool, width=1)
        if flashlight_count and facing is not None:
            beam = pygame.transform.smoothscale_by(flashlight_beam(facing), (sx, sy))
            beam_rect = beam.get_rect(center=pool.center)
            beam.blit(mask, (-beam_rect.x, -beam_rect.y), special_flags=pygame.BLEND_RGB_MULT)
            target.blit(beam, beam_rect, special_flags=pygame.BLEND_RGB_ADD)
    light.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    target.blit(light, (0, 0))
    pygame.draw.polygon(target, WHITE, corners, width=1)


def draw_debug_overview(
    assets: RenderAssets,
    screen: surface.Surface,
    overview_surface: surface.Surface,
    game_data: GameData,
    config: dict[str, object],
    *,
    screen_width: int,
    screen_height: int,
    show_debug_counts: bool = True,
) -> None:
    cell_size = assets.internal_wall_grid_snap
    floor_cells: set[tuple[int, int]] = set()
    if cell_size > 0:
        floor_cells = compute_floor_cells(
            cols=game_data.layout.grid_cols,
            rows=game_data.layout.grid_rows,
            wall_cells=game_data.layout.wall_cells,
            outer_wall_cells=game_data.layout.outer_wall_cells,
            pitfall_cells=game_data.layout.pitfall_cells,
        )
    footprints_enabled = bool(config.get("footprints", {}).get("enabled", True))
    footprints_to_draw = game_data.state.footprints if footprints_enabled else []
    draw_level_overview(
        assets,
        overview_surface,
        game_data.groups.wall_group,
        floor_cells,
        game_data.player,
        game_data.car,
        game_data.waiting_cars,
        footprints_to_draw,
        now_ms=game_data.state.clock.elapsed_ms,
        fuel=game_data.fuel,
        empty_fuel_can=game_data.empty_fuel_can,
        fuel_station=game_data.fuel_station,
        flashlights=game_data.flashlights or [],
        shoes=game_data.shoes or [],
        materials=list(game_data.groups.material_group),
        buddies=[
            survivor
            for survivor in game_data.groups.survivor_group
            if survivor.alive() and survivor.is_buddy and not survivor.rescued
        ],
        survivors=list(game_data.groups.survivor_group),
        patrol_bots=list(game_data.groups.patrol_bot_group),
        carrier_bots=list(game_data.groups.carrier_bot_group),
        spiky_plants=list(game_data.spiky_plants.values()),
        zombies=list(game_data.groups.zombie_group),
        lineformer_trains=game_data.lineformer_trains,
        fall_spawn_cells=game_data.layout.fall_spawn_cells,
        moving_floor_cells=game_data.layout.moving_floor_cells,
        fire_floor_cells=game_data.layout.fire_floor_cells,
        puddle_cells=game_data.layout.puddle_cells,
        zombie_contaminated_cells=game_data.layout.zombie_contaminated_cells,
        palette_key=game_data.state.ambient_palette_key,
    )
    fov_target = None
    if game_data.player:
        mounted_vehicle = game_data.player.mounted_vehicle
        if mounted_vehicle is not None and mounted_vehicle.alive():
            fov_target = mounted_vehicle
        elif (
            game_data.player.in_car
            and game_data.car
            and game_data.car.alive()
        ):
            # Legacy fallback while call sites migrate from `in_car`.
            fov_target = game_data.car
    if fov_target is None and game_data.player:
        fov_target = game_data.player
    level_rect = game_data.layout.field_rect
    level_aspect = level_rect.width / max(1, level_rect.height)
    screen_aspect = screen_width / max(1, screen_height)
    if level_aspect > screen_aspect:
        scaled_w = screen_width - 40
        scaled_h = int(scaled_w / level_aspect)
    else:
        scaled_h = screen_height - 40
        scaled_w = int(scaled_h * level_aspect)
    scaled_w = max(1, scaled_w)
    scaled_h = max(1, scaled_h)
    scaled_overview = pygame.transform.smoothscale(
        overview_surface, (scaled_w, scaled_h)
    )
    if fov_target is not None:
        dawn = bool(game_data.stage and game_data.stage.endurance_stage and game_data.state.dawn_ready)
        _draw_view_footprint(
            scaled_overview,
            assets,
            overview_surface.get_size(),
            fov_target.rect.center,
            flashlight_count=game_data.state.flashlight_count,
            facing=getattr(fov_target, "facing_bin", None),
            dawn=dawn,
        )
    screen.fill(BLACK)
    scaled_rect = scaled_overview.get_rect(
        center=(screen_width // 2, screen_height // 2)
    )
    screen.blit(
        scaled_overview,
        scaled_rect,
    )
    _draw_status_bar(
        screen,
        assets,
        config,
        stage=game_data.stage,
        seed=game_data.state.seed,
        debug_mode=show_debug_counts,
        zombie_group=game_data.groups.zombie_group,
        lineformer_marker_count=game_data.lineformer_trains.total_marker_count(),
        falling_spawn_carry=game_data.state.falling_spawn_carry,
        show_fps=game_data.state.show_fps,
    )
