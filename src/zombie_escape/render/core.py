from __future__ import annotations

import math
from typing import Any

from ..colors import YELLOW, get_environment_palette
from ..engine import gfx
from ..engine.rect import Rect
from ..entities.base import RectSprite
from ..entities.walls import RubbleWall, SteelBeam, Wall
from ..models import FuelProgress, GameData
from ..render_assets import RenderAssets
from ..render_assets.common import ANGLE_STEP
from ..render_constants import ANGLE_BINS, WORLD_VIEW_SCALE
from .entity_layer import _draw_fuel_indicator
from .figure import LineFollower
from .fog import _draw_fog_of_war
from .fx import (
    _draw_decay_fx,
    _draw_fade_in_overlay,
    _draw_falling_fx,
    _draw_puddle_splash_fx,
)
from .hud import (
    _build_objective_lines,
    _draw_endurance_timer,
    _draw_hint_indicator,
    _draw_inventory_icons,
    _draw_objective,
    _draw_status_bar,
    _draw_survivor_messages,
    _draw_time_accel_indicator,
    _draw_timed_message,
    _get_fog_scale,
)
from .perspective import (
    BOT_DECK_HEIGHT,
    GroundCamera,
    draw_object,
    light_floor,
    perspective,
    raised,
)
from .shadows import (
    _draw_wall_shadows,
    _get_shadow_layer,
    draw_entity_shadows_by_mode,
)
from .text_overlay import (
    blit_message,
    blit_message_wrapped,
    blit_text_wrapped,
    draw_pause_overlay,
    wrap_text,
)
from .world_tiles import _draw_footprints, _draw_play_area, fill_outside_ground

__all__ = [
    "blit_message",
    "blit_message_wrapped",
    "blit_text_wrapped",
    "draw",
    "draw_pause_overlay",
    "wrap_text",
]


_FIGURE_LOD1_DIST_SQ = 90 * 90
_FIGURE_LOD2_DIST_SQ = 140 * 140
# Zombies thrust their arms forward only near the focus (screen px): fully
# within the near distance, hanging beyond the far one, blended in between.
ZOMBIE_ARM_REACH_NEAR = 45
ZOMBIE_ARM_REACH_FAR = 75


def zombie_arm_reach(dist: float) -> float:
    """Arm reach (0..1) of a zombie ``dist`` screen px from the focus."""
    span = ZOMBIE_ARM_REACH_FAR - ZOMBIE_ARM_REACH_NEAR
    return max(0.0, min(1.0, (ZOMBIE_ARM_REACH_FAR - dist) / span))


