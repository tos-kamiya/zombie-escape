"""Fixed-rate simulation ticks, decoupled from the rendered frame rate.

Movement speeds and per-frame counters are tuned for one update per 1/FPS
second. When rendering falls below FPS, the pacer asks for several updates
in one rendered frame, so the game runs at its intended speed instead of in
slow motion. Each tick also reports its length in whole milliseconds; the
lengths alternate (17, 17, 16 at 60 FPS) so that they add up to real time.
"""

from __future__ import annotations

from ..screen_constants import FPS

# Frame times this close to a whole number of ticks are snapped to it, so
# vsync jitter around 1/FPS does not alternate between 0 and 2 ticks.
SNAP_TOLERANCE_S = 0.002
# Ticks run in one rendered frame at most; time beyond this is dropped so a
# long stall (loading, window drag) does not trigger a burst of updates.
MAX_TICKS_PER_FRAME = 4


class FixedStepPacer:
    """Turn elapsed real time into a whole number of simulation ticks."""

    def __init__(
        self,
        tick_rate: float = FPS,
        *,
        max_ticks: int = MAX_TICKS_PER_FRAME,
        snap_tolerance_s: float = SNAP_TOLERANCE_S,
    ) -> None:
        self.tick_seconds = 1.0 / tick_rate
        self.tick_ms_exact = 1000.0 / tick_rate
        self.max_ticks = max_ticks
        self.snap_tolerance_s = snap_tolerance_s
        self._accumulated_s = 0.0
        self._tick_count = 0

    def reset(self) -> None:
        """Forget banked time (after a pause or a screen change)."""
        self._accumulated_s = 0.0

    def advance(self, elapsed_s: float) -> list[int]:
        """Add real time; return the length in ms of each tick to run now."""
        self._accumulated_s += max(0.0, elapsed_s)
        ticks = int((self._accumulated_s + self.snap_tolerance_s) / self.tick_seconds)
        if ticks > self.max_ticks:
            ticks = self.max_ticks
            self._accumulated_s = 0.0
        else:
            self._accumulated_s -= ticks * self.tick_seconds
        return [self._next_tick_ms() for _ in range(ticks)]

    def _next_tick_ms(self) -> int:
        start = round(self._tick_count * self.tick_ms_exact)
        self._tick_count += 1
        return round(self._tick_count * self.tick_ms_exact) - start
