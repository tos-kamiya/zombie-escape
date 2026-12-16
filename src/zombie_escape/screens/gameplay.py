from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import windowing
from ..colors import LIGHT_GRAY, RED, WHITE, YELLOW
from ..config import save_config
from ..engine import events as ev
from ..engine import gfx
from ..engine import keys as K
from ..engine.clock import Clock, delay, get_ticks
from ..engine.rect import Rect
from ..entities.base import RectSprite
from ..entities.walls import consume_wall_index_dirty
from ..font_utils import load_font, render_text_surface
from ..gameplay import (
    MapGenerationError,
    apply_passenger_speed_penalty,
    check_interactions,
    cleanup_survivor_messages,
    generate_level_from_blueprint,
    initialize_game_state,
    maintain_waiting_car_supply,
    nearest_waiting_car,
    place_empty_fuel_can,
    place_flashlights,
    place_fuel_can,
    place_fuel_station,
    place_shoes,
    process_player_input,
    schedule_timed_message,
    setup_player_and_cars,
    spawn_initial_carrier_bots_and_materials,
    spawn_initial_patrol_bots,
    spawn_initial_zombies,
    spawn_spiky_plants,
    spawn_survivors,
    sync_ambient_palette_with_flashlights,
    update_endurance_timer,
    update_entities,
    update_footprints,
)
from ..gameplay.constants import (
    INTRO_MESSAGE_DISPLAY_FRAMES,
    LAYER_ITEMS,
)
from ..gameplay.frame_pacing import FixedStepPacer
from ..gameplay.spawn import _alive_waiting_cars
from ..gameplay.state import frames_to_ms, ms_to_frames
from ..gameplay_constants import (
    CAR_HINT_DELAY_MS_DEFAULT,
    SURVIVAL_TIME_ACCEL_RAMP_MS,
    SURVIVAL_TIME_ACCEL_SUBSTEPS,
)
from ..input_utils import (
    ClickableMap,
    ClickTarget,
    CommonAction,
    InputHelper,
    KeyboardShortcut,
    MouseUiGuard,
    read_mouse_state,
)
from ..localization import get_font_settings
from ..localization import translate as tr
from ..models import FuelMode, FuelProgress, LayoutSpawnData, Stage
from ..music import Music
from ..overview import draw_debug_overview
from ..progress import record_stage_clear
from ..render import (
    blit_message_wrapped,
    draw,
    draw_pause_overlay,
)
from ..render.fog import get_shared_fog_cache, load_shared_fog_cache_from_files
from ..render.hud import build_time_accel_text
from ..render.perspective import ground_offset
from ..render_constants import (
    GAMEPLAY_FONT_SIZE,
    TIMED_MESSAGE_LEFT_X,
    TIMED_MESSAGE_TOP_Y,
    WORLD_VIEW_SCALE,
)
from ..rng import generate_seed, seed_rng
from ..screens import ScreenID, ScreenTransition
from ..windowing import nudge_window_scale, present, sync_window_size, toggle_fullscreen
from ..world_grid import build_wall_index
from .volume import VolumeControl, draw_mute_hint

if TYPE_CHECKING:
    import cProfile

    from ..render import RenderAssets


_MOUSE_STEERING_DEADZONE_SCALE = 2.0
_MOUSE_ACCEL_HOLD_SCALE = 1.2
_MOUSE_CURSOR_SHOW_MS = 1500
_MOUSE_CURSOR_MOVE_SHOW_DISTANCE_PX = 10
_MOUSE_STEERING_MIN_DEADZONE_PX = 2
_MOUSE_ACCEL_MIN_RADIUS_PX = 2
_PAUSE_HOTSPOT_COLOR = (48, 48, 48)
_PAUSE_HOTSPOT_HOVER_COLOR = (128, 128, 128)
_PAUSE_HOTSPOT_TRI_SIZE = 7


def _resolve_hint_target_type(
    *,
    stage: Stage,
    fuel_progress: FuelProgress,
    game_data: Any,
    player_mounted: bool,
    active_car: Any,
    report_internal_error_once: Callable[[str], None],
) -> str | None:
    if stage.fuel_mode == FuelMode.REFUEL_CHAIN:
        if fuel_progress < FuelProgress.EMPTY_CAN:
            if game_data.empty_fuel_can and game_data.empty_fuel_can.alive():
                return "empty_fuel_can"
            report_internal_error_once("missing_empty_fuel_can_for_refuel")
            return None
        if fuel_progress == FuelProgress.EMPTY_CAN:
            if game_data.fuel_station and game_data.fuel_station.alive():
                return "fuel_station"
            report_internal_error_once("missing_fuel_station_for_refuel")
            return None
        if not player_mounted and (active_car or _alive_waiting_cars(game_data)):
            return "car"
        return None

    if stage.fuel_mode == FuelMode.FUEL_CAN and fuel_progress < FuelProgress.FULL_CAN:
        if game_data.fuel and game_data.fuel.alive():
            return "fuel"
        report_internal_error_once("missing_fuel_can_for_fuel_mode")
        return None

    if not player_mounted and (active_car or _alive_waiting_cars(game_data)):
        return "car"
    return None


def _resolve_hint_target_position(
    *,
    target_type: str | None,
    game_data: Any,
    active_car: Any,
    player_pos: tuple[float, float],
) -> tuple[float, float] | None:
    if not target_type:
        return None
    if target_type == "fuel" and game_data.fuel and game_data.fuel.alive():
        return game_data.fuel.rect.center
    if (
        target_type == "empty_fuel_can"
        and game_data.empty_fuel_can
        and game_data.empty_fuel_can.alive()
    ):
        return game_data.empty_fuel_can.rect.center
    if (
        target_type == "fuel_station"
        and game_data.fuel_station
        and game_data.fuel_station.alive()
    ):
        return game_data.fuel_station.rect.center
    if target_type == "car":
        if active_car:
            return active_car.rect.center
        waiting_target = nearest_waiting_car(game_data, player_pos)
        if waiting_target:
            return waiting_target.rect.center
    return None


