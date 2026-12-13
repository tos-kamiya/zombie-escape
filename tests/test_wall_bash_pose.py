from zombie_escape.entities.player import Player
from zombie_escape.entities_constants import HUMANOID_WALL_BASH_CYCLE_FRAMES
from zombie_escape.render.figure import wall_bash_arm_poses, wall_bash_pose

CYCLE = HUMANOID_WALL_BASH_CYCLE_FRAMES


def _impact_index(forearms: list[float]) -> int:
    """First frame after the top of the swing where the forearm is lowest."""
    top = forearms.index(max(forearms))
    low = min(forearms[top:])
    return top + forearms[top:].index(low)


def test_wall_bash_pose_idle_without_contact() -> None:
    assert wall_bash_pose(0) is None
    assert wall_bash_arm_poses(0) is None


def test_wall_bash_bends_elbow_then_extends_into_the_wall() -> None:
    poses = [wall_bash_pose(n) for n in range(1, CYCLE + 1)]
    assert all(p is not None for p in poses)
    forearms = [fore for _, fore in poses]
    top = forearms.index(max(forearms))
    bottom = _impact_index(forearms)
    assert top < bottom
    upper, fore = poses[top]
    assert fore > 90  # wrench cocked back over the head
    assert fore - upper > 60  # elbow sharply bent
    upper, fore = poses[bottom]
    assert 45 < fore < 90  # stopped by the wall face, not swung through
    assert fore - upper > 45  # elbow still bent on impact
    # Recoil: right after the blow the forearm bounces back up.
    assert forearms[bottom + 1] > fore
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
