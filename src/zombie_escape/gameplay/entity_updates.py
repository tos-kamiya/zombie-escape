from __future__ import annotations

import math
from typing import Any, cast

from ..entities import (
    Car,
    CarrierBot,
    PatrolBot,
    Player,
    SteelBeam,
    Survivor,
    Wall,
    Zombie,
    ZombieDog,
)
from ..entities.base import RectSprite
from ..entities.movement_helpers import pitfall_target
from ..entities.zombie import TrappedZombie
from ..entities_constants import (
    HUMANOID_WALL_BUMP_FRAMES,
    MOVING_FLOOR_SPEED,
    PLAYER_SPEED,
    PUDDLE_SPEED_FACTOR,
    SPIKY_PLANT_CAR_SPEED_FACTOR,
    SPIKY_PLANT_HUMANOID_SPEED_FACTOR,
    ZOMBIE_DOG_PACK_CHASE_RANGE,
    ZOMBIE_DOG_SURVIVOR_SIGHT_RANGE,
    ZOMBIE_LINEFORMER_JOIN_RADIUS,
    ZOMBIE_SEPARATION_DISTANCE,
    ZombieKind,
)
from ..gameplay_constants import (
    SHOES_SPEED_MULTIPLIER_ONE,
    SHOES_SPEED_MULTIPLIER_TWO,
)
from ..models import FallingEntity, GameData
from ..render.decay_effects import DecayingEntityEffect, update_decay_effects
from ..rng import get_rng
from ..surface_effects import resolve_surface_speed_factor
from ..world_grid import WallIndex, apply_cell_edge_nudge, walls_for_radius
from .constants import LAYER_PLAYERS, MAX_ZOMBIES
from .moving_floor import get_floor_overlap_rect, get_moving_floor_drift
from .spatial_index import SpatialKind
from .spawn import spawn_weighted_zombie, update_falling_zombies
from .survivors import update_survivors
from .utils import (
    find_nearby_offscreen_spawn_position,
    is_entity_in_fov,
    rect_visible_on_screen,
)

RNG = get_rng()


