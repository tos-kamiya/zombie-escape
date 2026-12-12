# Entities

## Core Non-Zombie Entities

Bots, materials, plants, pickups, walls, and steel beams create their collision rectangles without constructing surfaces. Robot frames reflect the current direction and indicator mode. Fixed items build sprites on first access. Damage and palette changes invalidate cached wall textures, which are rebuilt on the next draw.

Player and survivor movement updates logical bounds for facing, jumping, and bot overlap. Player widths preserve the original 32 directional silhouettes. Car bounds use the rotated vehicle dimensions. Reading `image` selects a shared frame using current state, including infection and vehicle damage. Movement and repairs do not load or modify surfaces.

- `Player`: primary controlled entity when not in car.
- `Car`: alternate control target with health and passenger behavior.
- `Survivor`: rescue NPC; `is_buddy=True` marks buddy role.
- `PatrolBot`: moving hazard/support object with programmable turning behavior.
- `Wall` / `RubbleWall` / `SteelBeam`: collision and destruction-capable obstacles.
- Item entities: `FuelCan`, `EmptyFuelCan`, `FuelStation`, `Flashlight`, `Shoes`.
- Trap entity: `SpikyPlant`.

## Zombie Entities

Zombie, ZombieDog, and TrappedZombie use fixed simulation bounds independent of sprite loading. Facing changes preserve the rectangle. Their read-only `image` properties delegate to `render/zombie_visuals.py` on demand. Variant markers, paralysis blinking, and carbonization use shared cached frames. Treat these surfaces as immutable and copy before drawing on them.

- `Zombie`: variant-driven movement via strategy function.
- `ZombieDog`: directional sprite set with head-focused collision behavior.
- Both support durability + decay over time.

## Shared Rules

- 16-direction facing (22.5-degree steps) for character-like entities.
- Human-like sprites share cached directional textures.
- Player and buddy render with arm markers; survivors/zombies do not.
- Buddy can damage interior walls/steel beams when colliding.
- Player wall collision can split wall damage across overlapping collided walls
  in the same contact frame.
- Player and buddy wall-damage targeting uses an 8-direction jitter probe
  queue (shuffled/refilled) to avoid directional bias at float-to-cell
  boundaries.
- Off-screen survivor/buddy zombie contact triggers respawn behavior.
- Car and patrol bot wall-overlap resolution uses shared
  `separate_circle_from_walls(...)` from `entities/movement.py`.
  - Car parameters prioritize visible bounce (`scale=2.1`,
    `first_extra_clearance=6.0`) and fall back to `last_safe_pos` if still stuck.
  - Patrol bot parameters prioritize conservative correction (`scale=1.0`,
    no extra clearance) and fall back to its current position if still stuck.
- Player/survivor/buddy/zombie/zombie-dog wall-equivalent collision now uses a
  shared position-based separation pass
  (`separate_circle_from_blockers(...)` in `entities/movement_helpers.py`).
  - Collision blockers include wall sprites and grid blockers such as
    `layout.material_cells`.
  - This model resolves penetration from current geometry relation (not only
    from per-axis rollback decisions).

## Footprints

- Stored as pixel coordinates plus visibility/lifetime fields.
- Tracking zombies can use invisible footprints for scent-following.
- Footprint generation is disabled while player is in car and while player is
  inside puddle cells.
- Entering those no-footprint segments is treated as trail-segment
  break for tracker progression.

## PatrolBot

- Circular body, speed at half of player base speed.
- Changes direction on wall/pitfall/puddle/bot/car collision.
- Reverses at outside area boundaries.
- Can stun/slow interactions via electrified-cell updates.
- While the bot is stopped due to overlap with player/humanoids, the player can set
  its direction only after a neutral-input frame and then a directional input.
- Turn pattern cycles through right/left blocks (`TF`, `TTFF`, ...).

## Moving Floor

- Four fixed directions (`^`, `v`, `<`, `>`).
- Affects player, survivors, buddy, zombies, dogs, patrol bots, and cars.
- Applies additive velocity; does not cancel player input or AI decisions.
- Can be specified by explicit cells and/or rectangular zones.

## Spiky Plant

- Fixed trap centered in a cell.
- Captures zombies/zombie dogs into immobile trapped variants.
- Trapped entities remain threats and continue decay.
- Humanoids/cars can pass through but get heavy speed penalty.
- Car contact destroys the plant and applies minor car damage.

## Puddles

- Terrain-only slow tile (`w`), not a sprite.
- Applies movement speed factor while on puddle cells.
- Spiky plant slow has higher priority than puddle slow.
- Patrol bots treat puddle cells as blocked terrain (cannot enter).
- In gameplay render, visualized with animated ripple-ring tiles.
- In overview render, visualized as a simple circle marker for readability.
- Puddle cells suppress footprint recording, so long puddle crossings
  can create scent gaps for tracker zombies.

## Floor Ruin Dressing

- This is a floor-render decoration feature, not an entity type.
- Visuals (`dust`, `debris`, `screw/metal bits`) are documented in
  `docs/design/rendering.md`.
- Stage-number barcode marks on normal/fall-spawn floor tiles are part of the same
  visual-only floor dressing layer.
- Scope is visual-only; no collision, movement, or gameplay-state behavior
  changes.
