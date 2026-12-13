from zombie_escape.directions import angle_bin_from_vector
from zombie_escape.entities.zombie import Zombie
from zombie_escape.render.figure import ZOMBIE_BITE_LUNGE_MS, zombie_bite_offsets
from zombie_escape.render_constants import ANGLE_BINS


def test_bite_offsets_idle_without_bite() -> None:
    assert zombie_bite_offsets(None, 5000) == (0.0, 0.0, 0.0)


def test_bite_lunges_head_forward_and_down() -> None:
    start = 1000
    assert zombie_bite_offsets(start, start) == (0.0, 0.0, 0.0)
    forward, drop, hug = zombie_bite_offsets(start, start + ZOMBIE_BITE_LUNGE_MS)
    assert forward > 2 and drop > 2 and hug == 1.0
    # Keeps gnawing afterwards: the head stays down and keeps moving.
    later = [zombie_bite_offsets(start, start + ZOMBIE_BITE_LUNGE_MS + ms)[1] for ms in range(0, 400, 20)]
    assert min(later) >= drop
    assert max(later) > drop


def test_start_bite_faces_target_shoulder_once() -> None:
    zombie = Zombie(0, 0, character="mbl")
    zombie.start_bite((10.0, 0.0), now_ms=1234)
    assert zombie.bite_started_ms == 1234
    toward = angle_bin_from_vector(10.0, 0.0)
    assert zombie.facing_bin in {(toward + 1) % ANGLE_BINS, (toward - 1) % ANGLE_BINS}
    zombie.start_bite((0.0, 10.0), now_ms=2000)
    assert zombie.bite_started_ms == 1234


def test_zombie_arm_reach_only_near_focus() -> None:
    from zombie_escape.render.core import (
        ZOMBIE_ARM_REACH_FAR,
        ZOMBIE_ARM_REACH_NEAR,
        zombie_arm_reach,
    )

    assert zombie_arm_reach(0) == 1.0
    assert zombie_arm_reach(ZOMBIE_ARM_REACH_NEAR) == 1.0
    assert zombie_arm_reach(ZOMBIE_ARM_REACH_FAR) == 0.0
    assert zombie_arm_reach(500) == 0.0
    mid = (ZOMBIE_ARM_REACH_NEAR + ZOMBIE_ARM_REACH_FAR) / 2
    assert 0.0 < zombie_arm_reach(mid) < 1.0
