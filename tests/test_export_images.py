"""Check the CLI in an isolated working directory, never in imgs/exports."""

import os
import subprocess
import sys
from pathlib import Path

from zombie_escape.engine import gfx


def test_preview_matches_model_exports_without_overwriting(tmp_path: Path) -> None:
    env = dict(
        os.environ,
        PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"),
        SDL_VIDEODRIVER="dummy",
        SDL_AUDIODRIVER="dummy",
    )
    preview = tmp_path / "imgs" / "preview"
    published = tmp_path / "imgs" / "exports"
    published.mkdir(parents=True)
    player = published / "player.png"
    player.write_bytes(b"original")

    def run(option: str) -> None:
        subprocess.run(
            [sys.executable, "-m", "zombie_escape", option],
            cwd=tmp_path,
            env=env,
            check=True,
        )

    run("--preview-images")
    assert list(published.iterdir()) == [player]
    assert player.read_bytes() == b"original"
    sheets = {"index.png", "readme.png"}
    assert all((preview / name).is_file() for name in sheets)
    models = {path.name for path in preview.glob("*.png")} - sheets
    assert {
        "player.png",
        "buddy.png",
        "survivor.png",
        "car.png",
        "zombie-normal.png",
    } <= models
    assert len(models) == 21
    assert "zombie-solitary.png" not in models
    run("--export-images")
    assert all(not (published / name).exists() for name in sheets)
    assert (published / "flashlight.png").exists()
    assert not (published / "zombie-solitary.png").exists()
    for name in models:
        assert (preview / name).read_bytes() == (published / name).read_bytes(), name
        portrait = gfx.image.load(str(preview / name))
        assert portrait.get_size() == (128, 128)
        bounds = portrait.get_bounding_rect()
        assert bounds and portrait.get_rect().inflate(-2, -2).contains(bounds), name
