"""Gameplay helpers and logic utilities."""

# ruff: noqa: F401

from .ambient import sync_ambient_palette_with_flashlights
from .entity_interactions import check_interactions
from .entity_updates import process_player_input, update_entities
from .footprints import get_shrunk_sprite, update_footprints
from .layout import MapGenerationError, generate_level_from_blueprint
from .spawn import (
    maintain_waiting_car_supply,
    nearest_waiting_car,
    place_buddies,
    place_empty_fuel_can,
    place_flashlights,
    place_fuel_can,
    place_fuel_station,
    place_new_car,
    place_shoes,
    setup_player_and_cars,
    spawn_exterior_zombie,
    spawn_initial_carrier_bots_and_materials,
    spawn_initial_patrol_bots,
    spawn_initial_zombies,
    spawn_spiky_plants,
    spawn_survivors,
    spawn_waiting_car,
    spawn_weighted_zombie,
)
from .state import (
    carbonize_outdoor_zombies,
    initialize_game_state,
    schedule_timed_message,
    update_endurance_timer,
)
from .survivors import (
    add_survivor_message,
    apply_passenger_speed_penalty,
    calculate_car_speed_for_passengers,
    cleanup_survivor_messages,
    drop_survivors_from_car,
    handle_survivor_zombie_collisions,
    increase_survivor_capacity,
    random_survivor_conversion_line,
    respawn_buddies_near_player,
    update_survivors,
)
from .utils import (
    find_exterior_spawn_position,
    find_interior_spawn_positions,
    find_nearby_offscreen_spawn_position,
    rect_visible_on_screen,
)

__all__ = [
    "MapGenerationError",
    "add_survivor_message",
    "apply_passenger_speed_penalty",
    "calculate_car_speed_for_passengers",
    "carbonize_outdoor_zombies",
    "check_interactions",
    "cleanup_survivor_messages",
    "drop_survivors_from_car",
    "find_exterior_spawn_position",
    "find_interior_spawn_positions",
    "find_nearby_offscreen_spawn_position",
    "generate_level_from_blueprint",
    "get_shrunk_sprite",
    "handle_survivor_zombie_collisions",
    "increase_survivor_capacity",
    "initialize_game_state",
    "maintain_waiting_car_supply",
    "nearest_waiting_car",
    "place_buddies",
    "place_empty_fuel_can",
    "place_flashlights",
    "place_fuel_can",
    "place_fuel_station",
    "place_new_car",
    "place_shoes",
    "process_player_input",
    "random_survivor_conversion_line",
    "respawn_buddies_near_player",
    "schedule_timed_message",
    "setup_player_and_cars",
    "spawn_exterior_zombie",
    "spawn_initial_carrier_bots_and_materials",
    "spawn_initial_patrol_bots",
    "spawn_initial_zombies",
    "spawn_spiky_plants",
    "spawn_survivors",
    "spawn_waiting_car",
    "spawn_weighted_zombie",
    "sync_ambient_palette_with_flashlights",
    "update_endurance_timer",
    "update_entities",
    "update_footprints",
    "update_survivors",
]
