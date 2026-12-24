"""The kinematics of TwinCAT against equations from its manual (TF5110-TF5113, chapter 6).

The templates calculate forwards, from the motors to the flange. The tests start at a pose
of the flange, calculate the motors backwards with their own equations and compare.
"""

import math
from itertools import combinations

import numpy as np
import pytest

from prodsim import frames
from prodsim.templates import TEMPLATES, Unreachable, machine

KINDS = [kind for kind, t in TEMPLATES.items() if t.tc_type]
CLOSED = [kind for kind in KINDS if machine(kind, {"body": False}).solve]


def flange(kind, values, **params):
    """Pose of the flange in the machine coordinates."""
    m = machine(kind, {"body": False, **params})
    worlds = m.worlds(values)
    return frames.inv(worlds["MCS"]) @ worlds[m.objects[-1].name]


def check(kind, params, inverse, positions, tolerance=1e-5):
    """inverse: position in the machine coordinates -> motors, with the equations of the test."""
    for p in positions:
        values = inverse(np.array(p, dtype=float))
        found = flange(kind, values, **params)[:3, 3]
        n = len(p)
        assert np.allclose(found[:n], p, atol=tolerance), (kind, p, values, found)


def grid(*ranges, count=4):
    axes = [np.linspace(a, b, count) for a, b in ranges]
    return np.stack(np.meshgrid(*axes), axis=-1).reshape(-1, len(ranges))


def turned(phi):
    """Unit vector in the plane XY."""
    a = math.radians(phi)
    return np.array([math.cos(a), math.sin(a), 0.0])


# ---------------------------------------------------------------------- arms


def test_robot():
    """All axes at 0: stretched upwards, the flange has the directions of the MCS."""
    p = {"l1": 270, "l2": 295, "l3": 80, "d1": 75, "d2": 12, "d3": 30}
    assert np.allclose(flange("robot", [0] * 6, **p), frames.translation([75 - 30, 12, 645]))
    # drawing 3 of the manual: M3 at 90 degrees, the forearm points to X
    m = flange("robot", [0, 0, 90, 0, 0, 0], **p)
    assert np.allclose(m[:3, 3], [75 + 295 + 80, 12, 270 + 30])
    assert np.allclose(m[:3, 2], [1, 0, 0])


def test_scara():
    p = {"inner": 225, "outer": 175, "coupling": 0.05}
    q = [30, 45, -80, 100]
    m = flange("scara", q, **p)
    expected = 225 * turned(30) + 175 * turned(75) + [0, 0, -80 + 0.05 * 100]
    assert np.allclose(m[:3, 3], expected)
    assert np.allclose(m[:3, 2], [0, 0, -1])  # the flange points downwards
    assert np.allclose(m[:3, 0], turned(30 + 45 + 100))
    assert np.allclose(flange("scara", [0] * 4, turn=0), frames.translation([400, 0, 0]))


def test_swivel_arm():
    m = flange("swivel", [120, 40, 200, 25], arm=250)
    assert np.allclose(m[:3, 3], np.array([120, 0, 200]) + 250 * turned(40))
    assert np.allclose(m[:3, 0], turned(65))


def test_three_joints():
    p = {"l1": 250, "l2": 200, "l3": 90, "c12": 0.5, "c13": -0.25, "c23": 0.1}
    m1, m2, m3 = 20, 30, -40
    j2, j3 = m2 + 0.5 * m1, m3 - 0.25 * m1 + 0.1 * m2
    m = flange("three_joints", [m1, m2, m3], **p)
    expected = 250 * turned(m1) + 200 * turned(m1 + j2) + 90 * turned(m1 + j2 + j3)
    assert np.allclose(m[:3, 3], expected)
    assert np.allclose(m[:3, 0], turned(m1 + j2 + j3))


@pytest.mark.parametrize(("kind", "sign"), [("five_axes_2", -1), ("five_axes_3", 1)])
def test_five_axes(kind, sign):
    p = {"d4": 220, "o4": 50, "o5": 30, "o6": 60}
    m = flange(kind, [0] * 5, **p)
    assert np.allclose(m, frames.translation([250, 50, 60]) @ frames.rotation([1, 0, 0], 180))
    m = flange(kind, [10, 20, 30, 90, 0], **p)  # Y goes to Z and Z to -Y with the sign +1
    assert np.allclose(m[:3, 3], [260, 20 - sign * 60, 30 + sign * 50])
    m = flange(kind, [0, 0, 0, 0, 90], **p)  # X goes to -Z with the sign +1
    assert np.allclose(m[:3, 3], [220, 50, 60 - sign * 30])


