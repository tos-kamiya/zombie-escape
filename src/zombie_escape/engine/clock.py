"""Frame timing: millisecond ticks and a frame-rate limiting clock."""

from __future__ import annotations

import time

_START = time.perf_counter()


def get_ticks() -> int:
    """Milliseconds since the module was imported."""
    return int((time.perf_counter() - _START) * 1000)


def delay(milliseconds: int) -> None:
    time.sleep(max(0, milliseconds) / 1000)


class Clock:
    """Limit the frame rate and report the time between frames."""

    def __init__(self) -> None:
        self._last = time.perf_counter()
        self._frame_times: list[float] = []
        self.last_frame_seconds = 0.0

    def tick(self, framerate: float = 0) -> int:
        """Wait until 1/framerate s have passed since the last tick; return ms."""
        if framerate > 0:
            target = self._last + 1.0 / framerate
            remaining = target - time.perf_counter()
            if remaining > 0.002:
                time.sleep(remaining - 0.001)
            while time.perf_counter() < target:
                pass
        now = time.perf_counter()
        elapsed = now - self._last
        self._last = now
        self.last_frame_seconds = elapsed
        self._frame_times.append(elapsed)
        if len(self._frame_times) > 10:
            del self._frame_times[0]
        return int(elapsed * 1000)

    tick_busy_loop = tick

    def get_fps(self) -> float:
        total = sum(self._frame_times)
        return len(self._frame_times) / total if total > 0 else 0.0
