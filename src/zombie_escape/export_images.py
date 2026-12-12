from __future__ import annotations

import math
import random
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType

import pygame

from .colors import STUDIO_AMBIENT_PALETTE_KEY, get_environment_palette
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
    ReinforcedWall,
    RubbleWall,
    Shoes,
    SpikyPlant,
    SteelBeam,
    Survivor,
    Wall,
    Zombie,
    ZombieDog,
)
from .entities.base import RectSprite
from .entities.zombie_dog import ZombieDogVariant
from .entities_constants import (
    INTERNAL_WALL_BEVEL_DEPTH,
    STEEL_BEAM_HEALTH,
    ZOMBIE_RADIUS,
    MovingFloorDirection,
    ZombieKind,
)
from .gameplay.state import initialize_game_state
from .level_constants import DEFAULT_CELL_SIZE
from .models import FallingEntity, FuelProgress, Stage
from .render.entity_layer import _draw_entities
from .render.fx import _draw_falling_fx
from .render.perspective import Perspective, draw_object
from .render.shadows import _get_shadow_layer, draw_single_entity_shadow_by_mode
from .render.world_tiles import _draw_play_area, build_floor_ruin_cells
from .render_constants import (
    ANGLE_BINS,
    ENTITY_SHADOW_ALPHA,
    ENTITY_SHADOW_EDGE_SOFTNESS,
    build_render_assets,
)
from .screen_constants import SCREEN_HEIGHT, SCREEN_WIDTH
from .world_rect import WorldRect

__all__ = ["export_images", "preview_images"]

_EMPTY_MOVING_FLOOR_CELLS: Mapping[tuple[int, int], MovingFloorDirection] = (
    MappingProxyType({})
)


def _ensure_pygame_ready() -> None:
    if not pygame.get_init():
        pygame.init()
    if not pygame.display.get_init():
        pygame.display.init()
    if pygame.display.get_surface() is None:
        flags = pygame.HIDDEN if hasattr(pygame, "HIDDEN") else 0
        pygame.display.set_mode((1, 1), flags=flags)


def _save_surface(surface: pygame.Surface, path: Path, *, scale: int = 1) -> None:
    if scale != 1:
        width, height = surface.get_size()
        surface = pygame.transform.scale(surface, (width * scale, height * scale))
    path.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(path))


def _studio_grid_size(cell_size: int) -> tuple[int, int]:
    cols = max(3, math.ceil(SCREEN_WIDTH / cell_size) + 2)
    rows = max(3, math.ceil(SCREEN_HEIGHT / cell_size) + 2)
    return cols, rows


def _build_studio_stage(cell_size: int) -> Stage:
    cols, rows = _studio_grid_size(cell_size)
    return Stage(
        id="studio",
        name_key="studio",
        description_key="studio",
        available=False,
        cell_size=cell_size,
        grid_cols=cols,
        grid_rows=rows,
        zombie_normal_ratio=1.0,
    )


def _build_studio_game_data(cell_size: int):
    stage = _build_studio_stage(cell_size)
    game_data = initialize_game_state(stage)
    state = game_data.state
    state.ambient_palette_key = STUDIO_AMBIENT_PALETTE_KEY
    state.fuel_progress = FuelProgress.NONE
    state.flashlight_count = 0
    state.shoes_count = 0
    state.timed_message = None
    state.fade_in_started_at_ms = None
    state.show_fps = False
    state.debug_mode = False
    state.clock.elapsed_ms = 0
    state.falling_zombies = []
    state.dust_rings = []
    state.decay_effects = []
    state.footprints = []
    return game_data


def _center_camera(camera: object, target_rect: pygame.Rect | WorldRect) -> None:
    dummy = RectSprite()
    dummy.rect = WorldRect(*target_rect)
    camera.update(dummy)


