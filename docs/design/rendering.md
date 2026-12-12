# Rendering

## Fire/Metal Floor Rendering

- Fire floor visual:
  - Fire floor tiles are rendered as an animated floor feature.
  - Animation uses a 3-frame loop.
- Metal floor visual:
  - `metal_floor_cells` are rendered as a distinct industrial floor tile.
  - Behavior remains identical to normal floor; this is a visual transition layer
    around fire floor regions.
- Puddle floor visual:
  - Puddle tiles render additive ripple rings.
  - Puddle animation uses a 12-frame loop.
  - Timing is aligned so one puddle loop matches four fire-floor loops
    (fire: `3 frames x 4`, puddle: `12 frames x 1`).
- Draw-order intent:
  - Fire/metal/puddle floor rendering is handled in world-tile pass, before entities and fog.

Supporting modules:
- `src/zombie_escape/render_assets.py` (procedural sprite/icon construction used by renderers and UI)
- `src/zombie_escape/colors.py` (palette selection and ambient color policy)

## Wall Damage Visuals

- `Wall`, `RubbleWall`, and `SteelBeam` use shared wall-damage overlay logic.
- Wall base colors darken as health drops (same direction as steel-beam damage darkening).
- Damage marks are crack-texture overlays, not random per-frame marks.
- Crack strokes are generated deterministically from a fixed seed and cached.
- Runtime draw path reuses cached step overlays (size/seed/step keyed) instead of regenerating
  crack geometry each frame.

## Floor Ruin Dressing

- Normal floor tiles render subtle ruin dressing overlays (dust specks, debris chips, rare screw/metal bits).
- Placement is precomputed once at stage/layout generation time and stored per cell.
- Cell density is `0.15 * Stage.wall_rubble_ratio` (0% when ratio is `0`, 15% when ratio is `1.0`).
- Overlay tiles are prebuilt/cached by size/base-color/tier/variant key.
- Clutter density is intentionally higher near outer edges and lower toward central walk lanes.
- Runtime rendering path only checks precomputed decoration cells and blits overlays.
- Normal floor and fall-spawn floor tiles also draw a subtle stage-number barcode marker.
- Barcode format is a compact 1D custom pattern:
  - Start marker: `**_`
  - End marker: `_**`
  - Data bits: `0 -> _*`, `1 -> *_`
  - One parity bit is appended at the end.
- Barcode is drawn at the tile's lower-right corner with low alpha and short height (2px),
  intended as a quiet decorative cue rather than a dominant UI element.
- Very bright white tiles used in export/studio contexts are skipped for barcode overlay.

## Render Pipeline (`render/core.py`)

`draw(...)` performs rendering in this order:

1. Fill background with ambient color.
2. Draw floor/playfield patterns.
3. Draw pitfall visuals (depth, gradients, cut surfaces).
4. Apply concrete texture, ambient lighting and flashlight beam, then compose shadows.
5. Draw fading footprints.
6. Draw raised walls, vehicles, figures and item sprites.
7. Draw variant markers (tracker/wall-hugger/lineformer/solitary visuals).
8. Draw hint arrow.
9. Draw a smoothed copy of the cached fog overlay.
10. Project the scene onto the 400×300 screen, then draw the HUD and objective text.

### Perspective camera

The gameplay camera tracks the player or mounted vehicle at a fixed 36° pitch.
`render/perspective.py` caches floor intersections for the screen pixels.
Elevated faces project back onto that floor along the same camera rays. Mouse
steering uses `ground_offset` to recover a direction in world coordinates.
`WORLD_VIEW_SCALE` sets the camera distance and scales the live fog overlay
and hint ring together. At 1.2, each screen axis covers 20% more ground
than at the baseline distance of 580 units. Cached fog files stay unchanged.
The overview projects the four viewport corners onto the map. A white outline shows the camera footprint, warm shading marks the lit area, and dark blue marks ground beyond the light. At dawn the entire footprint is lit.
The preview below uses a staged encounter on Stage 4 with two flashlights.

![Perspective gameplay preview](../../imgs/perspective.png)

`render/figure.py` draws articulated models for the player, survivors and normal
zombies. Special zombies retain directional sprites and their identifying
markers. Walls render first to keep threats and pickups visible behind cover.
Collision geometry, map overviews and studio image exports remain in plan view.

### Fog Notes

- Fog overlay generation (`render/fog.py`) now uses a 16x16 Bayer matrix for
  hatch thresholding.
- Fog edge quality is improved by rendering fog overlays at
  `FOG_LAYER_AA_SCALE` resolution, then downsampling to gameplay resolution.
- Fade, hatch, and edge-feather alpha generation are numpy-based for faster
  precomputation.

`core.py` delegates concrete rendering work to split modules:
- `render/world_tiles.py`
- `render/entity_layer.py`
- `render/fog.py`
- `render/fx.py`
- `render/text_overlay.py`
- `render/shadows.py`
- `render/hud.py`

## Layering

- Sprite layering is driven by `LAYER_*` constants.
- Outside-area entities generally skip shadow rendering.
- Entity shadows are rendered in one pass with a uniform alpha policy.
  Sprites that define `shadow_radius` are included; there is no per-entity-type
  shadow alpha override in `core.py`.
- Jumping entities draw detached/offset shadows for airborne feel.

## HUD

- Status bar shows settings flags, stage index, and seed.
- Zombie debug summary is built once (`build_zombie_debug_counts_text`) and rendered
  via `_draw_status_bar` in both gameplay and overview paths.
- Debug lineformer display includes real-entity and marker totals.
- Lineformer followers share the head’s 3D figure and extended red right arm. The renderer caches eight walking poses per direction and sorts each follower by its foot position.
- Tracker zombie dogs use a baked nose-line marker in their directional sprites
  (not a separate post-sprite overlay pass).
- Timed messages support alignment mode and stay readable during fade transitions.

## 2D Variant Marker Sprite Strategy

- Zombie variant markers are selected from prebuilt directional sprite caches
  (instead of per-frame overlay drawing).
- Wall-hugger marker states are modeled as three discrete states:
  `none`, `right-hand`, `left-hand`.
- Lineformer arm direction is quantized to 32 bins and selected by
  `(facing_bin, target_bin)` key.
- Tracker/solitary markers are treated as static per-facing overlays and baked
  into directional images.

## Fog Cache File

- Add an offline fog-cache tool that precomputes data close to runtime fog
  overlays and writes it to a file.
- Target profiles are `DARK0`, `DARK1`, `DARK2`, and `DARK3`.
- Cache payload stores a PNG alpha plane for the `combined` fog layer;
  runtime reconstructs `Surface` objects from loaded alpha data.
- Runtime first tries bundled resource cache files
  (`assets/fog_cache/fog_<profile>_combined.v<format>.png`) for
  each profile, then user cache.
- Startup check requires all fog cache profiles to load successfully before
  entering the title screen.
- In normal game execution, fog overlays are expected to come from loaded cache
  files; no title/gameplay prewarm generation path is used.
- Format/version compatibility is controlled by versioned filenames
  (e.g. `.v1.png`).

## Overviews (`overview.py`)

- `draw_level_overview()`: core full-map drawing pass (terrain, entities, zombies).
- `draw_debug_overview()`: scaled full-map visualization with camera frame and status bar.
- Game-over overview and debug overview share the same `draw_debug_overview()`
  rendering path.
- Puddle cells are drawn as simple circular markers (not animated ripple rings)
  for readability at reduced scale.