# ---------------------------------------------------------------------- delta robots


def delta_arm(p, phi, inner, outer, base, tcp, lift=0.0, cardan=0.0):
    """Angle of the motor whose arm reaches the platform at p, in degrees downwards."""
    out, aside = turned(phi), turned(phi + 90)
    joint = p + tcp * out
    x, y, z = joint @ out - base, joint @ aside, joint[2] - lift
    # only the rod turns to the side: in the plane of the arm it looks shorter
    reach = math.sqrt(outer**2 - y**2) + cardan
    d2 = x * x + z * z
    c = (inner**2 + d2 - reach**2) / (2 * inner * math.sqrt(d2))
    return math.degrees(math.atan2(-z, x) - math.acos(c))


def test_delta():
    p = {"inner": 210, "outer": 500, "base": 130, "tcp": 45}

    def inverse(at):
        return [delta_arm(at, phi, **p) for phi in (0, 120, 240)]

    check("delta", p, inverse, grid((-150, 150), (-150, 150), (-550, -380)))


def test_delta_with_cardan_joints():
    p = {"inner": 210, "outer": 500, "base": 130, "tcp": 45}

    def inverse(at):
        return [delta_arm(at, phi, **p, cardan=15 + 25) for phi in (0, 120, 240)]

    check(
        "delta_cardan", {**p, "upper": 15, "lower": 25}, inverse, grid((-150, 150), (-150, 150), (-590, -420))
    )


def test_delta_t():
    p = {"inner13": 190, "outer13": 470, "inner2": 215, "outer2": 530, "base13": 90, "base2": 125}
    p |= {"lift2": 70, "tcp13": 40, "tcp2": 55}

    def inverse(at):
        return [
            delta_arm(at, 90, 190, 470, 90, 40),
            delta_arm(at, 180, 215, 530, 125, 55, lift=70),
            delta_arm(at, -90, 190, 470, 90, 40),
        ]

    check("delta_t", p, inverse, grid((-150, 100), (-120, 120), (-520, -380)))


def test_delta_y():
    p = {"inner1": 190, "outer1": 470, "base1": 110, "tcp1": 40, "angle": 100}
    p |= {"inner23": 205, "outer23": 500, "base23": 125, "tcp23": 55}

    def inverse(at):
        others = (delta_arm(at, phi, 205, 500, 125, 55) for phi in (130, 230))
        return [delta_arm(at, 0, 190, 470, 110, 40), *others]

    check("delta_y", p, inverse, grid((-120, 120), (-120, 120), (-520, -380)))


# ---------------------------------------------------------------------- tripods


def test_vertical_tripod():
    rails = [(260, 10), (-130, 220), (-120, -210)]
    names = {f"{c}{k}": v for k, xy in enumerate(rails, 1) for c, v in zip("xy", xy, strict=True)}

    def inverse(at):
        result = []
        for x, y in rails:
            rail = np.array([x, y, 0.0])
            joint = at + 45 * rail / np.linalg.norm(rail)
            result.append(joint[2] + math.sqrt(460**2 - np.sum((joint - rail)[:2] ** 2)))
        return result

    check("tripod", {"arm": 460, "tcp": 45, **names}, inverse, grid((-100, 100), (-100, 100), (50, 300)))


@pytest.mark.parametrize("cardan", [(0, 0), (15, 25)])
def test_inclined_tripod(cardan):
    arm, angle, side = 510, 40, 95
    a = math.radians(angle)

    def inverse(at):
        result = []
        for phi in (0, 120, 240):
            out, aside = turned(phi), turned(phi + 90)
            joint = at + side / math.sqrt(3) * out
            y = joint @ aside
            reach = math.sqrt(arm**2 - y**2) + sum(cardan)
            # carriage at (q cos, q sin + shift of the origin) in the plane of the rail
            x, z = joint @ out, joint[2]
            b = x * math.cos(a) + z * math.sin(a)
            c = x * x + z * z - reach**2
            result.append(b + math.sqrt(b * b - c))
        return result

    # the origin of the MCS is the point where the lines of the three joints meet
    p = {"arm": arm, "angle": angle, "side": side, "shift": 0, "upper": cardan[0], "lower": cardan[1]}
    check("tripod_inclined", p, inverse, grid((-80, 80), (-80, 80), (-250, -80)))