def _render_studio_snapshot(
    *,
    cell_size: int,
    target_rect: pygame.Rect | WorldRect,
    sprites: Sequence[RectSprite] = (),
    pitfall_cells: Collection[tuple[int, int]] = (),
    fire_floor_cells: Collection[tuple[int, int]] = (),
    fall_spawn_cells: Collection[tuple[int, int]] = (),
    moving_floor_cells: Mapping[
        tuple[int, int], MovingFloorDirection
    ] = _EMPTY_MOVING_FLOOR_CELLS,
    puddle_cells: Collection[tuple[int, int]] = (),
    falling_zombies: Sequence[FallingEntity] = (),
    enable_shadows: bool = False,
    ambient_palette_key: str | None = STUDIO_AMBIENT_PALETTE_KEY,
    wall_rubble_ratio: float | None = None,
    stage_number: int = 0,
) -> pygame.Surface:
    game_data = _build_studio_game_data(cell_size)
    game_data.state.ambient_palette_key = ambient_palette_key
    assets = build_render_assets(cell_size)
    screen = pygame.Surface(
        (assets.screen_width, assets.screen_height), pygame.SRCALPHA
    )

    layout = game_data.layout
    layout.pitfall_cells = set(pitfall_cells)
    layout.fire_floor_cells = set(fire_floor_cells)
    layout.metal_floor_cells = set()
    layout.fall_spawn_cells = set(fall_spawn_cells)
    layout.moving_floor_cells = dict(moving_floor_cells)
    layout.puddle_cells = set(puddle_cells)
    resolved_rubble_ratio = (
        float(wall_rubble_ratio)
        if wall_rubble_ratio is not None
        else float(game_data.stage.wall_rubble_ratio)
    )
    floor_ruin_candidates = [
        (x, y)
        for y in range(layout.grid_rows)
        for x in range(layout.grid_cols)
        if (x, y) not in layout.outside_cells
        and (x, y) not in layout.pitfall_cells
        and (x, y) not in layout.fire_floor_cells
        and (x, y) not in layout.metal_floor_cells
        and (x, y) not in layout.puddle_cells
        and (x, y) not in layout.moving_floor_cells
    ]
    layout.floor_ruin_cells = build_floor_ruin_cells(
        candidate_cells=floor_ruin_candidates,
        rubble_ratio=resolved_rubble_ratio,
    )

    player = None
    for sprite in sprites:
        if isinstance(sprite, Player):
            player = sprite
        game_data.groups.all_sprites.add(sprite)
    if player is None:
        player = Player(-cell_size, -cell_size)
    game_data.player = player

    padding_x = max(1, round(target_rect.width * 0.3))
    padding_y = max(1, round(target_rect.height * 0.3))
    framing_rect = target_rect.inflate(padding_x, padding_y)

    _center_camera(game_data.camera, framing_rect)

    palette = get_environment_palette(game_data.state.ambient_palette_key)
    screen.fill(palette.outside)
    _draw_play_area(
        screen,
        game_data.camera.apply_rect,
        pygame.Rect(
            -game_data.camera.camera.x,
            -game_data.camera.camera.y,
            assets.screen_width,
            assets.screen_height,
        ),
        assets,
        palette,
        layout.field_rect,
        layout.outside_cells,
        layout.fall_spawn_cells,
        layout.pitfall_cells,
        layout.fire_floor_cells,
        layout.metal_floor_cells,
        layout.puddle_cells,
        layout.moving_floor_cells,
        layout.floor_ruin_cells,
        set(),
        game_data.cell_size,
        max(0, int(stage_number)),
        elapsed_ms=int(game_data.state.clock.elapsed_ms),
        flashlight_count=game_data.state.flashlight_count,
    )
    if enable_shadows:
        shadow_layer = _get_shadow_layer(screen.get_size())
        shadow_layer.fill((0, 0, 0, 0))
        light_offset = max(4, int(min(target_rect.width, target_rect.height) * 0.14))
        light_source_pos = (
            float(target_rect.centerx - light_offset),
            float(target_rect.centery + light_offset),
        )
        shadow_alpha = max(1, int(ENTITY_SHADOW_ALPHA * 2.2))
        drew_shadow = False
        for sprite in sprites:
            if not sprite.alive():
                continue
            shadow_radius_raw = getattr(sprite, "shadow_radius", None)
            if shadow_radius_raw is not None:
                shadow_radius = max(0, int(shadow_radius_raw))
            else:
                collision_radius = getattr(sprite, "collision_radius", None)
                if collision_radius is not None:
                    shadow_radius = max(1, int(float(collision_radius) * 1.2))
                else:
                    shadow_radius = max(
                        1, int(min(sprite.rect.width, sprite.rect.height) * 0.5 * 1.2)
                    )
            offset_scale = float(getattr(sprite, "shadow_offset_scale", 1.0))
            drew_shadow |= draw_single_entity_shadow_by_mode(
                shadow_layer,
                game_data.camera.apply_rect,
                entity=sprite,
                dawn_shadow_mode=False,
                light_source_pos=light_source_pos,
                outside_cells=layout.outside_cells,
                cell_size=game_data.cell_size,
                shadow_radius=shadow_radius,
                alpha=shadow_alpha,
                edge_softness=ENTITY_SHADOW_EDGE_SOFTNESS,
                offset_scale=offset_scale,
            )
        if drew_shadow:
            screen.blit(shadow_layer, (0, 0))
    if falling_zombies:
        game_data.state.falling_zombies = list(falling_zombies)
        _draw_falling_fx(
            screen,
            game_data.camera.apply_rect,
            game_data.state.falling_zombies,
            game_data.state.flashlight_count,
            game_data.state.dust_rings,
            int(game_data.state.clock.elapsed_ms),
        )
    _draw_entities(
        screen,
        [
            (entity, game_data.camera.apply_rect(entity.rect))
            for entity in game_data.groups.all_sprites
        ],
        player,
        has_fuel=(game_data.state.fuel_progress == FuelProgress.FULL_CAN),
        has_empty_fuel_can=(game_data.state.fuel_progress == FuelProgress.EMPTY_CAN),
        show_fuel_indicator=False,
    )

    screen_rect = pygame.Rect(game_data.camera.apply_rect(framing_rect))
    clipped = screen_rect.clip(
        pygame.Rect(0, 0, assets.screen_width, assets.screen_height)
    )
    if clipped.width <= 0 or clipped.height <= 0:
        return screen.copy()
    return screen.subsurface(clipped).copy()


