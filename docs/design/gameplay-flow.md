# Gameplay Flow

## Collision queries

Player and vehicle interactions use a snapshot of the scaled bounds in
`hitboxes.py`. Rectangle tests require positive overlap. Circle tests include
tangency and honor custom collision centers on targets such as zombie dogs.
Boarding uses the scaled car bounds centered on the car, while driving uses
the offset collision circle. Queries iterate existing collections without
adding temporary group memberships. Boarding and vehicle impacts collect
matches before removing or moving entities.

## Fire Floor Runtime Rules

- Fire floor (`fire_floor_cells`) behavior:
  - Player/Buddy: stepping on fire floor triggers immediate game over.
  - Survivor: stepping on fire floor immediately burns out (removed).
  - Zombies (all variants, including dogs): stepping on fire floor immediately burns out (removed).
  - Patrol bots and cars are unaffected and can move over fire floor normally.
- Visual FX intent:
  - Burn-out uses a short death/fall-like effect path for consistency with existing
    transient disappearance effects.
  - Runtime load control: decay masks are prebuilt at startup in three variants for
    each tone (`grayscale` / `burned`), then one variant is chosen per effect via
    Python's `random` module (separate from deterministic gameplay RNG).
- Spawn/item rule:
  - Runtime item and car placement candidates (`item_spawn_cells`, `car_spawn_cells`,
    filtered `car_cells`) already exclude fire floors,
    moving floors, and spiky-plant cells.

## Pitfalls and Jumping

- Player/car treat pitfall as blocked terrain by default.
- Car can still fall if center is pulled close enough to pit center.
- Humanoids can auto-jump over pitfall if a safe landing tile exists ahead.
- Jumping uses temporary scale and shadow offset visuals.
- Zombies do not jump and can fall immediately.

## Initialization

- `initialize_game_state(config, stage)` creates core state containers.
- `generate_level_from_blueprint(game_data, config)` builds map structures and connectivity metadata.
- `setup_player_and_cars(...)` places player and initial cars on valid reachable tiles.
- `spawn_initial_zombies(...)` seeds initial zombie populations.
- Startup check validates that fog cache files for all flashlight profiles are
  readable before title entry.
- Gameplay startup consumes preloaded fog cache data and does not run fog
  prewarm generation in normal execution.

Key implementation files:
- `src/zombie_escape/stage_constants.py` (stage feature flags and progression defaults consumed by init/spawn)
- `src/zombie_escape/gameplay/entity_updates.py` (frame-level movement/AI/timer update orchestration)
- `src/zombie_escape/input_utils.py` (screen-agnostic action mapping and input snapshots)
- `src/zombie_escape/screens/gameplay.py` (runtime event handling, pause transitions, mouse-accel arming, and debug-only pause marker)

## Pause and Window Events

- Gameplay enters manual pause on:
  - `P`/Start or `ESC`/Select in normal play flow.
  - Corner hotspot left-click.
  - Window mode changes via `[` / `]` / `F`.
  - Runtime resize events (`VIDEORESIZE`, `WINDOWSIZECHANGED`).
- In `--debug` runs (pause overlay hidden), paused state renders a small `-- paused --` marker near the top edge.
- In `--debug` runs, releasing left mouse button while paused resumes gameplay (equivalent to selecting `Resume` in normal pause UI).
- Pause menu includes a `Toggle Fullscreen` item in addition to `Resume` and `Return to Title`.

## Spawn Phase

Major spawn functions in `gameplay/spawn.py`:

- Exterior and weighted spawns
- Spawn-position search helpers
- Falling zombie handling (`spawn` and `pitfall` modes)
- Survivor and buddy placement
- Fuel-chain/FUEL_CAN item placement
- Flashlight/shoes placement
- Waiting car maintenance and replenishment

Initial placement policy:

- Initial interior spawn-rate placements (zombies/survivors/patrol bots) use
  candidate collection + shuffle + fixed-count selection.
- Target count uses `round(candidate_count * spawn_rate)`.
- If `spawn_rate > 0` and the rounded result is `0`, one spawn is guaranteed
  (when candidates exist).
- Patrol bots use zero spawn jitter for initial placement, so they stay on
  human-walkable cell centers.
- Initial zombie kind composition uses stage ratios to build a fixed-count plan
  for that initial batch, then shuffles the plan before assignment.

## Update Phase

- Updates run at a fixed rate of one tick per 1/FPS second (60 Hz),
  independent of the rendered frame rate. `FixedStepPacer`
  (`gameplay/frame_pacing.py`) turns each frame's real time into whole ticks
  (two per frame at 30 fps, at most 4), so movement speeds, which are tuned
  per tick, stay at the intended pace. Each tick advances the game clock by
  16 or 17 ms so that the clock tracks real time.
- `GameplayScreenRunner` resolves keyboard and gamepad input together and falls
  back to mouse steering when both are idle.
- `process_player_input(direction, player, car, shoes_count)`
  - Produces movement vectors for player/car control contexts.
