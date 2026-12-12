# Data Models

Primary definitions live in:
- `src/zombie_escape/models.py`
- `src/zombie_escape/world_grid.py` (shared coordinate and grid utility types/helpers)

## Refactor Tracking

- `[PROPOSED]` Split gameplay screen data into immutable dependencies and mutable
  runtime state.
  - Status: design exploration only
  - Intent: separate values such as `screen`, `clock`, `config`, `stage`,
    `render_assets` from pause/input/runtime toggles inside `GameplayScreenRunner`.

## `ProgressState`

Runtime play-state bundle. Key categories:

- End state: `game_over`, `game_won`, `game_over_message`, `game_over_at`
- End-screen cache: `scaled_overview`, `overview_created`
- Effects/timers: footprints, hint timers, timed message, elapsed play ms
- Item progression: `fuel_progress`, `flashlight_count`, `shoes_count`
- Rescue progress: buddy/survivor counters and onboard counts
- Endurance stage: elapsed/goal, dawn state
- Debug/seed controls: `seed`, `debug_mode`, `time_accel_active`
- Falling spawn support: `falling_zombies`, `falling_spawn_carry`
- Ambient effects: `dust_rings`, `electrified_cells`

## `GameData`

Main aggregate passed across gameplay/render systems.

- `state`: `ProgressState`
- `groups`: ordered world membership and typed subsets (`EntityGroup`)
- `camera`: camera state
- `layout`: `LevelLayout`
- `fog`: fog caches
- `stage`: active `Stage`
- World sizing: `cell_size`, `level_width`, `level_height`
- Key entity refs: `player`, `car`, fuel/item refs, waiting cars
- Train state: `lineformer_trains`

## `LayoutSpawnData`

Typed bundle for spawn/setup candidate cells derived from the generated blueprint.

- Player/car/item candidates:
  - `player_cells`, `car_cells`, `car_spawn_cells`, `item_spawn_cells`
- Objective/item placement cells:
  - `fuel_cells`, `fuel_station_cells`, `empty_fuel_can_cells`
  - `flashlight_cells`, `shoes_cells`
- Terrain-derived candidate sets exposed to spawn/setup:
  - `walkable_cells`, `car_walkable_cells`
  - `spiky_plant_cells`, `fire_floor_cells`, `metal_floor_cells`
  - `zombie_contaminated_cells`, `puddle_cells`

Purpose:

- Replace stringly-typed layout dictionaries passed among gameplay initialization
  helpers.
- Make the spawn/setup contract explicit without inflating `GameData`.
- Current use:
  - `gameplay/layout.py` returns `LayoutSpawnData`
  - `gameplay/spawn.py` and `screens/gameplay.py` consume attributes directly
    instead of dictionary keys

## `InteractionContext`

Per-frame interaction bundle built in `gameplay/entity_interactions.py`.

- Contains the active gameplay references needed by `check_interactions(...)`
  and its helpers:
  - `game_data`
  - active actor refs such as player/car
  - localized interaction text
  - other per-frame derived values used across interaction helpers
- Purpose:
  - replace long helper parameter lists in interaction processing
  - keep per-frame interaction state separate from larger aggregates such as
    `GameData`
- Current use:
  - `check_interactions(...)` builds one context for the frame
  - helper functions consume the context rather than parallel argument lists

## `Stage`

Per-stage tunables and feature toggles.

- Objective/game mode:
  - `fuel_mode` (`refuel_chain`, `fuel_can`, `start_full`)
  - buddy/survivor/endurance flags and parameters
- Spawn behavior:
  - intervals, interior/exterior/fall weights, counts per interval
- Variant ratios:
  - normal/tracker/wall-hugger/lineformer/solitary/dog ratios
  - nimble/tracker-dog ratios (`zombie_nimble_dog_ratio`, `zombie_tracker_dog_ratio`) within dog spawns
- Terrain features:
  - wall algorithm, rubble ratio, pitfall/spiky-plant/puddle settings
  - moving-floor and fall-spawn zone controls
  - reinforced inner wall controls (`reinforced_wall_density`, `reinforced_wall_zones`)
  - exit-side control via `exit_sides` (`top`, `bottom`, `left`, `right`)
- Progression controls:
  - waiting car target count, intro line key, availability
- Grid scale:
  - cell size and grid dimensions

## `LevelLayout`

Generated map surface and cell sets.

- `field_rect` uses the same integer `WorldRect` as entities and camera bounds.
  The left and top edges are inclusive. The right and bottom edges are exclusive.
  Perspective projection converts world coordinates to pygame screen rectangles.
- `outside_cells`, `walkable_cells`, `wall_cells`, `outer_wall_cells`, `steel_beam_cells`
- `car_walkable_cells`, `car_spawn_cells`
- `pitfall_cells`, `fall_spawn_cells`
- `spiky_plant_cells`, `puddle_cells`
- `floor_ruin_cells` (precomputed floor-decoration placement map: `(x, y) -> variant`)
- `bevel_corners`

Naming convention: `*_cells` stores cell-coordinate collections.

## `Groups`

Each game owns independent `EntityGroup` instances. The world group
(`all_sprites`) orders entities by layer and then insertion order. Separate
groups track walls, zombies, survivors, patrol bots, carrier bots and materials.

An entity is active while it belongs to any group. Removing one membership
leaves the others intact. Calling `kill()` removes all memberships. Iteration
uses a snapshot so spawning or removing entities during a tick affects the
next iteration without skipping adjacent entries.