def _cell_at_position(
    x: float,
    y: float,
    *,
    cell_size: int,
) -> tuple[int, int] | None:
    if cell_size <= 0:
        return None
    return (int(x // cell_size), int(y // cell_size))


def _is_on_fire_floor(
    x: float,
    y: float,
    *,
    cell_size: int,
    fire_floor_cells: set[tuple[int, int]],
) -> bool:
    cell = _cell_at_position(x, y, cell_size=cell_size)
    return bool(cell is not None and cell in fire_floor_cells)


def process_player_input(
    direction: tuple[float, float],
    player: Player,
    car: Car | None,
    shoes_count: int = 0,
) -> tuple[float, float, float, float]:
    """Apply the resolved steering direction to the player or mounted car."""
    dx_input, dy_input = direction
    player.update_facing_from_input(dx_input, dy_input)

    player_dx: float = 0
    player_dy: float = 0
    car_dx: float = 0
    car_dy: float = 0

    mounted_car = player.mounted_car
    controlled_car: Car | None = None
    if mounted_car and mounted_car.alive():
        controlled_car = mounted_car
    elif player.in_car and car and car.alive():
        # Legacy fallback while call sites migrate from `in_car` to `mounted_vehicle`.
        controlled_car = car

    if controlled_car:
        controlled_car.update_facing_from_input(dx_input, dy_input)
        target_speed = controlled_car.speed
        move_len = math.hypot(dx_input, dy_input)
        if move_len > 0:
            car_dx, car_dy = (
                (dx_input / move_len) * target_speed,
                (dy_input / move_len) * target_speed,
            )
    elif player.mounted_vehicle is None:
        target_speed = PLAYER_SPEED * _shoes_speed_multiplier(shoes_count)
        move_len = math.hypot(dx_input, dy_input)
        if move_len > 0:
            player_dx, player_dy = (
                (dx_input / move_len) * target_speed,
                (dy_input / move_len) * target_speed,
            )

    return player_dx, player_dy, car_dx, car_dy


def _shoes_speed_multiplier(shoes_count: int) -> float:
    count = max(0, int(shoes_count))
    if count >= 2:
        return SHOES_SPEED_MULTIPLIER_TWO
    if count == 1:
        return SHOES_SPEED_MULTIPLIER_ONE
    return 1.0


def update_entities(
    game_data: GameData,
    player_dx: float,
    player_dy: float,
    car_dx: float,
    car_dy: float,
    config: dict[str, Any],
    wall_index: WallIndex | None = None,
) -> None:
    """Update positions and states of game entities."""
    player = game_data.player
    assert player is not None
    car = game_data.car
    wall_group = game_data.groups.wall_group
    all_sprites = game_data.groups.all_sprites
    zombie_group = game_data.groups.zombie_group
    survivor_group = game_data.groups.survivor_group
    patrol_bot_group = game_data.groups.patrol_bot_group
    carrier_bot_group = game_data.groups.carrier_bot_group
    material_group = game_data.groups.material_group
    spatial_index = game_data.state.spatial_index
    camera = game_data.camera
    stage = game_data.stage
    mounted_vehicle = player.mounted_vehicle
    if mounted_vehicle is not None and not mounted_vehicle.alive():
        player.mounted_vehicle = None
        mounted_vehicle = None
    mounted_car = player.mounted_car if mounted_vehicle is not None else None
    active_car = mounted_car if mounted_car is not None else None
    player_mounted = mounted_vehicle is not None
    player_hidden_from_zombies = False
    if not player_mounted and player.in_car and car and car.alive():
        # Legacy fallback while call sites migrate from `in_car` to `mounted_vehicle`.
        active_car = car
        mounted_vehicle = car
        player_mounted = True
    pitfall_cells = game_data.layout.pitfall_cells
    fire_floor_cells = game_data.layout.fire_floor_cells
    field_rect = game_data.layout.field_rect
    current_time = game_data.state.clock.elapsed_ms
    if game_data.cell_size > 0:
        material_cells: set[tuple[int, int]] = set()
        for material in material_group:
            if not material.alive() or getattr(material, "carried_by", None) is not None:
                continue
            cx = int(material.rect.centerx // game_data.cell_size)
            cy = int(material.rect.centery // game_data.cell_size)
            if 0 <= cx < game_data.layout.grid_cols and 0 <= cy < game_data.layout.grid_rows:
                material_cells.add((cx, cy))
        game_data.layout.material_cells = material_cells
    else:
        game_data.layout.material_cells = set()

    all_walls = list(wall_group) if wall_index is None else None

    def _walls_near(
        center: tuple[float, float], radius: float
    ) -> list[Wall | SteelBeam]:
        if wall_index is None:
            return all_walls or []
        return walls_for_radius(
            wall_index,
            center,
            radius,
            cell_size=game_data.cell_size,
            grid_cols=game_data.layout.grid_cols,
            grid_rows=game_data.layout.grid_rows,
        )

    # Update player/car movement
    if player_mounted and active_car:
        player.on_moving_floor = False
        floor_dx, floor_dy = get_moving_floor_drift(
            active_car.rect,
            game_data.layout,
            cell_size=game_data.cell_size,
            speed=MOVING_FLOOR_SPEED,
        )
        car_dx += floor_dx
        car_dy += floor_dy

        # Spiky plant / Puddle slow-down
        speed_factor = resolve_surface_speed_factor(
            active_car.x,
            active_car.y,
            active_car.collision_radius,
            cell_size=game_data.cell_size,
            puddle_cells=game_data.layout.puddle_cells,
            spiky_plants=game_data.spiky_plants,
            spiky_plant_speed_factor=SPIKY_PLANT_CAR_SPEED_FACTOR,
            puddle_speed_factor=PUDDLE_SPEED_FACTOR,
        )

        if speed_factor != 1.0:
            car_dx *= speed_factor
            car_dy *= speed_factor

        car_dx, car_dy = apply_cell_edge_nudge(
            active_car.x,
            active_car.y,
            car_dx,
            car_dy,
            layout=game_data.layout,
            cell_size=game_data.cell_size,
        )
        car_walls = _walls_near((active_car.x, active_car.y), 150.0)
        active_car.move(
            car_dx,
            car_dy,
            car_walls,
            walls_nearby=wall_index is not None,
            cell_size=game_data.cell_size,
            pitfall_cells=pitfall_cells,
            blocked_cells=game_data.layout.material_cells,
        )
        if getattr(active_car, "pending_pitfall_fall", False):
            active_car.health = 0
        if field_rect is not None:
            car_allow_rect = field_rect.inflate(
                active_car.rect.width, active_car.rect.height
            )
            clamped_rect = active_car.rect.clamp(car_allow_rect)
            if clamped_rect.topleft != active_car.rect.topleft:
                active_car.rect = clamped_rect
                active_car.x = float(active_car.rect.centerx)
                active_car.y = float(active_car.rect.centery)
        player.rect.center = active_car.rect.center
        player.x, player.y = active_car.x, active_car.y
    elif not player_mounted:
        # Ensure player is in all_sprites if not in car
        if player not in all_sprites and not game_data.state.game_over:
            all_sprites.add(player, layer=LAYER_PLAYERS)
        player.pending_pitfall_fall = False
        movement_locked = game_data.state.game_over
        floor_dx = 0.0
        floor_dy = 0.0
        if not movement_locked:
            floor_dx, floor_dy = get_moving_floor_drift(
                get_floor_overlap_rect(player),
                game_data.layout,
                cell_size=game_data.cell_size,
                speed=MOVING_FLOOR_SPEED,
            )
            player_dx += floor_dx
            player_dy += floor_dy

            # Spiky plant / Puddle slow-down
            speed_factor = resolve_surface_speed_factor(
                player.x,
                player.y,
                player.collision_radius,
                cell_size=game_data.cell_size,
                puddle_cells=game_data.layout.puddle_cells,
                spiky_plants=game_data.spiky_plants,
                spiky_plant_speed_factor=SPIKY_PLANT_HUMANOID_SPEED_FACTOR,
                puddle_speed_factor=PUDDLE_SPEED_FACTOR,
            )

            if speed_factor != 1.0:
                player_dx *= speed_factor
                player_dy *= speed_factor
            player.on_moving_floor = abs(floor_dx) > 0.0 or abs(floor_dy) > 0.0
        else:
            player_dx = 0.0
            player_dy = 0.0
            player.on_moving_floor = False

        player_dx, player_dy = apply_cell_edge_nudge(
            player.x,
            player.y,
            player_dx,
            player_dy,
            layout=game_data.layout,
            cell_size=game_data.cell_size,
        )
        player.move(
            player_dx,
            player_dy,
            wall_group,
            patrol_bot_group=patrol_bot_group,
            wall_index=wall_index,
            cell_size=game_data.cell_size,
            layout=game_data.layout,
            now_ms=game_data.state.clock.elapsed_ms,
        )
        if (
            not game_data.state.game_over
            and not player.is_jumping
            and _is_on_fire_floor(
                player.x,
                player.y,
                cell_size=game_data.cell_size,
                fire_floor_cells=fire_floor_cells,
            )
        ):
            game_data.state.decay_effects.append(
                DecayingEntityEffect(
                    player.image,
                    player.rect.center,
                    tone="burned",
                )
            )
            if player in all_sprites:
                all_sprites.remove(player)
            game_data.state.game_over = True
            game_data.state.game_over_at = game_data.state.clock.elapsed_ms
            print("Player burned on fire floor!")
        if (
            getattr(player, "pending_pitfall_fall", False)
            and not game_data.state.game_over
        ):
            pull_dist = player.collision_radius * 0.5
            pitfall_target_pos = pitfall_target(
                x=player.x,
                y=player.y,
                cell_size=game_data.cell_size,
                pitfall_cells=pitfall_cells,
                pull_distance=pull_dist,
            )
            if pitfall_target_pos is None:
                pitfall_target_pos = player.rect.center
            game_data.state.falling_zombies.append(
                FallingEntity(
                    start_pos=(int(player.x), int(player.y)),
                    target_pos=pitfall_target_pos,
                    started_at_ms=game_data.state.clock.elapsed_ms,
                    pre_fx_ms=0,
                    fall_duration_ms=500,
                    dust_duration_ms=0,
                    kind=None,
                    mode="pitfall",
                )
            )
            if player in all_sprites:
                all_sprites.remove(player)
            game_data.state.game_over = True
            game_data.state.game_over_at = game_data.state.clock.elapsed_ms
            print("Player fell into pitfall!")
    elif mounted_vehicle is not None:
        # Generic mounted behavior for non-car vehicles.
        player.on_moving_floor = False
        player.rect.center = mounted_vehicle.rect.center
        player.x = float(player.rect.centerx)
        player.y = float(player.rect.centery)
    else:
        # Mounted vehicle disappeared; drop back to foot control.
        player.mounted_vehicle = None
        player.in_car = False
        player.on_moving_floor = False

    # Update camera
    target_for_camera = mounted_vehicle if player_mounted and mounted_vehicle else player
    camera.update(target_for_camera)

    if player.inner_wall_hit and player.inner_wall_cell is not None:
        game_data.state.player_wall_target_cell = player.inner_wall_cell
        game_data.state.player_wall_target_ttl = HUMANOID_WALL_BUMP_FRAMES
    elif game_data.state.player_wall_target_ttl > 0:
        game_data.state.player_wall_target_ttl -= 1
        if game_data.state.player_wall_target_ttl <= 0:
            game_data.state.player_wall_target_cell = None

    wall_target_cell = (
        game_data.state.player_wall_target_cell
        if game_data.state.player_wall_target_ttl > 0
        else None
    )

    update_survivors(
        game_data,
        wall_index=wall_index,
        wall_target_cell=wall_target_cell,
        patrol_bot_group=patrol_bot_group,
    )
    for survivor in list(survivor_group):
        if not survivor.alive():
            continue
        if _is_on_fire_floor(
            survivor.x,
            survivor.y,
            cell_size=game_data.cell_size,
            fire_floor_cells=fire_floor_cells,
        ) and not getattr(survivor, "is_jumping", False):
            game_data.state.decay_effects.append(
                DecayingEntityEffect(survivor.image, survivor.rect.center)
            )
            survivor.kill()
            if getattr(survivor, "is_buddy", False):
                game_data.state.game_over = True
                if game_data.state.game_over_at is None:
                    game_data.state.game_over_at = game_data.state.clock.elapsed_ms
                print("Buddy burned on fire floor!")
            else:
                print("Survivor burned on fire floor!")
            continue
        if getattr(survivor, "pending_pitfall_fall", False):
            is_buddy = bool(getattr(survivor, "is_buddy", False))
            visible = rect_visible_on_screen(camera, survivor.rect)
            fov_target = mounted_vehicle if player_mounted and mounted_vehicle else player
            in_fov = is_entity_in_fov(
                survivor.rect,
                fov_target=fov_target,
                flashlight_count=game_data.state.flashlight_count,
            )
            if (not is_buddy) and not (visible and in_fov):
                spawn_pos = find_nearby_offscreen_spawn_position(
                    game_data.layout.walkable_cells,
                    game_data.cell_size,
                    camera=camera,
                )
                survivor.teleport(spawn_pos)
                continue
            pull_dist = survivor.collision_radius * 0.5
            pitfall_target_pos = pitfall_target(
                x=survivor.x,
                y=survivor.y,
                cell_size=game_data.cell_size,
                pitfall_cells=pitfall_cells,
                pull_distance=pull_dist,
            )
            if pitfall_target_pos is None:
                pitfall_target_pos = survivor.rect.center
            game_data.state.falling_zombies.append(
                FallingEntity(
                    start_pos=(int(survivor.x), int(survivor.y)),
                    target_pos=pitfall_target_pos,
                    started_at_ms=game_data.state.clock.elapsed_ms,
                    pre_fx_ms=0,
                    fall_duration_ms=500,
                    dust_duration_ms=0,
                    kind=None,
                    mode="pitfall",
                )
            )
            survivor.kill()
            if is_buddy:
                game_data.state.game_over = True
                if game_data.state.game_over_at is None:
                    game_data.state.game_over_at = game_data.state.clock.elapsed_ms
                print("Buddy fell into pitfall!")
            else:
                print("Survivor fell into pitfall!")
    update_falling_zombies(game_data, config)

    # Spawn new zombies if needed
    spawn_interval = max(1, stage.spawn_interval_ms)
    spawn_blocked = stage.endurance_stage and game_data.state.dawn_ready
    if (
        len(zombie_group) < MAX_ZOMBIES
        and not spawn_blocked
        and current_time - game_data.state.last_zombie_spawn_time > spawn_interval
    ):
        spawn_count = max(1, int(stage.zombie_spawn_count_per_interval))
        spawned_any = False
        for _ in range(spawn_count):
            if len(zombie_group) >= MAX_ZOMBIES:
                break
            if spawn_weighted_zombie(game_data, config):
                spawned_any = True
        if spawned_any:
            game_data.state.last_zombie_spawn_time = current_time

    # Update zombies
    target_center: tuple[int, int] | None
    if player_hidden_from_zombies:
        target_center = None
    else:
        target_center = (
            mounted_vehicle.rect.center
            if player_mounted and mounted_vehicle
            else player.rect.center
        )
    buddies = [
        survivor
        for survivor in survivor_group
        if survivor.alive() and survivor.is_buddy and not survivor.rescued
    ]
    buddies_on_screen = [
        buddy for buddy in buddies if rect_visible_on_screen(camera, buddy.rect)
    ]

    survivors_on_screen: list[Survivor] = []
    if stage.survivor_rescue_stage:
        for survivor in survivor_group:
            if survivor.alive() and rect_visible_on_screen(camera, survivor.rect):
                survivors_on_screen.append(survivor)

    game_data.lineformer_trains.pre_update(
        game_data,
        config=config,
        now_ms=current_time,
    )
    trapped_spiky_plant_counts: dict[tuple[int, int], int] = {}
    cell_size = game_data.cell_size
    spiky_plants = game_data.spiky_plants
    if cell_size > 0 and spiky_plants:
        for zombie in zombie_group:
            if not zombie.alive() or not isinstance(zombie, TrappedZombie):
                continue
            cell = (int(zombie.x // cell_size), int(zombie.y // cell_size))
            hp = spiky_plants.get(cell)
            if hp and hp.alive():
                trapped_spiky_plant_counts[cell] = (
                    trapped_spiky_plant_counts.get(cell, 0) + 1
                )
    zombies_sorted: list[Zombie | ZombieDog | TrappedZombie] = sorted(
        zombie_group, key=lambda z: z.x
    )
    patrol_bots_sorted: list[PatrolBot] = sorted(
        patrol_bot_group, key=lambda b: b.x
    )
    electrified_cells: set[tuple[int, int]] = set()
    if game_data.cell_size > 0:
        for bot in patrol_bots_sorted:
            if not bot.alive():
                continue
            cell = (
                int(bot.rect.centerx // game_data.cell_size),
                int(bot.rect.centery // game_data.cell_size),
            )
            if (
                0 <= cell[0] < game_data.layout.grid_cols
                and 0 <= cell[1] < game_data.layout.grid_rows
            ):
                electrified_cells.add(cell)
    game_data.state.electrified_cells = electrified_cells

    zombie_kinds = (
        SpatialKind.ZOMBIE | SpatialKind.ZOMBIE_DOG | SpatialKind.TRAPPED_ZOMBIE
    )
    base_radius = ZOMBIE_SEPARATION_DISTANCE + PLAYER_SPEED

    survivor_candidates = [
        survivor
        for survivor in survivor_group
        if survivor.alive() and not survivor.rescued
    ]
    dog_survivor_range_sq = (
        ZOMBIE_DOG_SURVIVOR_SIGHT_RANGE * ZOMBIE_DOG_SURVIVOR_SIGHT_RANGE
    )

    for zombie in zombies_sorted:
        if isinstance(zombie, TrappedZombie):
            zombie.update()
            if not zombie.alive():
                last_damage_ms = getattr(zombie, "last_damage_ms", None)
                last_damage_source = getattr(zombie, "last_damage_source", None)
                died_from_damage = (
                    last_damage_ms is not None and last_damage_ms == current_time
                )
                if died_from_damage and last_damage_source == "patrol_bot":
                    died_from_damage = False
                if not died_from_damage:
                    fov_target = (
                        mounted_vehicle
                        if player_mounted and mounted_vehicle
                        else player
                    )
                    if rect_visible_on_screen(camera, zombie.rect) and is_entity_in_fov(
                        zombie.rect,
                        fov_target=fov_target,
                        flashlight_count=game_data.state.flashlight_count,
                    ):
                        game_data.state.decay_effects.append(
                            DecayingEntityEffect(zombie.image, zombie.rect.center)
                        )
            continue

        target = target_center if target_center is not None else (int(zombie.x), int(zombie.y))
        if getattr(zombie, "carbonized", False):
            zombie.on_moving_floor = False

        floor_dx, floor_dy = get_moving_floor_drift(
            zombie.rect,
            game_data.layout,
            cell_size=game_data.cell_size,
            speed=MOVING_FLOOR_SPEED,
        )
        zombie.on_moving_floor = abs(floor_dx) > 0.0 or abs(floor_dy) > 0.0

        if zombie.on_moving_floor and hasattr(zombie, "_apply_decay"):
            zombie._apply_decay()
            if not zombie.alive():
                continue
        if isinstance(zombie, ZombieDog):
            if not player_hidden_from_zombies:
                target = player.rect.center
            is_tracker_dog = str(getattr(zombie, "variant", "")) in {
                "tracker",
                "ZombieDogVariant.TRACKER",
            }
            closest_survivor: Survivor | None = None
            closest_dist_sq: float = dog_survivor_range_sq
            if not is_tracker_dog:
                for survivor in survivor_candidates:
                    dx = survivor.rect.centerx - zombie.x
                    dy = survivor.rect.centery - zombie.y
                    dist_sq = dx * dx + dy * dy
                    if dist_sq <= closest_dist_sq:
                        closest_survivor = survivor
                        closest_dist_sq = dist_sq
                if closest_survivor is not None:
                    target = closest_survivor.rect.center
        if (
            target_center is not None
            and buddies_on_screen
            and not isinstance(zombie, ZombieDog)
        ):
            dist_to_target_sq = (target_center[0] - zombie.x) ** 2 + (
                target_center[1] - zombie.y
            ) ** 2
            nearest_buddy = min(
                buddies_on_screen,
                key=lambda buddy: (
                    (buddy.rect.centerx - zombie.x) ** 2
                    + (buddy.rect.centery - zombie.y) ** 2
                ),
            )
            dist_to_buddy_sq = (nearest_buddy.rect.centerx - zombie.x) ** 2 + (
                nearest_buddy.rect.centery - zombie.y
            ) ** 2
            if dist_to_buddy_sq < dist_to_target_sq:
                target = nearest_buddy.rect.center

        if stage.survivor_rescue_stage and not isinstance(zombie, ZombieDog):
            zombie_on_screen = rect_visible_on_screen(camera, zombie.rect)
            if zombie_on_screen:
                candidate_positions: list[tuple[int, int]] = []
                for survivor in survivors_on_screen:
                    candidate_positions.append(survivor.rect.center)
                for buddy in buddies_on_screen:
                    candidate_positions.append(buddy.rect.center)
                if not player_hidden_from_zombies:
                    candidate_positions.append(player.rect.center)
                if candidate_positions:
                    target = min(
                        candidate_positions,
                        key=lambda pos: (
                            (pos[0] - zombie.x) ** 2 + (pos[1] - zombie.y) ** 2
                        ),
                    )
        if isinstance(zombie, ZombieDog):
            search_radius = max(ZOMBIE_DOG_PACK_CHASE_RANGE, base_radius)
        elif zombie.kind == ZombieKind.LINEFORMER:
            search_radius = max(ZOMBIE_LINEFORMER_JOIN_RADIUS, base_radius)
        else:
            search_radius = base_radius
        if zombie.kind == ZombieKind.SOLITARY and game_data.cell_size > 0:
            tile_x = int(zombie.x // game_data.cell_size)
            tile_y = int(zombie.y // game_data.cell_size)
            min_world_x = (tile_x - 1) * game_data.cell_size
            max_world_x = (tile_x + 2) * game_data.cell_size - 1
            min_world_y = (tile_y - 1) * game_data.cell_size
            max_world_y = (tile_y + 2) * game_data.cell_size - 1
            index_cell_size = max(1, int(spatial_index.cell_size))
            nearby_candidates = spatial_index.query_cells(
                min_cell_x=int(min_world_x // index_cell_size),
                max_cell_x=int(max_world_x // index_cell_size),
                min_cell_y=int(min_world_y // index_cell_size),
                max_cell_y=int(max_world_y // index_cell_size),
                kinds=zombie_kinds,
            )
        else:
            nearby_candidates = spatial_index.query_radius(
                (zombie.x, zombie.y),
                search_radius,
                kinds=zombie_kinds,
            )
        zombie_search_radius = zombie.collision_radius + 16
        # The query also yields dogs and trapped zombies; zombie movement only
        # reads attributes they share (or probes them with getattr).
        dog_candidates = cast("list[Zombie]", nearby_candidates)
        nearby_walls = _walls_near((zombie.x, zombie.y), zombie_search_radius)
        zombie.update(
            target,
            nearby_walls,
            dog_candidates,
            electrified_cells,
            footprints=game_data.state.footprints,
            cell_size=game_data.cell_size,
            layout=game_data.layout,
            now_ms=game_data.state.clock.elapsed_ms,
            drift=(floor_dx, floor_dy),
            spiky_plants=spiky_plants,
            trapped_spiky_plant_counts=trapped_spiky_plant_counts,
        )
        if not zombie.alive():
            last_damage_ms = getattr(zombie, "last_damage_ms", None)
            last_damage_source = getattr(zombie, "last_damage_source", None)
            died_from_damage = (
                last_damage_ms is not None and last_damage_ms == current_time
            )
            if died_from_damage and last_damage_source == "patrol_bot":
                died_from_damage = False
            if not died_from_damage:
                fov_target = (
                    mounted_vehicle if player_mounted and mounted_vehicle else player
                )
                if rect_visible_on_screen(camera, zombie.rect) and is_entity_in_fov(
                    zombie.rect,
                    fov_target=fov_target,
                    flashlight_count=game_data.state.flashlight_count,
                ):
                    game_data.state.decay_effects.append(
                        DecayingEntityEffect(zombie.image, zombie.rect.center)
                    )
            continue

        if _is_on_fire_floor(
            zombie.x,
            zombie.y,
            cell_size=game_data.cell_size,
            fire_floor_cells=fire_floor_cells,
        ):
            zombie.kill()
            fov_target = mounted_vehicle if player_mounted and mounted_vehicle else player
            if rect_visible_on_screen(camera, zombie.rect) and is_entity_in_fov(
                zombie.rect,
                fov_target=fov_target,
                flashlight_count=game_data.state.flashlight_count,
            ):
                game_data.state.decay_effects.append(
                    DecayingEntityEffect(
                        zombie.image,
                        zombie.rect.center,
                        tone="burned",
                    )
                )
            continue

        # Check zombie pitfall
        pull_dist = zombie.collision_radius * 0.5
        pitfall_target_pos = pitfall_target(
            x=zombie.x,
            y=zombie.y,
            cell_size=game_data.cell_size,
            pitfall_cells=pitfall_cells,
            pull_distance=pull_dist,
        )
        if pitfall_target_pos is not None:
            zombie.kill()
            fall = FallingEntity(
                start_pos=(int(zombie.x), int(zombie.y)),
                target_pos=pitfall_target_pos,
                started_at_ms=game_data.state.clock.elapsed_ms,
                pre_fx_ms=0,
                fall_duration_ms=500,
                dust_duration_ms=0,
                kind=ZombieKind.DOG
                if isinstance(zombie, ZombieDog)
                else getattr(zombie, "kind", ZombieKind.NORMAL),
                mode="pitfall",
            )
            game_data.state.falling_zombies.append(fall)

    game_data.lineformer_trains.post_update(zombie_group)

    active_humans = [survivor for survivor in survivor_group if survivor.alive()]
    for bot in patrol_bots_sorted:
        if not bot.alive():
            continue
        floor_dx, floor_dy = get_moving_floor_drift(
            get_floor_overlap_rect(bot),
            game_data.layout,
            cell_size=game_data.cell_size,
            speed=MOVING_FLOOR_SPEED,
        )
        bot.on_moving_floor = abs(floor_dx) > 0.0 or abs(floor_dy) > 0.0
        bot_search_radius = bot.collision_radius + 16
        nearby_walls = _walls_near((bot.x, bot.y), bot_search_radius)
        bot.update(
            nearby_walls,
            patrol_bot_group=patrol_bot_group,
            human_group=active_humans,
            player=None if player_mounted else player,
            car=active_car,
            parked_cars=game_data.waiting_cars,
            cell_size=game_data.cell_size,
            pitfall_cells=pitfall_cells,
            fire_floor_cells=fire_floor_cells,
            layout=game_data.layout,
            drift=(floor_dx, floor_dy),
            now_ms=game_data.state.clock.elapsed_ms,
            spiky_plants=game_data.spiky_plants,
        )

    carrier_bots_sorted: list[CarrierBot] = sorted(
        [bot for bot in carrier_bot_group if bot.alive()],
        key=lambda b: b.x,
    )
    carrier_materials = [m for m in material_group if m.alive() and m.carried_by is None]
    blocker_entities: list[RectSprite] = []
    blocker_entities.extend([c for c in game_data.waiting_cars if c.alive()])
    blocker_entities.extend(carrier_bots_sorted)
    if active_car is not None and active_car.alive():
        blocker_entities.append(active_car)
    push_targets: list[RectSprite] = []
    if not player_mounted and player.alive():
        push_targets.append(player)
    if active_car is not None and active_car.alive():
        push_targets.append(active_car)
    push_targets.extend([s for s in survivor_group if s.alive()])
    push_targets.extend([z for z in zombie_group if z.alive()])
    push_targets.extend([b for b in patrol_bots_sorted if b.alive()])
    push_targets.extend([c for c in game_data.waiting_cars if c.alive()])

    for carrier_bot in carrier_bots_sorted:
        bot_search_radius = carrier_bot.collision_radius + 120
        nearby_walls = _walls_near((carrier_bot.x, carrier_bot.y), bot_search_radius)
        carrier_bot.update(
            nearby_walls,
            layout=game_data.layout,
            cell_size=game_data.cell_size,
            pitfall_cells=pitfall_cells,
            materials=carrier_materials,
            blockers=blocker_entities,
            push_targets=push_targets,
        )
    if game_data.cell_size > 0:
        material_cells = set()
        for material in material_group:
            if not material.alive() or getattr(material, "carried_by", None) is not None:
                continue
            cx = int(material.rect.centerx // game_data.cell_size)
            cy = int(material.rect.centery // game_data.cell_size)
            if 0 <= cx < game_data.layout.grid_cols and 0 <= cy < game_data.layout.grid_rows:
                material_cells.add((cx, cy))
        game_data.layout.material_cells = material_cells
    else:
        game_data.layout.material_cells = set()

    update_decay_effects(game_data.state.decay_effects, frames=1)
