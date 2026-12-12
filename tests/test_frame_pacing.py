from zombie_escape.gameplay.frame_pacing import FixedStepPacer


def test_one_tick_per_frame_at_target_rate() -> None:
    pacer = FixedStepPacer(60)
    counts = [len(pacer.advance(1 / 60)) for _ in range(600)]
    assert counts == [1] * 600


def test_two_ticks_per_frame_at_half_rate() -> None:
    pacer = FixedStepPacer(60)
    counts = [len(pacer.advance(1 / 30)) for _ in range(300)]
    assert counts == [2] * 300


def test_vsync_jitter_does_not_skip_or_double() -> None:
    pacer = FixedStepPacer(60)
    jitter = [0.0007, -0.0009, 0.0005, -0.0003]  # averages to zero
    counts = [len(pacer.advance(1 / 60 + jitter[i % 4])) for i in range(400)]
    assert counts == [1] * 400


def test_uneven_frames_keep_total_ticks() -> None:
    pacer = FixedStepPacer(60)
    frames = [0.020, 0.030, 0.045, 0.012] * 30  # 3.204 s in total
    total = sum(len(pacer.advance(frame)) for frame in frames)
    assert abs(total - 3.204 * 60) <= 1


def test_tick_lengths_add_up_to_real_time() -> None:
    pacer = FixedStepPacer(60)
    lengths: list[int] = []
    for _ in range(60):
        lengths.extend(pacer.advance(1 / 60))
    assert sum(lengths) == 1000
    assert set(lengths) == {16, 17}


def test_long_stall_is_capped_and_dropped() -> None:
    pacer = FixedStepPacer(60, max_ticks=4)
    assert len(pacer.advance(2.0)) == 4
    assert len(pacer.advance(1 / 60)) == 1


def test_short_frames_wait_for_a_full_tick() -> None:
    pacer = FixedStepPacer(60)
    counts = [len(pacer.advance(1 / 120)) for _ in range(120)]
    assert sum(counts) == 60
    assert set(counts) == {0, 1}