def draw(
    assets: RenderAssets,
    screen: gfx.Surface,
    game_data: GameData,
    *,
    config: dict[str, Any],
    hint_target: tuple[int, int] | None = None,
    contact_hint_targets: list[tuple[str, tuple[int, int]]] | None = None,
    hint_color: tuple[int, int, int] | None = None,
    fps: float | None = None,
) -> None:
    hint_color = hint_color or YELLOW
    state = game_data.state
    player = game_data.player
    if player is None:
        raise ValueError("draw requires an active player on game_data")

    stage = game_data.stage
    outside_cells = game_data.layout.outside_cells
    all_sprites = game_data.groups.all_sprites
    has_fuel = state.fuel_progress == FuelProgress.FULL_CAN
    has_empty_fuel_can = state.fuel_progress == FuelProgress.EMPTY_CAN
    flashlight_count = state.flashlight_count
    active_car = game_data.car if game_data.car and game_data.car.alive() else None
    mounted_vehicle = player.mounted_vehicle
    player_in_active_car = active_car is not None and mounted_vehicle is active_car
    if mounted_vehicle is not None and mounted_vehicle.alive():
        fov_target = mounted_vehicle
    elif player.in_car and game_data.car and game_data.car.alive():
        # Legacy fallback while call sites migrate from `in_car`.
        fov_target = game_data.car
        player_in_active_car = True
    else:
        fov_target = player

    display = screen
    view = perspective(display.get_size())
    screen = view.floor
    camera = GroundCamera(fov_target.rect.center, screen.get_size())
    floor_rect = screen.get_rect()
    fov_cx, fov_cy = floor_rect.center
    fog_active = not (stage and stage.endurance_stage and state.dawn_ready)
    fog_radius: int | None = None
    fog_rect: Rect | None = None
    if fog_active:
        fog_radius = (
            math.ceil(
                assets.fov_radius
                * _get_fog_scale(assets, flashlight_count)
                * WORLD_VIEW_SCALE
            )
            + 10
        )
        fog_rect = Rect(
            fov_cx - fog_radius,
            fov_cy - fog_radius,
            fog_radius * 2,
            fog_radius * 2,
        ).clip(floor_rect)

    palette = get_environment_palette(state.ambient_palette_key)
    fill_outside_ground(screen, camera.apply_rect, game_data.cell_size, palette.outside)
    stage_number = 0
    if stage is not None:
        digits = "".join(ch for ch in stage.id if ch.isdigit())
        if digits:
            stage_number = int(digits)

    play_view_world = (
        Rect(
            camera.viewport.x + fog_rect.x,
            camera.viewport.y + fog_rect.y,
            fog_rect.w,
            fog_rect.h,
        )
        if fog_rect is not None
        else camera.viewport.copy()
    )
    area_xs, area_ys, area_xe, area_ye, _ = _draw_play_area(
        screen,
        camera.apply_rect,
        play_view_world,
        assets,
        palette,
        game_data.layout.field_rect,
        outside_cells,
        game_data.layout.fall_spawn_cells,
        game_data.layout.pitfall_cells,
        game_data.layout.fire_floor_cells,
        game_data.layout.metal_floor_cells,
        game_data.layout.puddle_cells,
        game_data.layout.moving_floor_cells,
        game_data.layout.floor_ruin_cells,
        state.electrified_cells,
        game_data.cell_size,
        stage_number,
        elapsed_ms=int(state.clock.elapsed_ms),
        flashlight_count=flashlight_count,
    )
    light_floor(
        view,
        camera,
        game_data.cell_size,
        getattr(fov_target, "facing_bin", None) if flashlight_count else None,
        bare_cells=game_data.layout.pitfall_cells | outside_cells,
        slab_area=camera.apply_rect(
            Rect(
                area_xs * assets.internal_wall_grid_snap,
                area_ys * assets.internal_wall_grid_snap,
                (area_xe - area_xs) * assets.internal_wall_grid_snap,
                (area_ye - area_ys) * assets.internal_wall_grid_snap,
            )
        ),
        visible_rect=fog_rect,
    )
    shadows_enabled = config.get("visual", {}).get("shadows", {}).get("enabled", True)
    if shadows_enabled:
        dawn_shadow_mode = bool(stage and stage.endurance_stage and state.dawn_ready)
        lsp = (
            None
            if dawn_shadow_mode
            else (fov_target.rect.center if fov_target else None)
        )
        light_source_pos: tuple[float, float] | None = (
            (float(lsp[0]), float(lsp[1])) if lsp is not None else None
        )
        shadow_layer = _get_shadow_layer(screen.get_size())
        shadow_rect = fog_rect if fog_rect is not None else floor_rect
        shadow_layer.fill((0, 0, 0, 0), shadow_rect)
        drew_shadow = _draw_wall_shadows(
            shadow_layer,
            camera.apply_rect,
            wall_cells=game_data.layout.wall_cells,
            steel_beam_cells=game_data.layout.steel_beam_cells,
            outer_wall_cells=game_data.layout.outer_wall_cells,
            cell_size=game_data.cell_size,
            light_source_pos=light_source_pos,
            clip_rect=shadow_rect,
        )
        drew_shadow |= draw_entity_shadows_by_mode(
            shadow_layer,
            camera.apply_rect,
            all_sprites,
            dawn_shadow_mode=dawn_shadow_mode,
            light_source_pos=light_source_pos,
            outside_cells=outside_cells,
            cell_size=game_data.cell_size,
            flashlight_count=flashlight_count,
            clip_rect=shadow_rect,
        )
        if drew_shadow:
            screen.blit(shadow_layer, shadow_rect.topleft, shadow_rect)
    _draw_footprints(
        screen,
        camera.apply_rect,
        assets,
        state.footprints,
        config=config,
        now_ms=state.clock.elapsed_ms,
        visible_rect=fog_rect,
    )
    _draw_puddle_splash_fx(
        screen,
        camera.apply_rect,
        state.puddle_splashes,
        state.clock.elapsed_ms,
    )
    bounds = floor_rect.inflate(100, 100)
    vx, vy = camera.viewport.x, camera.viewport.y
    if fog_radius is not None:
        wall_pad = fog_radius + game_data.cell_size + 48
        wall_left = fov_cx - wall_pad
        wall_right = fov_cx + wall_pad
        wall_top = fov_cy - wall_pad
        wall_bottom = fov_cy + wall_pad + 48
        actor_r = fog_radius + 44
        actor_r_sq = actor_r * actor_r
    else:
        wall_left = bounds.left
        wall_right = bounds.right
        wall_top = bounds.top
        wall_bottom = bounds.bottom
        actor_r_sq = 0
    visible: list[tuple[RectSprite | LineFollower, Rect]] = []
    for sprite in all_sprites:
        srect = sprite.rect
        sx = srect.x - vx
        sy = srect.y - vy
        if (
            sx + srect.width <= wall_left
            or sx >= wall_right
            or sy + srect.height <= wall_top
            or sy >= wall_bottom
        ):
            continue
        if fog_radius is not None and not isinstance(sprite, (Wall, SteelBeam)):
            dx = (sx + srect.width // 2) - fov_cx
            dy = (sy + srect.height // 2 - 18) - fov_cy
            if dx * dx + dy * dy > actor_r_sq:
                continue
        rect = Rect(sx, sy, srect.width, srect.height)
        if rect.colliderect(bounds):
            visible.append((sprite, rect))
    # Sort followers by their feet along with the head and other actors.
    for x, y, angle in game_data.lineformer_trains.iter_marker_draw_data(
        game_data.groups.zombie_group
    ):
        sx = round(x) - vx
        sy = round(y) - vy
        if fog_radius is not None:
            dx = sx - fov_cx
            dy = (sy - 18) - fov_cy
            if dx * dx + dy * dy > actor_r_sq:
                continue
        rect = Rect(sx, sy, 1, 1)
        if rect.colliderect(bounds):
            visible.append((LineFollower(round(angle / ANGLE_STEP) % ANGLE_BINS), rect))
    # Preserve the gameplay layers so foreground roofs never hide threats or pickups.
    # The focus is normally drawn last so it is never lost behind others; once
    # the game is over it takes its depth slot, letting a biting zombie wrap
    # its arms around the player in front.
    focus_on_top = not state.game_over
    visible.sort(
        key=lambda pair: (
            not isinstance(pair[0], (Wall, SteelBeam)),
            focus_on_top and pair[0] is fov_target,
            pair[1].centery,
        )
    )
    # Full-height walls drawn this frame, keyed by world top-left corner.
    solid_cells = {
        (entity.rect.x, entity.rect.y)
        for entity, _ in visible
        if isinstance(entity, Wall) and not isinstance(entity, RubbleWall)
    }
    for entity, rect in visible:
        if (
            entity is player
            and not player.is_jumping
            and any(
                bot.rect.collidepoint(player.rect.center)
                for bot in game_data.groups.patrol_bot_group
            )
        ):
            rect = raised(rect, BOT_DECK_HEIGHT, screen.get_rect().center)
        is_focus = entity is fov_target
        dx = rect.centerx - fov_cx
        dy = rect.centery - fov_cy
        dist_sq = dx * dx + dy * dy
        if is_focus:
            lod = 0
        elif dist_sq >= _FIGURE_LOD2_DIST_SQ:
            lod = 2
        elif dist_sq >= _FIGURE_LOD1_DIST_SQ:
            lod = 1
        else:
            lod = 0
        draw_object(
            screen,
            entity,
            rect,
            int(state.clock.elapsed_ms),
            solid_cells,
            outline=is_focus,
            lod=lod,
            arm_reach=zombie_arm_reach(math.sqrt(dist_sq)),
        )
        if entity is player and not (stage and stage.endurance_stage):
            _draw_fuel_indicator(
                screen,
                rect,
                has_fuel=has_fuel,
                has_empty_fuel_can=has_empty_fuel_can,
                mounted=mounted_vehicle is not None,
            )

    _draw_decay_fx(
        screen,
        camera.apply_rect,
        state.decay_effects,
    )

    _draw_falling_fx(
        screen,
        camera.apply_rect,
        state.falling_zombies,
        state.flashlight_count,
        state.dust_rings,
        state.clock.elapsed_ms,
    )

    _draw_hint_indicator(
        screen,
        camera,
        assets,
        player,
        hint_target,
        contact_hint_targets=contact_hint_targets,
        hint_color=hint_color,
        flashlight_count=flashlight_count,
    )
    fov_center_screen = screen.get_rect().center
    _draw_fog_of_war(
        screen,
        assets,
        game_data.fog,
        fov_center_screen,
        stage=stage,
        flashlight_count=flashlight_count,
        dawn_ready=state.dawn_ready,
    )

    view.present(display)
    screen = display
    objective_lines = _build_objective_lines(
        stage=stage,
        state=state,
        player=player,
        active_car=active_car,
        fuel_progress=state.fuel_progress,
        buddy_merged_count=state.buddy_merged_count,
        buddy_required=stage.buddy_required_count if stage else 0,
    )
    if objective_lines:
        _draw_objective(objective_lines, screen=screen)
    _draw_inventory_icons(
        screen,
        assets,
        has_fuel=has_fuel,
        has_empty_fuel_can=has_empty_fuel_can,
        flashlight_count=flashlight_count,
        shoes_count=state.shoes_count,
        player_in_car=player_in_active_car,
        buddy_onboard=state.buddy_onboard,
        survivors_onboard=state.survivors_onboard,
        passenger_capacity=state.survivor_capacity,
    )
    _draw_survivor_messages(screen, assets, list(state.survivor_messages))
    _draw_endurance_timer(screen, assets, stage=stage, state=state)
    _draw_time_accel_indicator(screen, assets, stage=stage)
    _draw_status_bar(
        screen,
        assets,
        config,
        stage=stage,
        seed=state.seed,
        debug_mode=state.debug_mode,
        zombie_group=game_data.groups.zombie_group,
        lineformer_marker_count=game_data.lineformer_trains.total_marker_count(),
        falling_spawn_carry=state.falling_spawn_carry,
        show_fps=state.show_fps,
        fps=fps,
    )

    _draw_fade_in_overlay(screen, state)
    _draw_timed_message(
        screen,
        assets,
        message=state.timed_message,
        elapsed_play_ms=state.clock.elapsed_ms,
    )
