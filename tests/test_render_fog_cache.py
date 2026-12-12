import numpy as np

from zombie_escape.engine import gfx
from zombie_escape.level_constants import DEFAULT_CELL_SIZE
from zombie_escape.render.fog import (
    _FogProfile,
    _get_fog_overlay_surfaces,
    save_fog_cache_profile,
)
from zombie_escape.render_constants import build_render_assets


def test_fog_cache_save_and_load_for_all_profiles(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ZOMBIE_ESCAPE_FOG_CACHE_DIR", str(tmp_path))
    assets = build_render_assets(DEFAULT_CELL_SIZE)

    for profile in _FogProfile:
        cache_paths = save_fog_cache_profile(assets, profile)
        assert len(cache_paths) == 1
        for cache_path in cache_paths:
            assert cache_path.exists()
            assert cache_path.suffix == ".png"
            assert ".v1.png" in cache_path.name

        fog_data: dict[str, object] = {"hatch_patterns": {}, "overlays": {}}
        loaded = _get_fog_overlay_surfaces(fog_data, assets, profile)

        combined_path = next(path for path in cache_paths if "_combined." in path.name)
        combined_alpha = gfx.surfarray.alpha_rows(gfx.image.load(str(combined_path)))
        loaded_combined_alpha = gfx.surfarray.alpha_rows(loaded["combined"])

        assert np.array_equal(loaded_combined_alpha, combined_alpha)
