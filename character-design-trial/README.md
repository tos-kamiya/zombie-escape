# Character design trial

This directory contains isolated, code-generated character experiments. Nothing
here is loaded by the game at runtime.

Generate the comparison sheet from the repository root:

```bash
uv run -p .venv/bin/python character-design-trial/generate_character_preview.py
uv run -p .venv/bin/python character-design-trial/generate_character_preview_v2.py
```

The command writes `character_preview.png` beside the script. The sheet shows
four proposals for both the player and buddy:

- **A — Field kit:** readable head, torso, hands, and rear backpack.
- **B — Helmet:** a rounder, safer silhouette with a bright visor/front mark.
- **C — Jacket:** broad shoulders and a high-contrast jacket stripe.
- **D — Scout:** a compact body with a directional cap brim.

Each proposal is shown in eight directions at logical 1x size, enlarged with
nearest-neighbor scaling, and on representative floor tiles. Direction labels
follow screen coordinates: E is right and S is down.

`character_preview_v2.png` is a second study prompted by the first sheet looking
too abstract. It deliberately moves away from circular top-down tokens: the
head, tapered torso, arms, trousers, and feet are separate, while facing is
communicated by the face, limbs, cap, and equipment. It remains experimental
and does not alter collision geometry or runtime rendering.

`office_worker_preview.png` refines V2's civilian proposal around the story
setting: employees in shirts and trousers rather than field workers. Generate it
with:

```bash
uv run -p .venv/bin/python character-design-trial/generate_office_worker_preview.py
```

Skin, hair, identity accent, shirt, and trouser colors are explicit data near
the top of the script. The dark hair is restricted to the top of the head so it
does not read as a beard around the face at logical resolution.

Generate the selected A1 design as an enlarged 32-direction turnaround:

```bash
uv run -p .venv/bin/python character-design-trial/generate_a1_turntable.py
```

This writes `a1_turntable_360.png`. Angles use screen coordinates: 0° is east,
90° is south/front, 180° is west, and 270° is north/back.

## Blender prerender experiment

`blender_office_worker.py` creates the A1 worker as actual 3D parts and renders
the player and buddy from 32 directions. The orthographic camera remains fixed;
only the character root rotates around Blender's vertical Z axis.

```bash
/home/toshihiro/opt/blender-5.2.1-linux-x64/blender \
  --background \
  --python character-design-trial/blender_office_worker.py
```

The current rounded, high-angle, three-head anime experiment renders player-only
frames below `character-design-trial/blender-output-chibi/player/`.

To render the fixed player explicitly:

```bash
/home/toshihiro/opt/blender-5.2.1-linux-x64/blender --background \
  --python character-design-trial/blender_office_worker.py -- \
  --person player --output-dir character-design-trial/blender-output-chibi
```

The default Blender command now creates the colleague variant in
`character-design-trial/blender-output-colleague/`.

Render a female player variant (the fixed player remains unchanged):

```bash
/home/toshihiro/opt/blender-5.2.1-linux-x64/blender --background \
  --python character-design-trial/blender_office_worker.py -- \
  --person female --output-dir character-design-trial/blender-output-female
SDL_VIDEODRIVER=dummy uv run -p .venv/bin/python \
  character-design-trial/compose_blender_female_turntable.py
```

The female variant keeps the white shirt, blue ID lanyard, navy trousers,
camera, and proportions of the fixed player. It uses warm-brown short back
hair with a swept anime fringe and cheek-framing side locks, and is rendered
player-only in 32 directions.

Compose those frames into `blender_player_chibi_turntable.png` with:

```bash
SDL_VIDEODRIVER=dummy uv run -p .venv/bin/python \
  character-design-trial/compose_blender_turntable.py
```

## Low-cost zombie study

`blender_zombie.py` keeps the same three-head proportions and orthographic
camera, but reduces the enemy to coarse icospheres and flat material marks.
Hair, lanyard, badge, fingers, and separate wound geometry are omitted.
Green-gray skin, a blood-red shirt, relaxed symmetrical arms, and pale eyes keep the silhouette readable
after nearest-neighbor downscaling. The default is a 16-direction flat render,
half the direction count of the hero characters:

The feet are simple skin-colored barefoot chunks rather than separate shoes.

The normal type now has deliberately tiny palms; wall-crawling variants can
reuse the same arm construction while enlarging only the hand on the wall side.

```bash
/home/toshihiro/opt/blender-5.2.1-linux-x64/blender --background \
  --python character-design-trial/blender_zombie.py -- \
  --output-dir character-design-trial/blender-output-zombie
```

Use `--frames 8` for a cheaper prototype or `--style lit` for a shaded review.
The script is a design experiment and is not loaded by the game at runtime.

Compose the rendered frames into `blender_zombie_turntable.png` with:

```bash
SDL_VIDEODRIVER=dummy uv run -p .venv/bin/python \
  character-design-trial/compose_blender_zombie_turntable.py
```

The normal zombie is also exported at 32px for runtime use. Its 32 frames live
under `src/zombie_escape/assets/characters/zombie_low/` and are enlarged with
nearest-neighbor scaling by the game. Trapped zombies retain the procedural
outline path, while wall-hugging and other variant marks are added as runtime
overlays.

## Box-body player and colleague study

`blender_box_characters.py` is a separate experiment that applies the zombie's
plain cuboid torso to the player, female player, and colleague. The previous rounded
worker script and its images are kept unchanged. Render all three variants with:

The female box-body variant includes high-starting cheek-framing side locks and
the short nape from the existing female study; the floating fringe is omitted.

```bash
/home/toshihiro/opt/blender-5.2.1-linux-x64/blender --background \
  --python character-design-trial/blender_box_characters.py -- \
  --output-dir character-design-trial/blender-output-box
SDL_VIDEODRIVER=dummy uv run -p .venv/bin/python \
  character-design-trial/compose_blender_box_turntables.py
```
