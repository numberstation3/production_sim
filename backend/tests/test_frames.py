import numpy as np
import pytest

from prodsim import frames
from prodsim.model import Pose


@pytest.fixture
def rng():
    return np.random.default_rng(1)


def test_order_is_z_y_x():
    m = frames.pose_to_mat(1, 2, 3, 30, 40, 50)
    r = frames.rotation([0, 0, 1], 30) @ frames.rotation([0, 1, 0], 40) @ frames.rotation([1, 0, 0], 50)
    assert np.allclose(m, frames.translation([1, 2, 3]) @ r)


def test_pose_round_trip(rng):
    for _ in range(200):
        p = (*rng.uniform(-500, 500, 3), rng.uniform(-179, 179), rng.uniform(-89, 89), rng.uniform(-179, 179))
        assert np.allclose(frames.mat_to_pose(frames.pose_to_mat(*p)), p)


@pytest.mark.parametrize("v", [90, -90])
def test_pose_round_trip_at_the_pole(v):
    m = frames.pose_to_mat(0, 0, 0, 25, v, -70)
    assert np.allclose(frames.pose_to_mat(*frames.mat_to_pose(m)), m)


def test_inverse():
    m = frames.pose_to_mat(10, -20, 30, 15, 25, 35)
    assert np.allclose(frames.inv(m) @ m, np.eye(4))


def test_rotation_angle():
    axis = np.array([1.0, 2.0, 3.0]) / np.sqrt(14)
    for deg in (0, 1, 90, 179, 180):
        assert frames.rotation_angle(frames.rotation(axis, deg)) == pytest.approx(deg, abs=1e-5)


def test_quaternions_turn_like_the_matrix(rng):
    mats = np.array([frames.pose_to_mat(0, 0, 0, *rng.uniform(-180, 180, 3)) for _ in range(100)])
    v = np.array([1.0, 2.0, 3.0])
    for m, (x, y, z, w) in zip(mats, frames.quaternions(mats), strict=True):
        q = np.array([x, y, z])
        turned = v + 2 * w * np.cross(q, v) + 2 * np.cross(q, np.cross(q, v))
        assert np.allclose(turned, m[:3, :3] @ v)


def test_pose_model_round_trip():
    p = Pose(x=1.5, y=-2, z=3, u=10, v=20, w=30)
    assert Pose.of(p.mat()) == p
