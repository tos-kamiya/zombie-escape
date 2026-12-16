"""Loop one background track at a time, independently of the frame clock."""

from __future__ import annotations

import logging
from pathlib import Path

import miniaudio
import numpy as np

from .config import DEFAULT_CONFIG

MUSIC_DIR = Path(__file__).parent / "assets" / "music"
SAMPLE_RATE = 48000


def _loop(data: bytes) -> miniaudio.PlaybackCallbackGeneratorType:
    stream = miniaudio.stream_memory(data, sample_rate=SAMPLE_RATE)
    frames = yield b""
    while True:
        try:
            samples = stream.send(frames)
        except StopIteration:
            stream = miniaudio.stream_memory(data, sample_rate=SAMPLE_RATE)
            samples = stream.send(frames)
        frames = yield samples


class Music:
    def __init__(self, *, enabled: bool = True) -> None:
        self.volume: int = DEFAULT_CONFIG["audio"]["bgm_volume"]
        self.muted = False
        self._enabled = enabled
        self._device: miniaudio.PlaybackDevice | None = None
        self._track: str | None = None
        self._stream: miniaudio.PlaybackCallbackGeneratorType | None = None

    def toggle_mute(self) -> None:
        self.muted = not self.muted

    def _output(self) -> miniaudio.PlaybackCallbackGeneratorType:
        # Read the selected stream once per callback, without restarting the device.
        gain = self.volume / 100
        frames = yield b""
        while True:
            stream = self._stream
            assert stream is not None
            samples = stream.send(frames)
            target = 0.0 if self.muted else self.volume / 100
            if self.muted:
                gain = 0.0
            if gain != 1 or target != 1:
                pcm = np.frombuffer(samples, dtype=np.int16).reshape(-1, 2)
                # Ramp ordinary changes over 50 ms. Mute takes effect immediately.
                if gain != target:
                    step = 1 / (SAMPLE_RATE * 0.05)
                    delta = np.arange(1, len(pcm) + 1) * step
                    gains = (
                        np.minimum(gain + delta, target)
                        if target > gain
                        else np.maximum(gain - delta, target)
                    )
                    gain = float(gains[-1])
                    pcm[:] = pcm * gains[:, None]
                else:
                    np.multiply(pcm, gain, out=pcm, casting="unsafe")
            frames = yield samples

    def title(self) -> None:
        self._play("3.mp3")

    def gameplay(self) -> None:
        self._play("1.mp3")

    def _play(self, track: str) -> None:
        if not self._enabled or self._track == track:
            return
        try:
            stream = _loop((MUSIC_DIR / track).read_bytes())
            next(stream)
            self._stream = stream
            if self._device is None:
                self._device = miniaudio.PlaybackDevice(
                    sample_rate=SAMPLE_RATE, buffersize_msec=50
                )
                output = self._output()
                next(output)
                self._device.start(output)
            self._track = track
        except (OSError, miniaudio.MiniaudioError):
            logging.getLogger(__name__).warning(
                "Background music unavailable", exc_info=True
            )
            self.stop()
            self._enabled = False

    def stop(self) -> None:
        if self._device is not None:
            self._device.close()
            self._device = None
        self._stream = None
        self._track = None
