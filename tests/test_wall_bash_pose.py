from zombie_escape.entities.player import Player
from zombie_escape.entities_constants import HUMANOID_WALL_BASH_CYCLE_FRAMES
from zombie_escape.render.figure import (
    bash_fist_offset,
    wall_bash_arm_poses,
    wall_bash_pose,
)

CYCLE = HUMANOID_WALL_BASH_CYCLE_FRAMES


def _impact_index(forearms: list[float]) -> int:
    """First frame after the top of the swing where the forearm is lowest."""
    top = forearms.index(max(forearms))
    low = min(forearms[top:])
    return top + forearms[top:].index(low)


def test_wall_bash_pose_idle_without_contact() -> None:
    assert wall_bash_pose(0) is None
    assert wall_bash_arm_poses(0) is None


def test_wall_bash_pounds_fist_into_wall_face() -> None:
    poses = [wall_bash_pose(n) for n in range(1, CYCLE + 1)]
    assert all(p is not None for p in poses)
    forearms = [fore for _, fore in poses]
    top = forearms.index(max(forearms))
    bottom = _impact_index(forearms)
    assert top < bottom
    raised_u, raised_z = bash_fist_offset(poses[top])
    impact_u, impact_z = bash_fist_offset(poses[bottom])
    # Fist cocked up by the head, then hammered forward onto the wall face
    # (about a body radius ahead), still above the shoulder.
    assert raised_z > impact_z > 0
    assert raised_u < 3
    assert 5 < impact_u < 8
    for upper, fore in poses:
        assert fore - upper > 20  # elbow never locks straight
    # Recoil: right after the blow the fist bounces back up.
    assert forearms[bottom + 1] > forearms[bottom]
    assert wall_bash_pose(1) == wall_bash_pose(1 + CYCLE)


def test_wall_bash_arms_alternate() -> None:
    frames = [wall_bash_arm_poses(n) for n in range(1, CYCLE + 1)]
    lowest = {
        side: _impact_index([f[side][1] for f in frames]) for side in (-1, 1)
    }
    # Each arm hits the wall half a cycle apart from the other.
    assert abs(lowest[-1] - lowest[1]) == CYCLE // 2
    # While one arm is down at the wall, the other is not.
    for side in (-1, 1):
        assert frames[lowest[side]][-side][1] > frames[lowest[side]][side][1] + 20


def test_player_keeps_facing_while_bashing() -> None:
    player = Player(0, 0)
    player.input_facing_bin = 5
    for _ in range(CYCLE * 2):
        player._update_facing_for_bump(True)
        assert player.facing_bin == 5
    assert player.wall_bump_counter == CYCLE * 2
    player._update_facing_for_bump(False)
    assert player.wall_bump_counter == 0