def _resolve_contact_memory_hint_targets(
    *,
    game_data: Any,
    hint_target: tuple[int, int] | None,
    enabled: bool,
) -> list[tuple[str, tuple[int, int]]]:
    state = game_data.state
    records = list(state.contact_hint_records)
    if not records:
        return []

    active_car = game_data.car if game_data.car and game_data.car.alive() else None
    cars_by_id: dict[int, Any] = {}
    if active_car:
        cars_by_id[id(active_car)] = active_car
    for parked in game_data.waiting_cars:
        if parked and parked.alive():
            cars_by_id[id(parked)] = parked

    buddies_by_id: dict[int, Any] = {}
    for survivor in game_data.groups.survivor_group:
        if (
            survivor.alive()
            and getattr(survivor, "is_buddy", False)
            and not getattr(survivor, "rescued", False)
        ):
            buddies_by_id[id(survivor)] = survivor

    station = (
        game_data.fuel_station
        if game_data.fuel_station and game_data.fuel_station.alive()
        else None
    )
    station_id = id(station) if station else None

    filtered_records = []
    targets: list[tuple[str, tuple[int, int]]] = []
    for record in records:
        kind = record.kind
        if kind == "car":
            is_valid = record.target_id in cars_by_id
        elif kind == "buddy":
            is_valid = record.target_id in buddies_by_id
        elif kind == "fuel_station":
            is_valid = station_id is not None and record.target_id == station_id
        else:
            is_valid = False

        if not is_valid:
            continue

        filtered_records.append(record)
        if not enabled or hint_target is not None:
            continue
        if (
            kind == "fuel_station"
            and state.fuel_progress == FuelProgress.FULL_CAN
        ):
            continue
        if kind == "buddy":
            buddy = buddies_by_id.get(record.target_id)
            if buddy is not None:
                targets.append(
                    ("buddy", (int(buddy.rect.centerx), int(buddy.rect.centery)))
                )
                continue
        targets.append((kind, record.anchor_pos))

    if len(filtered_records) != len(state.contact_hint_records):
        state.contact_hint_records = filtered_records

    return targets


def _spawn_stage_items(
    *,
    game_data: Any,
    layout_data: LayoutSpawnData,
    player: Any,
) -> None:
    stage = game_data.stage
    occupied_centers: set[tuple[int, int]] = set()
    cell_size = game_data.cell_size

    if stage.fuel_mode < FuelMode.START_FULL:
        fuel_spawn_count = stage.fuel_spawn_count
        empty_fuel_can_spawn_count = stage.empty_fuel_can_spawn_count
        fuel_station_spawn_count = stage.fuel_station_spawn_count
        if stage.endurance_stage:
            fuel_spawn_count = 0
            empty_fuel_can_spawn_count = 0
            fuel_station_spawn_count = 0
        if stage.fuel_mode == FuelMode.REFUEL_CHAIN:
            empty_fuel_can = place_empty_fuel_can(
                layout_data.empty_fuel_can_cells,
                cell_size,
                player,
                cars=game_data.waiting_cars,
                reserved_centers=occupied_centers,
                count=empty_fuel_can_spawn_count,
            )
            if empty_fuel_can:
                game_data.empty_fuel_can = empty_fuel_can
                game_data.groups.all_sprites.add(empty_fuel_can, layer=LAYER_ITEMS)
                occupied_centers.add(empty_fuel_can.rect.center)
            fuel_station = place_fuel_station(
                layout_data.fuel_station_cells,
                cell_size,
                player,
                cars=game_data.waiting_cars,
                reserved_centers=occupied_centers,
                count=fuel_station_spawn_count,
            )
            if fuel_station:
                game_data.fuel_station = fuel_station
                game_data.groups.all_sprites.add(fuel_station, layer=LAYER_ITEMS)
                occupied_centers.add(fuel_station.rect.center)
        else:
            fuel_can = place_fuel_can(
                layout_data.fuel_cells,
                cell_size,
                player,
                cars=game_data.waiting_cars,
                reserved_centers=occupied_centers,
                count=fuel_spawn_count,
            )
            if fuel_can:
                game_data.fuel = fuel_can
                game_data.groups.all_sprites.add(fuel_can, layer=LAYER_ITEMS)
                occupied_centers.add(fuel_can.rect.center)

    flashlight_count = stage.flashlight_spawn_count
    flashlights = place_flashlights(
        layout_data.flashlight_cells,
        cell_size,
        player,
        cars=game_data.waiting_cars,
        reserved_centers=occupied_centers,
        count=max(0, flashlight_count),
    )
    game_data.flashlights = flashlights
    game_data.groups.all_sprites.extend(flashlights, layer=LAYER_ITEMS)
    for flashlight in flashlights:
        occupied_centers.add(flashlight.rect.center)

    shoes_count = stage.shoes_spawn_count
    shoes_list = place_shoes(
        layout_data.shoes_cells,
        cell_size,
        player,
        cars=game_data.waiting_cars,
        reserved_centers=occupied_centers,
        count=max(0, shoes_count),
    )
    game_data.shoes = shoes_list
    game_data.groups.all_sprites.extend(shoes_list, layer=LAYER_ITEMS)