def test_shift_of_the_inclined_rails():
    """The guides of the motors meet in the origin, the joints lie below them."""
    angle, shift = 45, 40
    m = machine("tripod_inclined", {"body": False, "angle": angle, "shift": shift})
    a = math.radians(angle)
    for value in (250, 500):
        joint = (frames.inv(m.worlds()["MCS"]) @ m.worlds([value] * 3)["M1"])[:3, 3]
        way = np.array([math.cos(a), 0, math.sin(a)])
        up = np.array([-math.sin(a), 0, math.cos(a)])
        assert joint @ way == pytest.approx(value + shift * math.tan(a))
        assert joint @ up == pytest.approx(0)


# ---------------------------------------------------------------------- in a plane


def two_arm_angles(at, inner, outer, base, link):
    """Both arms bend outwards: 0 degrees = outwards, positive = downwards."""
    result = []
    for side in (-1, 1):
        x, y = side * (at[0] + side * link / 2) - base, at[1]
        d2 = x * x + y * y
        c = (inner**2 + d2 - outer**2) / (2 * inner * math.sqrt(d2))
        result.append(math.degrees(math.atan2(-y, x) - math.acos(c)))
    return result


@pytest.mark.parametrize(("kind", "link"), [("two_arms", 0), ("two_arms_plate", 70)])
def test_two_arms(kind, link):
    p = {"inner": 205, "outer": 430, "base": 65}
    more = {"link": link} if link else {}
    check(kind, p | more, lambda at: two_arm_angles(at, **p, link=link), grid((-150, 150), (-500, -330)))


def test_parallelogram_arm():
    q1, q2 = 140, 70
    m = flange("parallel_arm", [q1, q2], inner=310, outer=260)
    assert np.allclose(m[:3, 3], 310 * turned(q1) + 260 * turned(q2))
    assert np.allclose(m[:3, :3], np.eye(3))


def test_h_bot():
    for q in ((0, 0), (100, 0), (0, 100), (80, 80), (80, -80)):
        assert np.allclose(flange("h_bot", q)[:2, 3], [(q[0] - q[1]) / 2, (q[0] + q[1]) / 2])


def test_cranks():
    for a, b in ((0, 90), (90, 90), (0, 0), (30, 200)):
        x, y = 45 * math.sin(math.radians(a)), 35 * math.cos(math.radians(b))
        assert np.allclose(flange("cranks", [a, b], r1=45, r2=35)[:2, 3], [x, y])


def test_two_carriages():
    p = {"flange": 55, "arm": 185, "distance": 310, "link": 90, "travel": 500}

    def inverse(at):
        x, y = at[0] - 55, at[1]
        # M1 runs on the lower rail, its arm ends at the lower joint of the flange
        return [
            x - math.sqrt(185**2 - (y - 45 + 155) ** 2),
            x - math.sqrt(185**2 - (y + 45 - 155) ** 2),
        ]

    check("two_carriages", p, inverse, grid((300, 500), (-60, 60)))


def test_scissor():
    def inverse(at):
        half = math.sqrt(410**2 - at[1] ** 2)
        return [at[0] - 35 - half, at[0] + 35 + half]

    check("scissor", {"arm": 410, "link": 70}, inverse, grid((250, 400), (100, 380)))


# ---------------------------------------------------------------------- ropes


def test_three_cables():
    hooks = np.array([(-210, -340, 20), (410, 10, 0), (-190, 360, -15)], dtype=float)
    p = {f"{c}{k}": v for k, h in enumerate(hooks, 1) for c, v in zip("xyz", h, strict=True)}
    check(
        "cable_3",
        p,
        lambda at: np.linalg.norm(hooks - at, axis=1),
        grid((-100, 200), (-150, 150), (-600, -200)),
    )


def test_four_cables():
    hooks = np.array([(-460, -310, 0), (440, -300, 10), (450, 310, -5), (-450, 290, 0)], dtype=float)
    p = {f"{c}{k}": v for k, h in enumerate(hooks, 1) for c, v in zip("xyz", h, strict=True)}
    eyes = np.array([(-45, -90, 0), (45, -90, 0), (45, 90, 0), (-45, 90, 0)], dtype=float)
    for x, y, z, c in ((0, 0, -400, 0), (80, -60, -350, 12), (-120, 90, -550, -15)):
        pose = frames.pose_to_mat(x, y, z, c, 0, 0)
        lengths = np.linalg.norm(eyes @ pose[:3, :3].T + pose[:3, 3] - hooks, axis=1)
        assert np.allclose(flange("cable_4", lengths, length=90, width=180, **p), pose, atol=1e-5)