def _center_target_rect(*, cell_size: int, cols: int, rows: int) -> pygame.Rect:
    studio_cols, studio_rows = _studio_grid_size(cell_size)
    center_cell_x = studio_cols // 2
    center_cell_y = studio_rows // 2
    left = (center_cell_x - cols // 2) * cell_size
    top = (center_cell_y - rows // 2) * cell_size
    return pygame.Rect(left, top, cols * cell_size, rows * cell_size)


def _build_fall_spawn_cells_for_rect(
    target_rect: pygame.Rect, *, cell_size: int
) -> set[tuple[int, int]]:
    x0 = target_rect.left // cell_size
    y0 = target_rect.top // cell_size
    x1 = target_rect.right // cell_size
    y1 = target_rect.bottom // cell_size

    cells: set[tuple[int, int]] = set()
    for y in range(y0, y1):
        for x in range(x0, x1):
            local_x = x - x0
            local_y = y - y0
            # Sparse pattern so floor decoration differences are visible.
            if (local_x + local_y) % 5 == 0 or local_x % 7 == 0 and (local_y % 3) == 1:
                cells.add((x, y))
    return cells


def _render_floor_ruin_explainer(*, cell_size: int) -> pygame.Surface:
    cols = max(8, int((SCREEN_WIDTH * 0.55) // cell_size))
    rows = max(6, int((SCREEN_HEIGHT * 0.55) // cell_size))
    target_rect = _center_target_rect(cell_size=cell_size, cols=cols, rows=rows)

    normal = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=target_rect,
        fall_spawn_cells=set(),
        ambient_palette_key=None,
        wall_rubble_ratio=0.5,
    )
    with_fall_spawn = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=target_rect,
        fall_spawn_cells=_build_fall_spawn_cells_for_rect(
            target_rect, cell_size=cell_size
        ),
        ambient_palette_key=None,
        wall_rubble_ratio=0.5,
    )

    crop_w = max(8, round(normal.get_width() / 1.3))
    crop_h = max(8, round(normal.get_height() / 1.3))
    crop_rect = pygame.Rect(0, 0, crop_w, crop_h)
    crop_rect.center = normal.get_rect().center
    normal = normal.subsurface(crop_rect).copy()
    with_fall_spawn = with_fall_spawn.subsurface(crop_rect).copy()

    pygame.font.init()
    font = pygame.font.Font(None, 24)
    label_color = (220, 220, 220)
    bg = (24, 24, 24, 255)
    panel = (38, 38, 38, 255)

    margin = 12
    gap = 10
    label_h = 22
    width = margin * 2 + normal.get_width() * 2 + gap
    height = margin * 2 + label_h + normal.get_height()
    out = pygame.Surface((width, height), pygame.SRCALPHA)
    out.fill(bg)

    left_x = margin
    right_x = margin + normal.get_width() + gap
    image_y = margin + label_h

    pygame.draw.rect(
        out,
        panel,
        pygame.Rect(
            left_x - 1, image_y - 1, normal.get_width() + 2, normal.get_height() + 2
        ),
        width=1,
    )
    pygame.draw.rect(
        out,
        panel,
        pygame.Rect(
            right_x - 1,
            image_y - 1,
            with_fall_spawn.get_width() + 2,
            with_fall_spawn.get_height() + 2,
        ),
        width=1,
    )

    out.blit(normal, (left_x, image_y))
    out.blit(with_fall_spawn, (right_x, image_y))

    out.blit(font.render("Normal Floor", True, label_color), (left_x, margin))
    out.blit(font.render("Fall Spawn + Floor", True, label_color), (right_x, margin))
    return out


def _draw_t_screw(
    target: pygame.Surface,
    *,
    x: int,
    y: int,
    color: tuple[int, int, int, int],
    orientation: int,
) -> None:
    direction = orientation % 4
    if direction == 0:  # up
        pygame.draw.line(target, color, (x - 2, y - 2), (x + 2, y - 2), width=1)
        pygame.draw.line(target, color, (x, y - 2), (x, y + 2), width=1)
    elif direction == 1:  # right
        pygame.draw.line(target, color, (x + 2, y - 2), (x + 2, y + 2), width=1)
        pygame.draw.line(target, color, (x - 2, y), (x + 2, y), width=1)
    elif direction == 2:  # down
        pygame.draw.line(target, color, (x - 2, y + 2), (x + 2, y + 2), width=1)
        pygame.draw.line(target, color, (x, y - 2), (x, y + 2), width=1)
    else:  # left
        pygame.draw.line(target, color, (x - 2, y - 2), (x - 2, y + 2), width=1)
        pygame.draw.line(target, color, (x - 2, y), (x + 2, y), width=1)


def _render_floor_ruin_decorations_sample(*, cell_size: int) -> pygame.Surface:
    cols, rows = _studio_grid_size(cell_size)
    cell_x = cols // 2
    cell_y = rows // 2
    target_rect = pygame.Rect(
        max(0, cell_x - 2) * cell_size,
        max(0, cell_y - 2) * cell_size,
        cell_size * 4,
        cell_size * 4,
    )
    surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=target_rect,
        ambient_palette_key=None,
        wall_rubble_ratio=0.0,
    )
    rng = random.Random(20260301)
    palette = get_environment_palette(None)
    floor = palette.floor_primary
    wall = palette.inner_wall

    w, h = surface.get_size()
    pad = max(6, round(min(w, h) * 0.08))
    draw_rect = pygame.Rect(pad, pad, max(8, w - pad * 2), max(8, h - pad * 2))

    dark_dust = (
        max(0, floor[0] - 26),
        max(0, floor[1] - 26),
        max(0, floor[2] - 26),
        44,
    )
    light_dust = (
        min(255, floor[0] + 12),
        min(255, floor[1] + 12),
        min(255, floor[2] + 12),
        34,
    )
    for _ in range(10):
        px = rng.randrange(draw_rect.left, draw_rect.right)
        py = rng.randrange(draw_rect.top, draw_rect.bottom)
        surface.set_at((px, py), dark_dust if rng.random() < 0.68 else light_dust)

    for _ in range(3):
        cx = rng.randrange(draw_rect.left + 4, draw_rect.right - 4)
        cy = rng.randrange(draw_rect.top + 4, draw_rect.bottom - 4)
        chip_color = (
            max(0, int(wall[0] * rng.uniform(0.70, 0.90))),
            max(0, int(wall[1] * rng.uniform(0.70, 0.90))),
            max(0, int(wall[2] * rng.uniform(0.70, 0.90))),
            140,
        )
        base = rng.random() * math.tau
        angles = [
            base,
            base + rng.uniform(0.85, 2.15),
            base + rng.uniform(2.2, 4.7),
        ]
        radii = [rng.uniform(2.2, 5.2), rng.uniform(1.7, 4.9), rng.uniform(2.5, 5.8)]
        points = [
            (
                round(cx + math.cos(angle) * radius),
                round(cy + math.sin(angle) * radius),
            )
            for angle, radius in zip(angles, radii)
        ]
        if len({points[0], points[1], points[2]}) == 3:
            pygame.draw.polygon(surface, chip_color, points)

    screw_color = (140, 148, 160, 196)
    for i in range(2):
        sx = rng.randrange(draw_rect.left + 4, draw_rect.right - 4)
        sy = rng.randrange(draw_rect.top + 4, draw_rect.bottom - 4)
        _draw_t_screw(
            surface, x=sx, y=sy, color=screw_color, orientation=i + rng.randrange(0, 4)
        )

    return surface


def _studio_models(cell_size: int) -> dict[str, RectSprite]:
    palette = get_environment_palette(STUDIO_AMBIENT_PALETTE_KEY)
    player = Player(0, 0)
    player.input_active = True
    models: dict[str, RectSprite] = {
        "player": player,
        "buddy": Survivor(0, 0, is_buddy=True),
        "survivor": Survivor(0, 0, is_buddy=False),
    }
    for name, kind in (
        ("normal", ZombieKind.NORMAL),
        ("tracker", ZombieKind.TRACKER),
        ("wall", ZombieKind.WALL_HUGGER),
        ("lineformer", ZombieKind.LINEFORMER),
    ):
        zombie = Zombie(0, 0, kind=kind)
        if kind == ZombieKind.WALL_HUGGER:
            zombie.wall_hug_side = 1.0
            zombie.wall_hug_last_side_has_wall = True
        models[f"zombie-{name}"] = zombie
    for variant in ZombieDogVariant:
        dog = ZombieDog(0, 0, variant=variant)
        dog.nimble_tail_side = 1.0
        suffix = "" if variant == ZombieDogVariant.NORMAL else f"-{variant.value}"
        models[f"zombie-dog{suffix}"] = dog
    models["car"] = Car(0, 0)
    for actor in models.values():
        if isinstance(actor, (Player, Survivor, Zombie, ZombieDog, Car)):
            actor.facing_bin = ANGLE_BINS // 8
        if isinstance(actor, Survivor):
            actor.following = True
        if isinstance(actor, (Zombie, ZombieDog)):
            actor.last_move_dx = 1.0

    models.update(
        {
            "patrol-bot": PatrolBot(0, 0),
            "carrier-bot": CarrierBot(0, 0),
            "material": Material(0, 0),
            "spiky_plant": SpikyPlant(0, 0),
            "fuel-station": FuelStation(0, 0),
            "steel-beam": SteelBeam(0, 0, cell_size, palette=palette),
            "wall-inner": Wall(
                0,
                0,
                cell_size,
                cell_size,
                palette=palette,
                palette_category="inner_wall",
                bevel_depth=INTERNAL_WALL_BEVEL_DEPTH,
            ),
            "wall-outer": Wall(
                0,
                0,
                cell_size,
                cell_size,
                palette=palette,
                palette_category="outer_wall",
                bevel_depth=0,
            ),
            "wall-reinforced": ReinforcedWall(
                0, 0, cell_size, cell_size, palette=palette, health=STEEL_BEAM_HEALTH
            ),
            "wall-rubble": RubbleWall(0, 0, cell_size, cell_size, palette=palette),
        }
    )
    return models


def _portrait(view: Perspective, actor: RectSprite) -> pygame.Surface:
    floor = view.floor
    floor.fill((0, 0, 0, 0))
    rect = actor.rect.copy()
    rect.center = floor.get_rect().center
    if not isinstance(actor, (Wall, SteelBeam)):
        radius = getattr(actor, "shadow_radius", rect.width // 2)
        shadow = pygame.Rect(0, 0, 2 * radius, round(1.5 * radius))
        shadow.center = rect.center
        pygame.draw.ellipse(floor, (17, 21, 31, 65), shadow)
    draw_object(floor, actor, rect, 145)
    frame = pygame.Surface((160, 160), pygame.SRCALPHA)
    view.present(frame)
    bounds = frame.get_bounding_rect()
    limit = 126 if isinstance(actor, Wall) else 112
    scale = max(1, limit // max(bounds.size))
    if isinstance(actor, ZombieDog):
        scale = min(4, scale)  # Preserve the size contrast between breeds.
    image = pygame.transform.scale_by(frame.subsurface(bounds), scale)
    canvas = pygame.Surface((128, 128), pygame.SRCALPHA)
    canvas.blit(image, image.get_rect(center=(64, 64)))
    return canvas


def _export_models(out: Path, cell_size: int) -> list[Path]:
    # Keep the gameplay camera's opaque floor and cached surfaces untouched.
    view = Perspective((160, 160))
    view.floor = pygame.Surface(view.floor.get_size(), pygame.SRCALPHA)
    saved = []
    for name, actor in _studio_models(cell_size).items():
        path = out / f"{name}.png"
        _save_surface(_portrait(view, actor), path)
        saved.append(path)
    return saved


def preview_images(output_dir: Path) -> list[Path]:
    """Write candidate PNGs and a contact sheet outside the published directory."""
    _ensure_pygame_ready()
    saved = _export_models(output_dir, DEFAULT_CELL_SIZE)
    columns = 6
    sheet = pygame.Surface(
        (columns * 164 + 24, math.ceil(len(saved) / columns) * 168 + 24)
    )
    sheet.fill((223, 229, 236))
    font = pygame.font.Font(None, 20)
    for i, path in enumerate(saved):
        tile = pygame.Rect(16 + i % columns * 164, 16 + i // columns * 168, 156, 160)
        pygame.draw.rect(sheet, (249, 250, 252), tile, border_radius=8)
        image = pygame.image.load(str(path))
        sheet.blit(image, (tile.x + 14, tile.y + 3))
        label = font.render(path.stem, True, (36, 49, 68))
        sheet.blit(label, label.get_rect(center=(tile.centerx, tile.y + 141)))
    _save_surface(sheet, output_dir / "index.png")
    # Show the README character row at its published width on both GitHub themes.
    characters = ("player", "zombie-normal", "car", "buddy", "survivor")
    strip = pygame.Surface((100 * len(characters), 184))
    for row, background in enumerate(((255, 255, 255), (13, 17, 23))):
        strip.fill(background, (0, row * 92, strip.get_width(), 92))
        for column, name in enumerate(characters):
            portrait = pygame.image.load(str(output_dir / f"{name}.png"))
            icon = pygame.transform.smoothscale(portrait.premul_alpha(), (64, 64))
            strip.blit(
                icon,
                (column * 100 + 18, row * 92 + 14),
                special_flags=pygame.BLEND_PREMULTIPLIED,
            )
    _save_surface(strip, output_dir / "readme.png")
    return saved


def export_images(
    output_dir: Path, *, cell_size: int = DEFAULT_CELL_SIZE, output_scale: int = 4
) -> list[Path]:
    _ensure_pygame_ready()

    out = Path(output_dir)
    saved = _export_models(out, cell_size)

    cols, rows = _studio_grid_size(cell_size)
    center_x = (cols * cell_size) // 2
    center_y = (rows * cell_size) // 2
    cell_x = cols // 2
    cell_y = rows // 2

    fuel = FuelCan(center_x, center_y)
    fuel_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=fuel.rect,
        sprites=[fuel],
    )
    fuel_path = out / "fuel.png"
    _save_surface(fuel_surface, fuel_path, scale=output_scale)
    saved.append(fuel_path)

    empty_fuel_can = EmptyFuelCan(center_x, center_y)
    empty_fuel_can_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=empty_fuel_can.rect,
        sprites=[empty_fuel_can],
    )
    empty_fuel_can_path = out / "empty-fuel-can.png"
    _save_surface(empty_fuel_can_surface, empty_fuel_can_path, scale=output_scale)
    saved.append(empty_fuel_can_path)

    flashlight = Flashlight(center_x, center_y)
    flashlight_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=flashlight.rect,
        sprites=[flashlight],
    )
    flashlight_path = out / "flashlight.png"
    _save_surface(flashlight_surface, flashlight_path, scale=output_scale)
    saved.append(flashlight_path)

    shoes = Shoes(center_x, center_y)
    shoes_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=shoes.rect,
        sprites=[shoes],
    )
    shoes_path = out / "shoes.png"
    _save_surface(shoes_surface, shoes_path, scale=output_scale)
    saved.append(shoes_path)

    pitfall_rect = pygame.Rect(
        cell_x * cell_size,
        cell_y * cell_size,
        cell_size,
        cell_size,
    )
    pitfall_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=pitfall_rect,
        pitfall_cells={(cell_x, cell_y)},
    )
    pitfall_path = out / "pitfall.png"
    _save_surface(pitfall_surface, pitfall_path, scale=output_scale)
    saved.append(pitfall_path)

    fire_floor_rect = pygame.Rect(
        cell_x * cell_size,
        cell_y * cell_size,
        cell_size,
        cell_size,
    )
    fire_floor_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=fire_floor_rect,
        fire_floor_cells={(cell_x, cell_y)},
    )
    fire_floor_path = out / "fire-floor.png"
    _save_surface(fire_floor_surface, fire_floor_path, scale=output_scale)
    saved.append(fire_floor_path)

    fall_target = (center_x, center_y)
    falling = FallingEntity(
        start_pos=fall_target,
        target_pos=fall_target,
        started_at_ms=0,
        pre_fx_ms=0,
        fall_duration_ms=1000,
        dust_duration_ms=0,
        kind=None,
        mode="pitfall",
    )
    fall_rect = pygame.Rect(0, 0, ZOMBIE_RADIUS * 2, ZOMBIE_RADIUS * 2)
    fall_rect.center = fall_target
    falling_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=fall_rect,
        falling_zombies=[falling],
    )
    falling_path = out / "falling-zombie.png"
    _save_surface(falling_surface, falling_path, scale=output_scale)
    saved.append(falling_path)

    fall_zone_cell_x = max(0, min(cols - 4, cell_x - 2))
    fall_zone_cell_y = max(0, min(rows - 4, cell_y - 2))
    fall_zone_cells = {
        (fall_zone_cell_x + dx, fall_zone_cell_y + dy)
        for dx in range(4)
        for dy in range(4)
    }
    fall_zone_rect = pygame.Rect(
        fall_zone_cell_x * cell_size,
        fall_zone_cell_y * cell_size,
        cell_size * 4,
        cell_size * 4,
    )
    fall_zone_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=fall_zone_rect,
        fall_spawn_cells=fall_zone_cells,
    )
    fall_zone_path = out / "fall-zone.png"
    _save_surface(fall_zone_surface, fall_zone_path, scale=output_scale)
    saved.append(fall_zone_path)

    moving_floor_rect = pygame.Rect(
        cell_x * cell_size,
        cell_y * cell_size,
        cell_size,
        cell_size,
    )
    moving_floor_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=moving_floor_rect,
        moving_floor_cells={(cell_x, cell_y): MovingFloorDirection.RIGHT},
    )
    moving_floor_path = out / "moving-floor.png"
    _save_surface(moving_floor_surface, moving_floor_path, scale=output_scale)
    saved.append(moving_floor_path)

    puddle_cell_x = cell_x
    puddle_cell_y = cell_y
    puddle_rect = pygame.Rect(
        puddle_cell_x * cell_size,
        puddle_cell_y * cell_size,
        cell_size,
        cell_size,
    )
    puddle_padding = max(2, round(cell_size * 0.12))
    puddle_rect = puddle_rect.inflate(puddle_padding * 2, puddle_padding * 2)
    puddle_surface = _render_studio_snapshot(
        cell_size=cell_size,
        target_rect=puddle_rect,
        puddle_cells={(puddle_cell_x, puddle_cell_y)},
        ambient_palette_key=None,
    )
    puddle_path = out / "puddle.png"
    _save_surface(puddle_surface, puddle_path, scale=output_scale)
    saved.append(puddle_path)

    floor_ruin_decorations = _render_floor_ruin_decorations_sample(cell_size=cell_size)
    floor_ruin_decorations_path = out / "floor-ruin-decorations.png"
    _save_surface(
        floor_ruin_decorations, floor_ruin_decorations_path, scale=output_scale
    )
    saved.append(floor_ruin_decorations_path)

    return saved