class GameplayScreenRunner:
    def __init__(
        self,
        *,
        screen: gfx.Surface,
        clock: Clock,
        config: dict[str, Any],
        fps: int,
        stage: Stage,
        music: Music,
        config_path: Path,
        show_pause_overlay: bool,
        seed: int | None,
        render_assets: RenderAssets,
        character: str = "mbl",
        debug_mode: bool = False,
        show_fps: bool = False,
        profiler: cProfile.Profile | None = None,
        profiler_output: Path | None = None,
    ) -> None:
        self.screen = screen
        self.clock = clock
        self.config_path = config_path
        self.volume = VolumeControl(music)
        self.config = config
        self.fps = fps
        self.stage = stage
        self.show_pause_overlay = show_pause_overlay
        self.seed = seed
        self.render_assets = render_assets
        self.character = character
        self.debug_mode = debug_mode
        self.show_fps = show_fps
        self.profiler = profiler
        self.profiler_output = profiler_output

        self.screen_width = screen.get_width()
        self.screen_height = screen.get_height()
        self.mouse_hidden = False
        self.profiling_active = False
        self.paused_manual = False
        self.paused_focus = False
        self.pause_selected_index = 0
        self.pause_option_ids = ["resume", "volume", "title", "fullscreen"]
        self.pause_option_click_map = ClickableMap()
        self.pause_mouse_ui_guard = MouseUiGuard()
        self.pause_hotspot_inside_prev = False
        self.debug_overview = False
        self.reported_internal_errors: set[str] = set()
        self.input_helper = InputHelper()
        self.mouse_steering_active = False
        self.mouse_accel_armed = False
        self.mouse_cursor_screen_pos: tuple[int, int] | None = None
        self.mouse_cursor_prev_screen_pos: tuple[int, int] | None = None
        self.mouse_cursor_visible_until_ms = 0
        self.mouse_cursor_move_visible_until_ms = (
            get_ticks() + _MOUSE_CURSOR_SHOW_MS
        )
        self.time_accel_hold_ms = 0.0
        self.time_accel_step_carry = 0.0
        self.pacer = FixedStepPacer()

        self.game_data: Any = None
        self.overview_surface: gfx.Surface | None = None

    def run(self) -> ScreenTransition:
        transition = self._setup_game()
        if transition is not None:
            return transition
        assert self.game_data is not None
        assert self.overview_surface is not None

        self._set_mouse_hidden(read_mouse_state().focused)
        # Start timing from here, so level setup time is not simulated.
        self.clock.tick()
        while True:
            frame_ms = self.clock.tick(self.fps)
            dt = self.clock.last_frame_seconds
            current_fps = self.clock.get_fps()

            if self._is_game_finished(frame_ms, current_fps):
                return self._finalize(
                    ScreenTransition(
                        ScreenID.GAME_OVER,
                        stage=self.stage,
                        game_data=self.game_data,
                        config=self.config,
                    )
                )

            transition, input_snapshot = self._handle_runtime_events()
            if transition is not None:
                return transition

            if self.paused_manual or self.paused_focus:
                self._set_mouse_hidden(False)
                self._render_paused_state(current_fps)
                continue
            self._set_mouse_hidden(read_mouse_state().focused)

            self._update_world(dt, input_snapshot)
            if self.debug_overview:
                draw_debug_overview(
                    self.render_assets,
                    self.screen,
                    self.overview_surface,
                    self.game_data,
                    self.config,
                    screen_width=self.screen_width,
                    screen_height=self.screen_height,
                )
                present(self.screen)
                continue

            self._draw_game_frame(current_fps)

    def _setup_game(self) -> ScreenTransition | None:
        seed_value = self.seed if self.seed is not None else generate_seed()
        applied_seed = seed_rng(seed_value)
        loading_started_ms = get_ticks()
        self._show_loading_still()

        self.game_data = initialize_game_state(self.stage)
        self.game_data.state.seed = applied_seed
        self.game_data.state.debug_mode = self.debug_mode
        self.game_data.state.show_fps = self.show_fps

        shared_fog_cache = get_shared_fog_cache(self.render_assets)
        if shared_fog_cache is None:
            shared_fog_cache = load_shared_fog_cache_from_files(self.render_assets)
        if shared_fog_cache is None:
            raise RuntimeError("Fog cache unavailable")
        self.game_data.fog = shared_fog_cache

        if self.stage.intro_key and self.game_data.state.timed_message:
            loading_elapsed_ms = max(0, get_ticks() - loading_started_ms)
            remaining_ms = max(
                0, frames_to_ms(INTRO_MESSAGE_DISPLAY_FRAMES) - loading_elapsed_ms
            )
            schedule_timed_message(
                self.game_data.state,
                tr(self.stage.intro_key),
                duration_frames=max(0, ms_to_frames(remaining_ms)),
                clear_on_input=True,
                color=LIGHT_GRAY,
                align="left",
                now_ms=self.game_data.state.clock.elapsed_ms,
            )

        try:
            layout, layout_data, wall_group, all_sprites, blueprint = (
                generate_level_from_blueprint(
                    self.stage,
                    self.config,
                    seed=self.game_data.state.seed,
                    ambient_palette_key=self.game_data.state.ambient_palette_key,
                )
            )
            self.game_data.layout = layout
            self.game_data.blueprint = blueprint
            self.game_data.groups.wall_group = wall_group
            self.game_data.groups.all_sprites = all_sprites
            self.game_data.wall_index_dirty = True
        except MapGenerationError:
            self.screen.fill((0, 0, 0))
            blit_message_wrapped(
                self.screen,
                tr("errors.map_generation_failed"),
                16,
                RED,
                (self.screen_width // 2, self.screen_height // 2),
                max_width=self.screen_width - 40,
            )
            present(self.screen)
            delay(3000)
            return self._finalize(ScreenTransition(ScreenID.TITLE))

        sync_ambient_palette_with_flashlights(self.game_data, force=True)
        initial_waiting = max(0, self.stage.waiting_car_target_count)
        player, waiting_cars = setup_player_and_cars(
            self.game_data,
            layout_data,
            car_count=initial_waiting,
            character=self.character,
        )
        self.game_data.player = player
        self.game_data.waiting_cars = waiting_cars
        self.game_data.car = None
        maintain_waiting_car_supply(
            self.game_data, minimum=self.stage.waiting_car_target_count
        )
        apply_passenger_speed_penalty(self.game_data)
        spawn_survivors(self.game_data, layout_data)
        _spawn_stage_items(
            game_data=self.game_data,
            layout_data=layout_data,
            player=player,
        )
        spawn_initial_zombies(self.game_data, player, layout_data, self.config)
        spawn_initial_patrol_bots(self.game_data, player, layout_data)
        spawn_initial_carrier_bots_and_materials(self.game_data)

        spiky_plant_list = spawn_spiky_plants(self.game_data, layout_data)
        spiky_plant_cells = layout_data.spiky_plant_cells
        for cell, spiky_plant in zip(spiky_plant_cells, spiky_plant_list):
            self.game_data.spiky_plants[cell] = spiky_plant

        update_footprints(self.game_data, self.config)
        level_rect = self.game_data.layout.field_rect
        self.overview_surface = gfx.Surface((level_rect.width, level_rect.height))
        return None

    def _handle_runtime_events(self) -> tuple[ScreenTransition | None, Any]:
        assert self.game_data is not None
        events = windowing.poll_events()
        for event in events:
            if event.type == ev.QUIT:
                return (
                    self._finalize(ScreenTransition(ScreenID.EXIT)),
                    self.input_helper.snapshot(events, windowing.pressed_keys()),
                )
            if event.type == ev.WINDOWSIZECHANGED:
                sync_window_size(event)
                self._enter_manual_pause()
                continue
            if event.type == ev.MOUSEBUTTONDOWN and event.button == 1:
                player_for_accel = self.game_data.player
                if player_for_accel is None:
                    self.mouse_accel_armed = False
                else:
                    self.mouse_accel_armed = self._is_mouse_over_player_accel_zone(
                        player_for_accel,
                        mouse_pos=(int(event.pos[0]), int(event.pos[1])),
                    )
            if event.type == ev.MOUSEBUTTONUP and event.button == 1:
                self.mouse_accel_armed = False
            if event.type == ev.WINDOWFOCUSLOST:
                self.paused_focus = True
                self.mouse_accel_armed = False
                self.pause_selected_index = 0
            if event.type == ev.WINDOWFOCUSGAINED:
                self.pause_mouse_ui_guard.handle_focus_event(event)
                if self.paused_focus and not self.paused_manual:
                    self.paused_focus = False
                    self.pause_hotspot_inside_prev = False
            if (
                not (self.paused_manual or self.paused_focus)
                and event.type == ev.MOUSEMOTION
            ):
                self.pause_hotspot_inside_prev = (
                    self._pause_hotspot_kind_at(event.pos) is not None
                )
                continue
            if (
                not (self.paused_manual or self.paused_focus)
                and event.type == ev.MOUSEBUTTONUP
                and event.button == 1
            ) and self._pause_hotspot_kind_at(event.pos) is not None:
                self.paused_manual = True
                self.pause_selected_index = 0
                self.pause_hotspot_inside_prev = True
                continue
            if (
                (self.paused_manual or self.paused_focus)
                and event.type == ev.MOUSEMOTION
                and self.pause_mouse_ui_guard.can_process_mouse()
            ):
                hover_target = self.pause_option_click_map.pick_hover(event.pos)
                if isinstance(hover_target, int):
                    self.pause_selected_index = hover_target
                continue
            if (
                (self.paused_manual or self.paused_focus)
                and event.type == ev.MOUSEBUTTONUP
                and event.button == 1
                and self.pause_mouse_ui_guard.can_process_mouse()
            ):
                if self.debug_mode:
                    try:
                        self.pause_selected_index = self.pause_option_ids.index(
                            "resume"
                        )
                    except ValueError:
                        self.pause_selected_index = 0
                    transition = self._activate_pause_selection()
                    if transition is not None:
                        return transition, self.input_helper.snapshot(
                            events, windowing.pressed_keys()
                        )
                    continue
                click_target = self.pause_option_click_map.pick_click(event.pos)
                if isinstance(click_target, int):
                    self.pause_selected_index = click_target
                    if self.pause_option_ids[click_target] == "volume":
                        if self.volume.click(event.pos):
                            self._save_volume()
                        continue
                    transition = self._activate_pause_selection()
                    if transition is not None:
                        return transition, self.input_helper.snapshot(
                            events, windowing.pressed_keys()
                        )
                continue
            if event.type == ev.KEYDOWN:
                if event.key == K.K_F10:
                    if self.profiler is not None:
                        if self.profiling_active:
                            self._dump_profile()
                            self.profiling_active = False
                        else:
                            self.profiler.enable()
                            self.profiling_active = True
                            print("Profile started (F10 to stop and save).")
                    continue
                if self.debug_mode and event.key == K.K_o:
                    self.debug_overview = not self.debug_overview

        if self.paused_focus and windowing.keyboard_focused() and not self.paused_manual:
            # Fallback: resume if focus has already returned but focus events were missed.
            self.paused_focus = False
            self.pause_hotspot_inside_prev = False

        snapshot = self.input_helper.snapshot(events, windowing.pressed_keys())
        if snapshot.shortcut_pressed(KeyboardShortcut.WINDOW_SCALE_DOWN):
            nudge_window_scale(0.5)
            self._enter_manual_pause()
        if snapshot.shortcut_pressed(KeyboardShortcut.WINDOW_SCALE_UP):
            nudge_window_scale(2.0)
            self._enter_manual_pause()
        if snapshot.shortcut_pressed(KeyboardShortcut.TOGGLE_FULLSCREEN):
            toggle_fullscreen()
            self._enter_manual_pause()
        if self.debug_mode:
            if snapshot.pressed(CommonAction.BACK):
                return self._finalize(ScreenTransition(ScreenID.TITLE)), snapshot
            if snapshot.pressed(CommonAction.START):
                self.paused_manual = not self.paused_manual
                if self.paused_manual:
                    self.pause_selected_index = 0
        else:
            if not (self.paused_manual or self.paused_focus) and (
                snapshot.pressed(CommonAction.BACK)
                or snapshot.pressed(CommonAction.START)
            ):
                self.paused_manual = True
                self.pause_selected_index = 0
            elif self.paused_manual or self.paused_focus:
                if snapshot.pressed(CommonAction.UP):
                    self.pause_selected_index = (self.pause_selected_index - 1) % len(
                        self.pause_option_ids
                    )
                if snapshot.pressed(CommonAction.DOWN):
                    self.pause_selected_index = (self.pause_selected_index + 1) % len(
                        self.pause_option_ids
                    )
                if (
                    self.pause_option_ids[self.pause_selected_index] == "volume"
                    and self.volume.handle_input(snapshot)
                ):
                    self._save_volume()
                if snapshot.pressed(CommonAction.START):
                    self.paused_manual = False
                    self.paused_focus = False
                elif snapshot.pressed(CommonAction.BACK):
                    return self._finalize(ScreenTransition(ScreenID.TITLE)), snapshot
                elif snapshot.pressed(CommonAction.CONFIRM):
                    transition = self._activate_pause_selection()
                    if transition is not None:
                        return transition, snapshot
        self.pause_mouse_ui_guard.end_frame()
        return None, snapshot

    def _update_world(self, dt: float, input_snapshot: Any) -> None:
        assert self.game_data is not None
        game_data = self.game_data
        state = game_data.state
        groups = game_data.groups
        keys = windowing.pressed_keys()
        accel_allowed = not (state.game_over or state.game_won)
        player_ref = game_data.player
        mouse_accel_active = (
            accel_allowed
            and player_ref is not None
            and self._is_mouse_accel_active(player_ref)
        )
        accel_input_active = accel_allowed and (
            input_snapshot.held(CommonAction.ACCEL) or mouse_accel_active
        )
        if accel_input_active:
            ramp_ratio = self.time_accel_hold_ms / float(SURVIVAL_TIME_ACCEL_RAMP_MS)
            accel_multiplier = 1.5 + 2.5 * ramp_ratio
            self.time_accel_hold_ms = min(
                float(SURVIVAL_TIME_ACCEL_RAMP_MS),
                self.time_accel_hold_ms + dt * 1000.0,
            )
        else:
            self.time_accel_hold_ms = 0.0
            self.time_accel_step_carry = 0.0
            accel_multiplier = 1.0
        state.time_accel_active = accel_input_active
        state.time_accel_multiplier = accel_multiplier
        # Updates run at a fixed rate (one per 1/FPS s) whatever the frame
        # rate; time acceleration adds substeps to each of those ticks.
        step_lengths_ms: list[int] = []
        for tick_ms in self.pacer.advance(dt):
            self.time_accel_step_carry += accel_multiplier
            substeps = max(
                1, min(SURVIVAL_TIME_ACCEL_SUBSTEPS, int(self.time_accel_step_carry))
            )
            self.time_accel_step_carry -= float(substeps)
            step_lengths_ms.extend([tick_ms] * substeps)
        if consume_wall_index_dirty():
            game_data.wall_index_dirty = True
        if game_data.wall_index is None or game_data.wall_index_dirty:
            game_data.wall_index = build_wall_index(
                groups.wall_group, cell_size=game_data.cell_size
            )
            game_data.wall_index_dirty = False
        wall_index = game_data.wall_index
        pad_vector = input_snapshot.move_vector

        for step_ms in step_lengths_ms:
            player_ref = game_data.player
            if player_ref is None:
                break
            car_ref = game_data.car
            direction = self._resolve_steering_direction(
                player=player_ref,
                keys=keys,
                pad_vector=pad_vector,
            )
            player_dx, player_dy, car_dx, car_dy = process_player_input(
                direction,
                player_ref,
                car_ref,
                shoes_count=state.shoes_count,
            )
            if (
                state.timed_message
                and state.timed_message.clear_on_input
                and (player_dx or player_dy or car_dx or car_dy)
            ):
                state.timed_message = None
            update_entities(
                game_data,
                player_dx,
                player_dy,
                car_dx,
                car_dy,
                self.config,
                wall_index=wall_index,
            )
            update_footprints(game_data, self.config)
            state.clock.time_scale = 1.0
            step_ms = state.clock.tick(step_ms)
            update_endurance_timer(game_data, step_ms)
            cleanup_survivor_messages(state)
            check_interactions(game_data, self.config)
            if state.game_over or state.game_won:
                break

        player_ref = game_data.player
        if player_ref is None:
            return
        mobile_entities: list[RectSprite] = []
        if player_ref.alive():
            mobile_entities.append(player_ref)
        car_ref = game_data.car
        if car_ref and car_ref.alive():
            mobile_entities.append(car_ref)
        mobile_entities.extend(
            [zombie for zombie in groups.zombie_group if zombie.alive()]
        )
        mobile_entities.extend(
            [survivor for survivor in groups.survivor_group if survivor.alive()]
        )
        mobile_entities.extend([bot for bot in groups.patrol_bot_group if bot.alive()])
        mobile_entities.extend([bot for bot in groups.carrier_bot_group if bot.alive()])
        state.spatial_index.rebuild(mobile_entities)

    def _draw_game_frame(self, current_fps: float) -> None:
        assert self.game_data is not None
        game_data = self.game_data
        player = game_data.player
        if player is None:
            raise ValueError("Player missing from game data")

        hint_target = self._resolve_current_hint_target()
        hint_color = YELLOW
        contact_hint_targets: list[tuple[str, tuple[int, int]]] = []
        contact_hint_enabled = self.config.get("contact_memory_hint", {}).get(
            "enabled", False
        )
        contact_hint_targets = _resolve_contact_memory_hint_targets(
            game_data=game_data,
            hint_target=hint_target,
            enabled=contact_hint_enabled,
        )

        draw(
            self.render_assets,
            self.screen,
            game_data,
            config=self.config,
            hint_target=hint_target,
            contact_hint_targets=contact_hint_targets,
            hint_color=hint_color,
            fps=current_fps,
        )
        self._draw_player_time_accel_indicator()
        self._draw_pause_hotspot_hint()
        draw_mute_hint(
            self.screen, self.volume.music, self.render_assets, self.stage
        )
        self._draw_mouse_steering_overlay()
        if self.profiling_active:
            font_settings = get_font_settings()
            font = load_font(font_settings.resource, font_settings.scaled_size(11))
            label = render_text_surface(
                font,
                "PROFILE ON",
                RED,
                line_height_scale=font_settings.line_height_scale,
            )
            self.screen.blit(label, (6, 6))
        present(self.screen)

    def _render_paused_state(self, current_fps: float) -> None:
        assert self.overview_surface is not None
        assert self.game_data is not None
        if self.debug_overview:
            draw_debug_overview(
                self.render_assets,
                self.screen,
                self.overview_surface,
                self.game_data,
                self.config,
                screen_width=self.screen_width,
                screen_height=self.screen_height,
            )
        else:
            hint_target = self._resolve_current_hint_target()
            contact_hint_enabled = self.config.get("contact_memory_hint", {}).get(
                "enabled", False
            )
            contact_hint_targets = _resolve_contact_memory_hint_targets(
                game_data=self.game_data,
                hint_target=hint_target,
                enabled=contact_hint_enabled,
            )
            draw(
                self.render_assets,
                self.screen,
                self.game_data,
                config=self.config,
                hint_target=hint_target,
                contact_hint_targets=contact_hint_targets,
                fps=current_fps,
            )
        if self.show_pause_overlay:
            labels = [
                tr("hud.pause_menu_resume"),
                "",
                tr("hud.pause_menu_title"),
                tr("menu.toggle_fullscreen"),
            ]
            option_rects = draw_pause_overlay(
                self.screen,
                menu_labels=labels,
                selected_index=self.pause_selected_index,
            )
            volume_row = option_rects[self.pause_option_ids.index("volume")]
            self.volume.draw(self.screen, volume_row)
            targets = [
                ClickTarget(i, rect)
                for i, rect in enumerate(option_rects)
                if i < len(self.pause_option_ids)
            ]
            self.pause_option_click_map.set_targets(targets)
        elif self.debug_mode:
            font_settings = get_font_settings()
            font = load_font(font_settings.resource, font_settings.scaled_size(10))
            paused_label = render_text_surface(
                font,
                "-- paused --",
                LIGHT_GRAY,
                line_height_scale=font_settings.line_height_scale,
            )
            label_rect = paused_label.get_rect(midtop=(self.screen_width // 2, 4))
            self.screen.blit(paused_label, label_rect)
        present(self.screen)

    def _save_volume(self) -> None:
        self.config["audio"]["bgm_volume"] = self.volume.music.volume
        save_config(self.config, self.config_path)

    def _activate_pause_selection(self) -> ScreenTransition | None:
        selected_id = self.pause_option_ids[self.pause_selected_index]
        if selected_id == "resume":
            self.paused_manual = False
            self.paused_focus = False
            return None
        if selected_id == "title":
            return self._finalize(ScreenTransition(ScreenID.TITLE))
        if selected_id == "fullscreen":
            toggle_fullscreen()
            return None
        return None

    def _resolve_current_hint_target(self) -> tuple[int, int] | None:
        assert self.game_data is not None
        game_data = self.game_data
        state = game_data.state
        player = game_data.player
        if player is None:
            return None
        car_hint_conf = self.config.get("car_hint", {})
        hint_delay = car_hint_conf.get("delay_ms", CAR_HINT_DELAY_MS_DEFAULT)
        elapsed_ms = state.clock.elapsed_ms
        hint_expires_at = state.hint_expires_at
        hint_target_type = state.hint_target_type
        active_car = game_data.car if game_data.car and game_data.car.alive() else None
        hint_enabled = (
            car_hint_conf.get("enabled", True) and not self.stage.endurance_stage
        )
        if not hint_enabled:
            return None
        player_mounted = player.mounted_vehicle is not None
        target_type = _resolve_hint_target_type(
            stage=self.stage,
            fuel_progress=state.fuel_progress,
            game_data=game_data,
            player_mounted=player_mounted,
            active_car=active_car,
            report_internal_error_once=self._report_internal_error_once,
        )
        if target_type != hint_target_type:
            state.hint_target_type = target_type
            state.hint_expires_at = elapsed_ms + hint_delay if target_type else 0
            hint_expires_at = state.hint_expires_at
        if (
            not target_type
            or not hint_expires_at
            or elapsed_ms < hint_expires_at
            or player_mounted
        ):
            return None
        hint_target_raw = _resolve_hint_target_position(
            target_type=target_type,
            game_data=game_data,
            active_car=active_car,
            player_pos=(player.x, player.y),
        )
        if not hint_target_raw:
            return None
        return (int(hint_target_raw[0]), int(hint_target_raw[1]))

    def _enter_manual_pause(self) -> None:
        self.paused_manual = True
        self.pause_selected_index = 0
        self.pause_hotspot_inside_prev = False

    def _is_game_finished(self, frame_ms: int, current_fps: float) -> bool:
        assert self.game_data is not None
        game_data = self.game_data
        state = game_data.state
        if not (state.game_over or state.game_won):
            return False
        state.clock.time_scale = 1.0
        state.clock.tick(frame_ms)
        if state.game_won:
            record_stage_clear(self.stage.id)
        if state.game_over and not state.game_won:
            if state.game_over_at is None:
                state.game_over_at = state.clock.elapsed_ms
            if state.clock.elapsed_ms - state.game_over_at < 1000:
                if self.debug_overview:
                    assert self.overview_surface is not None
                    draw_debug_overview(
                        self.render_assets,
                        self.screen,
                        self.overview_surface,
                        self.game_data,
                        self.config,
                        screen_width=self.screen_width,
                        screen_height=self.screen_height,
                    )
                else:
                    draw(
                        self.render_assets,
                        self.screen,
                        game_data,
                        config=self.config,
                        hint_color=None,
                        fps=current_fps,
                    )
                present(self.screen)
                return False
        return True

    def _report_internal_error_once(self, code: str) -> None:
        if code in self.reported_internal_errors:
            return
        self.reported_internal_errors.add(code)
        print(f"INTERNAL ERROR: {code}")
        schedule_timed_message(
            self.game_data.state,
            tr("hud.internal_error"),
            duration_frames=ms_to_frames(3000),
            clear_on_input=False,
            color=RED,
            now_ms=self.game_data.state.clock.elapsed_ms,
        )

    def _show_loading_still(self, loading_status_text: str | None = None) -> None:
        self.screen.fill((0, 0, 0))
        if self.stage.intro_key:
            intro_text = tr(self.stage.intro_key)
            font_settings = get_font_settings()
            font_size = font_settings.scaled_size(GAMEPLAY_FONT_SIZE * 2)
            font = load_font(font_settings.resource, font_size)
            line_height = round(font.get_linesize() * font_settings.line_height_scale)
            x = TIMED_MESSAGE_LEFT_X
            y = TIMED_MESSAGE_TOP_Y
            for line in intro_text.splitlines():
                if not line:
                    y += line_height
                    continue
                rendered = font.render(line, False, WHITE)
                self.screen.blit(rendered, (x, y))
                y += line_height
        if loading_status_text:
            font_settings = get_font_settings()
            status_font = load_font(
                font_settings.resource, font_settings.scaled_size(GAMEPLAY_FONT_SIZE)
            )
            status_line_height = round(status_font.get_linesize() * font_settings.line_height_scale)
            status_surface = status_font.render(loading_status_text, False, LIGHT_GRAY)
            status_x = TIMED_MESSAGE_LEFT_X
            status_y = self.screen_height - status_line_height - 6
            self.screen.blit(status_surface, (status_x, status_y))
        present(self.screen)
        windowing.pump_events()

    def _resolve_steering_direction(
        self,
        *,
        player: Any,
        keys: Any,
        pad_vector: tuple[float, float],
    ) -> tuple[float, float]:
        keyboard_vector = self._read_keyboard_vector(keys)
        keyboard_active = keyboard_vector != (0.0, 0.0)
        pad_active = pad_vector != (0.0, 0.0)
        if keyboard_active or pad_active:
            self.mouse_steering_active = False
            return keyboard_vector[0] + pad_vector[0], keyboard_vector[1] + pad_vector[1]
        mouse_vector = self._read_mouse_steering_vector(player)
        if mouse_vector is None:
            return pad_vector
        return mouse_vector

    @staticmethod
    def _read_keyboard_vector(keys: Any) -> tuple[float, float]:
        dx, dy = 0.0, 0.0
        if keys[K.K_w] or keys[K.K_UP]:
            dy -= 1.0
        if keys[K.K_s] or keys[K.K_DOWN]:
            dy += 1.0
        if keys[K.K_a] or keys[K.K_LEFT]:
            dx -= 1.0
        if keys[K.K_d] or keys[K.K_RIGHT]:
            dx += 1.0
        return dx, dy

    def _read_mouse_steering_vector(self, player: Any) -> tuple[float, float] | None:
        mouse_state = read_mouse_state()
        if self.paused_focus or not mouse_state.focused:
            self.mouse_steering_active = False
            return None
        self.mouse_cursor_screen_pos = mouse_state.pos
        buttons = mouse_state.buttons
        if not buttons or not buttons[0]:
            self.mouse_steering_active = False
            return None
        assert self.game_data is not None
        player_screen_pos = self.screen.get_rect().center
        mouse_screen_pos = self.mouse_cursor_screen_pos
        dx = float(mouse_screen_pos[0] - player_screen_pos[0])
        dy = float(mouse_screen_pos[1] - player_screen_pos[1])
        magnitude = math.hypot(dx, dy)
        deadzone = max(
            _MOUSE_STEERING_MIN_DEADZONE_PX,
            int(getattr(player, "radius", 4) * _MOUSE_STEERING_DEADZONE_SCALE),
        )
        self.mouse_steering_active = True
        self.mouse_cursor_visible_until_ms = (
            get_ticks() + _MOUSE_CURSOR_SHOW_MS
        )
        if magnitude <= float(deadzone):
            return 0.0, 0.0
        dx, dy = ground_offset(dx, dy)
        magnitude = math.hypot(dx, dy)
        return dx / magnitude, dy / magnitude

    def _draw_mouse_steering_overlay(self) -> None:
        mouse_state = read_mouse_state()
        if not mouse_state.focused:
            return
        now_ms = get_ticks()
        self.mouse_cursor_screen_pos = mouse_state.pos
        if self.mouse_cursor_prev_screen_pos is not None:
            dx = float(
                self.mouse_cursor_screen_pos[0] - self.mouse_cursor_prev_screen_pos[0]
            )
            dy = float(
                self.mouse_cursor_screen_pos[1] - self.mouse_cursor_prev_screen_pos[1]
            )
            if math.hypot(dx, dy) >= float(_MOUSE_CURSOR_MOVE_SHOW_DISTANCE_PX):
                self.mouse_cursor_move_visible_until_ms = now_ms + _MOUSE_CURSOR_SHOW_MS
        self.mouse_cursor_prev_screen_pos = self.mouse_cursor_screen_pos

        show_by_persist = now_ms <= self.mouse_cursor_visible_until_ms
        show_by_move = now_ms <= self.mouse_cursor_move_visible_until_ms
        if not self.mouse_steering_active and not show_by_persist and not show_by_move:
            return

        mx, my = self.mouse_cursor_screen_pos
        overlay = gfx.Surface(self.screen.get_size(), gfx.SRCALPHA)
        if self.mouse_steering_active and mouse_state.buttons[0]:
            color = (255, 255, 255, 240)
            width = 2
        else:
            color = (255, 255, 255, 220)
            width = 1
        half = 5
        gfx.draw.line(overlay, color, (mx - half, my), (mx + half, my), width=width)
        gfx.draw.line(overlay, color, (mx, my - half), (mx, my + half), width=width)
        self.screen.blit(overlay, (0, 0))

    def _is_mouse_accel_active(self, player: Any) -> bool:
        mouse_state = read_mouse_state()
        if self.paused_manual or self.paused_focus or not mouse_state.focused:
            return False
        if not self.mouse_accel_armed:
            return False
        buttons = mouse_state.buttons
        if not buttons or not buttons[0]:
            return False
        mouse_pos = mouse_state.pos
        if self._pause_hotspot_kind_at(mouse_pos) is not None:
            # Prefer pause hotspot behavior over mouse-hold acceleration.
            return False
        return self._is_mouse_over_player_accel_zone(player, mouse_pos=mouse_pos)

    def _is_mouse_over_player_accel_zone(
        self,
        player: Any,
        *,
        mouse_pos: tuple[int, int] | None = None,
    ) -> bool:
        assert self.game_data is not None
        if mouse_pos is None:
            mouse_pos = read_mouse_state().pos
        player_screen_pos = self.screen.get_rect().center
        dx = float(mouse_pos[0] - player_screen_pos[0])
        # The model rises from the aiming origin. Include the torso in the
        # acceleration hit area while keeping steering anchored at the feet.
        dy = float(mouse_pos[1] - player_screen_pos[1])
        if getattr(player, "mounted_vehicle", None) is None:
            dy -= max(-26.0 / WORLD_VIEW_SCALE, min(0.0, dy))
        distance = math.hypot(dx, dy)
        accel_radius = max(
            _MOUSE_ACCEL_MIN_RADIUS_PX,
            int(getattr(player, "radius", 4) * _MOUSE_ACCEL_HOLD_SCALE),
        )
        return distance <= float(accel_radius)

    def _draw_player_time_accel_indicator(self) -> None:
        assert self.game_data is not None
        state = self.game_data.state
        player = self.game_data.player
        if player is None:
            return
        player_screen_center = self.screen.get_rect().center
        font_settings = get_font_settings()
        font = load_font(font_settings.resource, font_settings.scaled_size(11))
        if state.time_accel_active:
            text = build_time_accel_text(multiplier=state.time_accel_multiplier)
            color = WHITE
        else:
            mouse_state = read_mouse_state()
            if (
                mouse_state.focused
                and not mouse_state.buttons[0]
                and self._is_mouse_over_player_accel_zone(player, mouse_pos=mouse_state.pos)
            ):
                text = ">> 4.0x"
                color = LIGHT_GRAY
            else:
                return
        label = render_text_surface(
            font,
            text,
            color,
            line_height_scale=font_settings.line_height_scale,
        )
        label_rect = label.get_rect(
            center=(int(player_screen_center[0]), int(player_screen_center[1] - 42))
        )
        self.screen.blit(label, label_rect)

    def _compute_present_rect(self) -> Rect:
        # Mouse positions arrive in logical frame coordinates.
        return Rect(0, 0, self.screen_width, self.screen_height)

    def _pause_hotspot_kind_at(self, pos: tuple[int, int]) -> str | None:
        present_rect = self._compute_present_rect()
        if not present_rect.collidepoint(pos):
            return None
        local_x = int(pos[0]) - present_rect.left
        local_y = int(pos[1]) - present_rect.top
        local_w = present_rect.width
        local_h = present_rect.height
        tri_size = max(
            8,
            int(
                _PAUSE_HOTSPOT_TRI_SIZE
                * (present_rect.width / max(1, self.screen_width))
            ),
        )
        if local_x + local_y <= tri_size:
            return "top_left"
        if (local_w - 1 - local_x) + local_y <= tri_size:
            return "top_right"
        if local_x + (local_h - 1 - local_y) <= tri_size:
            return "bottom_left"
        if (local_w - 1 - local_x) + (local_h - 1 - local_y) <= tri_size:
            return "bottom_right"
        return None

    def _draw_pause_hotspot_hint(self) -> None:
        w, h = self.screen.get_size()
        s = _PAUSE_HOTSPOT_TRI_SIZE
        hovered: str | None = None
        mouse_state = read_mouse_state()
        if mouse_state.focused:
            hovered = self._pause_hotspot_kind_at(mouse_state.pos)
        top_left_color = (
            _PAUSE_HOTSPOT_HOVER_COLOR
            if hovered == "top_left"
            else _PAUSE_HOTSPOT_COLOR
        )
        top_right_color = (
            _PAUSE_HOTSPOT_HOVER_COLOR
            if hovered == "top_right"
            else _PAUSE_HOTSPOT_COLOR
        )
        bottom_left_color = (
            _PAUSE_HOTSPOT_HOVER_COLOR
            if hovered == "bottom_left"
            else _PAUSE_HOTSPOT_COLOR
        )
        bottom_right_color = (
            _PAUSE_HOTSPOT_HOVER_COLOR
            if hovered == "bottom_right"
            else _PAUSE_HOTSPOT_COLOR
        )
        top_left = [(1, 1), (1 + s, 1), (1, 1 + s)]
        top_right = [(w - 2, 1), (w - 2 - s, 1), (w - 2, 1 + s)]
        bottom_left = [(1, h - 2), (1 + s, h - 2), (1, h - 2 - s)]
        bottom_right = [(w - 2, h - 2), (w - 2 - s, h - 2), (w - 2, h - 2 - s)]
        gfx.draw.polygon(self.screen, top_left_color, top_left)
        gfx.draw.polygon(self.screen, top_right_color, top_right)
        gfx.draw.polygon(self.screen, bottom_left_color, bottom_left)
        gfx.draw.polygon(self.screen, bottom_right_color, bottom_right)

    def _dump_profile(self) -> None:
        if self.profiler is None or self.profiler_output is None:
            return
        try:
            import pstats
        except ImportError:
            return
        if self.profiling_active:
            self.profiler.disable()
            self.profiling_active = False
        output_path = self.profiler_output
        self.profiler.dump_stats(output_path)
        summary_path = output_path.with_suffix(".txt")
        with summary_path.open("w", encoding="utf-8") as handle:
            stats = pstats.Stats(self.profiler, stream=handle).sort_stats("tottime")
            stats.print_stats(50)
        print(f"Profile saved to {output_path} and {summary_path}")

    def _set_mouse_hidden(self, hidden: bool) -> None:
        if self.mouse_hidden == hidden:
            return
        windowing.set_mouse_visible(not hidden)
        self.mouse_hidden = hidden

    def _finalize(self, transition: ScreenTransition) -> ScreenTransition:
        self._set_mouse_hidden(False)
        if self.profiling_active:
            self._dump_profile()
        return transition


def gameplay_screen(
    screen: gfx.Surface,
    clock: Clock,
    config: dict[str, Any],
    fps: int,
    stage: Stage,
    *,
    music: Music,
    config_path: Path,
    show_pause_overlay: bool,
    seed: int | None,
    render_assets: RenderAssets,
    character: str = "mbl",
    debug_mode: bool = False,
    show_fps: bool = False,
    profiler: cProfile.Profile | None = None,
    profiler_output: Path | None = None,
) -> ScreenTransition:
    runner = GameplayScreenRunner(
        screen=screen,
        clock=clock,
        config=config,
        fps=fps,
        stage=stage,
        music=music,
        config_path=config_path,
        show_pause_overlay=show_pause_overlay,
        seed=seed,
        render_assets=render_assets,
        character=character,
        debug_mode=debug_mode,
        show_fps=show_fps,
        profiler=profiler,
        profiler_output=profiler_output,
    )
    return runner.run()
