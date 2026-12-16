from collections import defaultdict
from pathlib import Path
from unittest.mock import Mock, patch

from zombie_escape.config import load_config
from zombie_escape.engine import keys
from zombie_escape.engine.clock import Clock
from zombie_escape.engine.surface import Surface
from zombie_escape.input_utils import ActionState, CommonAction, InputSnapshot
from zombie_escape.music import Music
from zombie_escape.pyglet_window import PygletWindow
from zombie_escape.screens.settings import SettingsScreenRunner


def test_mute_key_ignores_repeat() -> None:
    window = object.__new__(PygletWindow)
    window.keys = defaultdict(bool)
    music = Music(enabled=False)
    window.on_mute = music.toggle_mute
    window.on_key_press(keys.K_m, 0)
    window.on_key_press(keys.K_m, 0)
    assert music.muted
    with patch("zombie_escape.pyglet_window.events.post"):
        window.on_key_release(keys.K_m, 0)
    window.on_key_press(keys.K_m, 0)
    assert not music.muted


def test_settings_volume(tmp_path: Path) -> None:
    config, path = load_config(path=tmp_path / "config.json")
    music = Music(enabled=False)
    with patch("zombie_escape.engine.gamepad.start"):
        runner = SettingsScreenRunner(
            screen=Surface((400, 300)),
            clock=Clock(),
            config=config,
            config_path=path,
            fps=60,
            music=music,
        )
    right = InputSnapshot(
        {CommonAction.RIGHT: ActionState(pressed=True)},
        (0, 0),
        (0, 0),
        "",
        set(),
        set(),
    )
    runner._handle_snapshot(right)
    assert music.volume == 30
    runner.selected = next(
        i for i, row in enumerate(runner.rows) if row.get("type") == "volume"
    )
    runner._render_frame()
    speaker, left, plus = runner.volume.buttons
    runner.volume.click(speaker.center)
    runner._handle_snapshot(right)
    assert music.muted and music.volume == 40
    for _ in range(12):
        runner.volume.click(left.center)
    assert music.volume == 0
    for _ in range(12):
        runner.volume.click(plus.center)
    assert music.volume == 100
    runner._exit_settings()
    assert load_config(path=path)[0]["audio"] == {"bgm_volume": 100}
    runner._reset_to_defaults()
    assert music.muted and music.volume == 30


def test_config_volume_validation(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    for raw, expected in [
        ("null", 30),
        ('{"bgm_volume":true}', 30),
        ('{"bgm_volume":-10}', 0),
        ('{"bgm_volume":123}', 100),
        ('{"bgm_volume":39}', 40),
    ]:
        path.write_text('{"audio":' + raw + "}", encoding="utf-8")
        assert load_config(path=path)[0]["audio"]["bgm_volume"] == expected


def test_dpad_changes_volume_only_on_pause_volume_row(tmp_path: Path) -> None:
    from zombie_escape.engine import events, gamepad
    from zombie_escape.screens.gameplay import GameplayScreenRunner
    from zombie_escape.stage_constants import STAGES

    config, path = load_config(path=tmp_path / "config.json")
    music = Music(enabled=False)
    with patch("zombie_escape.engine.gamepad.start"):
        runner = GameplayScreenRunner(
            screen=Surface((400, 300)),
            clock=Clock(),
            config=config,
            config_path=path,
            fps=60,
            music=music,
            stage=STAGES[0],
            seed=1,
            show_pause_overlay=True,
            render_assets=Mock(),
        )
    runner.game_data = Mock()
    right = events.Event(events.GAMEPADBUTTONDOWN, button=gamepad.DPAD_RIGHT)
    with patch("zombie_escape.windowing.poll_events", return_value=[right]):
        runner._handle_runtime_events()
        runner.paused_manual = True
        runner._handle_runtime_events()
        assert music.volume == 30 and not path.exists()
        runner.pause_selected_index = runner.pause_option_ids.index("volume")
        runner._handle_runtime_events()
    assert music.volume == 40
    assert load_config(path=path)[0]["audio"]["bgm_volume"] == 40