- `update_entities(...)`
  - Applies movement, camera updates, AI updates, pitfall/jump handling.
  - Includes tile-edge steering correction near walls.
- Time acceleration ramps from `1.5x` to `4x` over about 2 seconds while ACCEL input is held; it adds substeps to each fixed tick.
- Mouse acceleration requires left-button press-down on the player before hold is considered valid.
- Hovering the cursor over the player (without pressing left button) displays static `>> 4x` near the player.
- `check_interactions(...)`
  - Handles pickups, rescue boarding, car destruction, and win/loss logic.
  - Builds a per-frame `InteractionContext` so helper calls share actor refs,
    interaction radii, localized HUD text, and tile-query helpers.
- `update_survivors(...)`
  - Survivor/buddy following and obstacle-aware movement.
- `handle_survivor_zombie_collisions(...)`
  - Survivor-zombie contact outcomes and conversion handling.
- `update_footprints(...)`
  - Footprint recording and expiration.
  - No footprints are recorded while player is in-car or inside
    puddle cells.
  - Entering a no-footprint segment resets trail continuity
    (`last_footprint_pos` break), so a later footprint starts a new segment.

- Tracker loss handling (tracker zombies and tracker dogs):
  - In out-of-sight tracking, if no footprint newer than current tracked
    timestamp appears within timeout, tracker marks trail as lost and wanders.
  - On loss, tracker stores ignore boundary at the last tracked footprint
    timestamp.
  - Future re-lock must satisfy `footprint.time > ignore_boundary`.
  - No extra fixed re-lock delay is currently applied beyond the
    `ignore_boundary` time gate.
  - This prevents returning to already-lost older trail while allowing
    accidental re-acquisition ahead of the gap.
  - On wander entry, nearby player context can set initial wander heading
    toward player within configured wander-heading ranges.

## Fuel Mode Flows

- `REFUEL_CHAIN`:
  - Empty can pickup -> fuel station refuel -> full fuel state.
  - Station contact without empty can shows hint and sets target.
- `FUEL_CAN`:
  - Direct pickup to full fuel state.
- Any fuel-state transition clears existing fuel hints.

## Contact-Memory Guide Arrows

- Goal:
  - Optional player-support feature that remembers contacted objective points and
    shows subtle directional arrows to those remembered locations.
- Settings:
  - New dedicated setting (not merged into existing `car_hint`).
  - Default is `OFF`.
- Tracked targets:
  - Car and buddy are always eligible.
  - Fuel station is also eligible on stages where it appears.
  - Fuel station arrow is hidden while the player is carrying a full fuel can.
- Registration timing:
  - Register at interaction success events (not raw collision overlap).
  - Records keep target identity and anchor position.
- Runtime target resolution:
  - Buddy uses live position each frame while the record is valid.
  - Car/fuel-station use remembered anchor positions.
- Multiple records:
  - If multiple targets are registered, render one marker per record.
- Visibility and priority:
  - Contact markers are visible in both gameplay and paused gameplay views.
  - Marker style:
    - Buddy: hollow white circle marker.
    - Car/Fuel station: hollow subtle triangle marker.
  - If existing timed hint (`car_hint`) is currently visible, contact-memory arrows
    are hidden for that frame.
- Invalidation:
  - Remove record when the corresponding target is removed/replaced (despawn, death,
    respawn replacement).
  - Car records are removed when that car is successfully boarded/claimed.
  - Buddy offscreen-rescue relocation keeps the existing record.
- Reset scope:
  - Reset all records on game over.
  - Retry starts fresh (no carry-over).

## Endurance and Ambient

- `update_endurance_timer(...)` manages endurance progress and dawn transition.
- `carbonize_outdoor_zombies(...)` handles dawn event effects.
- `sync_ambient_palette_with_flashlights(...)` keeps palette in sync with flashlight state.

## Buddy Stage Win Condition

Win requires both:

- Escape condition:
  - With cars: reach outside while driving.
  - Carless endurance stage: after dawn, reach outside on foot.
- Buddy condition:
  - `buddy_onboard + nearby_following_buddies >= buddy_required_count`.

## Background music

The title and settings share track 3. Track 1 loops throughout gameplay,
including pauses. Boarding and leaving vehicles do not affect playback.
Game over and exit stop playback.
Headless runs skip audio. The packaged MP3 files in `assets/music` are
48 kHz stereo at 160 kbps, decoded by miniaudio.

Settings and Pause share the BGM control. Left and Right change the volume
in 10% steps from 0% to 100%. The default is 30%. Settings saves on exit
and Pause saves each change to `audio.bgm_volume`.
M toggles mute across screens, as does clicking the speaker in either menu.
Mute lasts for the current session and preserves playback position and volume.
During play, the M shortcut appears above the Shift/R1 hint. While muted,
a crossed-out speaker appears to the right of the unmute hint.
The title shows the muted speaker in the upper-right corner. Settings uses
the speaker in the volume row. Neither menu shows a shortcut hint for M.