def test_double_cables():
    """Side lengths, free length of the ropes and the plane in which each corner swings."""
    sides, roll = (480, 510, 530), 65
    params = {"l1": sides[0], "l2": sides[1], "l3": sides[2], "roll": roll}
    m = machine("cable_double", {"body": False, **params})
    level = m.worlds([500, 500, 500])
    to_mcs = frames.inv(level["MCS"])
    assert np.allclose((to_mcs @ level["Flansch"])[:3, :3], np.eye(3))
    assert (to_mcs @ level["Flansch"])[2, 3] == pytest.approx(math.sqrt(500**2 - roll**2))
    assert level["MCS"][2, 2] == -1  # Z points down
    for values in ((500, 500, 500), (480, 520, 510), (600, 450, 500)):
        worlds = m.worlds(values)
        ends = [worlds[f"M{k}"][:3, 3] for k in (1, 2, 3)]
        for k, value in enumerate(values, 1):
            rollers = [worlds[name][:3, 3] for name in (f"Rolle {k}", f"Rolle {k}b")]
            assert math.dist(*rollers) == pytest.approx(2 * roll)
            assert [math.dist(r, ends[k - 1]) for r in rollers] == pytest.approx([value, value])
            assert np.allclose(worlds[f"Seil {k}b"][:3, 3], ends[k - 1], atol=1e-5)
        found = [math.dist(ends[i], ends[j]) for i, j in ((1, 2), (0, 2), (0, 1))]
        assert found == pytest.approx(sides, abs=1e-5)
        middle = np.mean(ends, axis=0)
        assert np.allclose(worlds["Flansch"][:3, 3], middle, atol=1e-5)
        normal = np.cross(ends[1] - ends[0], ends[2] - ends[0])
        assert abs(worlds["Flansch"][:3, 2] @ normal) == pytest.approx(np.linalg.norm(normal))


# ---------------------------------------------------------------------- platforms


def test_stewart_platform():
    lower, upper, offset = 260, 150, 25

    def ring(radius, alpha):
        """X points to the middle between the joints 1 and 2."""
        return np.array([radius * turned(phi + s * alpha / 2) for phi in (0, 120, 240) for s in (-1, 1)])

    below, above = ring(lower, 35), ring(upper, 85)
    p = {"lower": lower, "upper": upper, "offset": offset, "alpha_low": 35, "alpha_up": 85}
    for pose in ((0, 0, 400, 0, 0, 0), (60, -40, 450, 15, 8, -10), (-30, 50, 380, -20, -12, 5)):
        m = frames.pose_to_mat(*pose)  # surface of the platform
        joints = (above - [0, 0, offset]) @ m[:3, :3].T + m[:3, 3]
        lengths = np.linalg.norm(joints - below, axis=1)
        assert np.allclose(flange("stewart", lengths, **p), m, atol=1e-5)


def test_pillar():
    p = {"x1": -340, "y1": 20, "z1": 5, "x2": -10, "y2": 360, "z2": 0, "xc": 10, "yc": -5, "zc": 50}
    p |= {"dx1": -50, "dy1": 3, "dx2": 4, "dy2": 48, "dz": 330, "xr": 70, "yr": -15, "zr": 12}
    feet = np.array([(-340, 20, 5), (-10, 360, 0)], dtype=float)
    center = np.array([10, -5, 50], dtype=float)
    ears = np.array([(-50, 3, 330), (4, 48, 330)], dtype=float)
    for a, b, length in ((0, 0, 500), (12, -8, 560), (-10, 15, 480)):
        r = (frames.rotation([1, 0, 0], a) @ frames.rotation([0, 1, 0], b))[:3, :3]
        cylinders = np.linalg.norm(center + ears @ r.T - feet, axis=1)
        m = flange("pillar", [*cylinders, length], **p)
        assert np.allclose(m[:3, 3], center + r @ [70, -15, length + 12], atol=1e-5)
        assert np.allclose(m[:3, :3], r, atol=1e-7)


# ---------------------------------------------------------------------- all together


def positions(kind, count, seed=3):
    """Positions of the motors around the first ones that the kinematic can reach."""
    m = machine(kind, {"body": False})
    axes = [o.axis for o in m.objects if o.axis]
    home = np.array([a.value for a in axes])
    way = np.array([15.0 if a.type == "rot" else 0.12 * (a.max - a.min) for a in axes])
    rng = np.random.default_rng(seed)
    return m, [home, *(home + rng.uniform(-1, 1, len(axes)) * way for _ in range(count))]


