from unittest.mock import Mock, call, patch

import miniaudio

from zombie_escape.music import MUSIC_DIR, Music


def test_music_transitions() -> None:
    device = Mock()
    music = Music()
    with patch("miniaudio.PlaybackDevice", return_value=device), patch(
        "miniaudio.stream_memory", wraps=miniaudio.stream_memory
    ) as decode:
        music.title()
        output = device.start.call_args.args[0]
        output.send(1024)
        music.title()
        music.gameplay()
        output.send(8192)
        samples = output.send(8192)
        assert max(samples) > 100
        music.gameplay()
        assert output.send(8192) != samples
        device.start.assert_called_once()
        device.stop.assert_not_called()
        music.stop()
        assert decode.call_args_list == [
            call((MUSIC_DIR / name).read_bytes(), sample_rate=48000)
            for name in ("3.mp3", "1.mp3")
        ]
        device.close.assert_called_once()


def test_audio_unavailable() -> None:
    with patch("miniaudio.PlaybackDevice", side_effect=miniaudio.MiniaudioError) as init:
        music = Music()
        music.title()
        music.gameplay()
        music.stop()
        init.assert_called_once()