@pytest.mark.parametrize("kind", KINDS)
def test_parts_stay_rigid(kind):
    """The rods keep their length and end where the sketch shows the next part."""
    m, values = positions(kind, 12)
    reached = 0
    lengths = {}
    for q in values:
        try:
            worlds = m.worlds(q)
        except Unreachable:
            continue
        reached += 1
        for name, w in worlds.items():
            assert np.isfinite(w).all()
            assert np.allclose(w[:3, :3] @ w[:3, :3].T, np.eye(3), atol=1e-9), name
        for k in (1, 2, 3):
            if f"Stab {k}a" in worlds:  # both rods of a pair stay parallel
                a, b = worlds[f"Stab {k}a"], worlds[f"Stab {k}b"]
                assert np.allclose(a[:3, :3], b[:3, :3])
                lengths.setdefault(k, math.dist(a[:3, 3], b[:3, 3]))
                assert math.dist(a[:3, 3], b[:3, 3]) == pytest.approx(lengths[k])
    assert reached >= 8


@pytest.mark.parametrize("kind", CLOSED)
def test_driven_parts_stand_below_their_parent(kind):
    """The solver gives a pose for parts of the template only, and always for the same ones."""
    m, values = positions(kind, 4)
    names = {o.name for o in m.objects[1:]}
    driven = set(m.solve(values[0]))
    assert driven <= names
    for q in values:
        try:
            assert set(m.solve(q)) == driven
        except Unreachable:
            continue


@pytest.mark.parametrize(
    ("kind", "params", "values"),
    [
        ("delta", {"outer": 260}, [0, 0, 0]),
        ("delta_cardan", {"outer": 220}, [0, 0, 0]),
        ("tripod", {}, [0, 1000, 1000]),
        ("tripod_inclined", {}, [0, 2000, 0]),
        ("two_arms", {"outer": 250}, [0, 0]),
        ("two_carriages", {}, [0, 400]),
        ("scissor", {}, [0, 2000]),
        ("cable_3", {}, [10, 10, 10]),
        ("cable_3", {}, [500, 0, 500]),
        ("cable_4", {}, [10, 10, 10, 10]),
        ("cable_double", {}, [30, 500, 500]),
        ("cable_double", {}, [100, 900, 100]),
        ("stewart", {}, [0] * 6),
        ("stewart", {}, [300, 900, 300, 900, 300, 900]),
        ("pillar", {}, [10, 10, 500]),
    ],
)
def test_unreachable_positions_are_reported(kind, params, values):
    with pytest.raises(Unreachable):
        machine(kind, {"body": False, **params}).worlds(values)


@pytest.mark.parametrize(
    ("kind", "params"),
    [
        ("delta", {"outer": 230}),  # the elbows are too far away while the arms are horizontal
        ("delta_cardan", {"outer": 200}),
        ("two_arms", {"outer": 190}),
        ("tripod_inclined", {"arm": 280}),
        ("cable_double", {"roll": 700}),
        ("scissor", {"travel": 50}),
    ],
)
def test_first_position_is_always_possible(kind, params):
    m = machine(kind, {"body": False, **params})
    assert np.isfinite(m.worlds()["Flansch"]).all()
    assert m.sketch()["paths"]


@pytest.mark.parametrize("kind", KINDS)
def test_names_in_the_sketch_can_be_read(kind):
    """All axes and the machine coordinates have a name, and no text lies on another one."""
    m = machine(kind, {"body": False})
    s = m.sketch()
    names = [t["text"] for t in s["texts"]]
    assert {o.name for o in m.objects if o.axis} < set(names)
    assert "X" in names and len({"Y", "Z"} & set(names)) >= 1
    for a, b in combinations(s["texts"], 2):
        wide = 3.2 * (len(a["text"]) + len(b["text"])) > abs(a["x"] - b["x"])
        assert not (wide and abs(a["y"] - b["y"]) < 10), (a, b)
    for t in s["texts"]:
        assert 6 < t["x"] < s["width"] - 6 and 6 < t["y"] < s["height"] - 6, t


def test_dimensions_that_do_not_fit():
    for kind, params in (
        ("stewart", {"low": 600}),
        ("tripod", {"low": 900}),
        ("swivel", {"low": 400}),
        ("delta", {"inner": 0}),
        ("delta", {"inner": 50, "outer": 60, "base": 300}),
        ("tripod", {"arm": 150}),
        ("two_carriages", {"arm": 100}),
        ("delta_y", {"angle": 360}),
        ("pillar", {"dx1": 0, "dy1": 0, "dx2": 0, "dy2": 0}),
    ):
        with pytest.raises(ValueError):
            machine(kind, {"body": False, **params})
