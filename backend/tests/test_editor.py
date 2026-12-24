import numpy as np
import pytest
from helpers import box
from test_cad import binary_stl, cube_triangles

from prodsim import frames
from prodsim.editor import Editor, below, world
from prodsim.model import Geometry, Pose
from prodsim.project import Workspace
from prodsim.sim import Sim


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path)


@pytest.fixture
def ed(workspace):
    return Editor(workspace.create("Test"))


def add(ed, kind="box", parent=0, **pose):
    return ed.insert_template(kind, {}, parent, Pose(**pose))


def body(ed, oid):
    """World pose of the geometry."""
    return world(ed.scene, oid) @ ed.scene.get(oid).geometry.offset.mat()


def test_insert_undo_redo(ed):
    a, b = add(ed), add(ed)
    assert [o.name for o in ed.scene.objects] == ["Quader", "Quader 2"]
    ed.undo()
    assert [o.id for o in ed.scene.objects] == [a]
    ed.redo()
    assert [o.id for o in ed.scene.objects] == [a, b]
    ed.undo()
    assert add(ed) > b  # a number is never used twice
    assert ed.redo_stack == []


def test_project_file_follows_every_change(ed, workspace):
    oid = add(ed, x=10)
    ed.patch(oid, {"name": "Tisch", "pose": {"y": 5}})
    again = workspace.open("Test").load()
    assert again == ed.scene
    assert (again.get(oid).name, again.get(oid).pose) == ("Tisch", Pose(x=10, y=5))
    ed.undo()
    assert workspace.open("Test").load().get(oid).name == "Quader"


def test_invalid_changes_are_refused_completely(ed):
    a = add(ed)
    b = add(ed, parent=a)
    before = ed.scene
    for changes in ({"parent": b}, {"parent": 99}, {"pose": {"x": "abc"}}, {"nix": 1}, {"name": " "}):
        with pytest.raises(ValueError):
            ed.patch(a, changes)
    assert ed.scene is before


def test_new_parent_keeps_the_place(ed):
    a = add(ed, x=100, u=90)
    b = add(ed, x=50, y=20, w=30)
    before = world(ed.scene, b)
    ed.patch(b, {"parent": a}, keep_world=True)
    assert ed.scene.get(b).parent == a
    assert np.allclose(world(ed.scene, b), before, atol=1e-5)
    with pytest.raises(ValueError):
        ed.patch(a, {"parent": b}, keep_world=True)


def test_new_parent_of_an_axis_that_is_not_at_zero(ed):
    a = add(ed, x=100)
    b = add(ed, y=50)
    ed.patch(b, {"axis": {"type": "rot", "value": 30}})
    before = world(ed.scene, b)
    ed.patch(b, {"parent": a}, keep_world=True)
    assert np.allclose(world(ed.scene, b), before, atol=1e-5)


@pytest.mark.parametrize(
    "axis", [None, {"type": "rot", "dir": [0, 1, 0], "value": 25}, {"type": "lin", "value": 40}]
)
def test_move_origin_leaves_body_and_children_where_they_are(ed, axis):
    a = add(ed, x=100, u=20)
    ed.patch(a, {"axis": axis})
    child = add(ed, parent=a, z=30, v=10)
    old_frame = world(ed.scene, a)
    before = body(ed, a), body(ed, child)
    shift = Pose(x=10, y=-5, z=50, u=90, w=15)
    ed.move_origin(a, shift)
    assert np.allclose(body(ed, a), before[0], atol=1e-4)
    assert np.allclose(body(ed, child), before[1], atol=1e-4)
    assert np.allclose(world(ed.scene, a), old_frame @ shift.mat(), atol=1e-4)
    if axis:  # still the same direction in space
        old = old_frame[:3, :3] @ ([0, 1, 0] if axis["type"] == "rot" else [0, 0, 1])
        assert np.allclose(world(ed.scene, a)[:3, :3] @ ed.scene.get(a).axis.dir, old, atol=1e-6)


def test_move_origin_to_a_picked_axis(ed):
    a = add(ed)
    ed.patch(a, {"axis": {"type": "rot", "dir": [1, 0, 0]}})
    ed.move_origin(a, Pose(x=5, v=90), with_axis=True)
    assert ed.scene.get(a).axis.dir == (0, 0, 1)


def test_move_origin_keeps_the_nominal_places(ed):
    housing, board = add(ed), add(ed, z=20)
    ed.patch(housing, {"name": "Gehäuse"})
    ed.patch(board, {"mount": {"to": "Gehäuse", "pose": {"z": 20}}})
    ed.move_origin(housing, Pose(z=5))
    assert ed.scene.get(board).mount.pose == Pose(z=15)
    ed.move_origin(board, Pose(x=3))
    assert ed.scene.get(board).mount.pose == Pose(x=3, z=15)


def test_new_name_of_a_part_type(ed):
    housing, board = add(ed), add(ed)
    ed.patch(housing, {"name": "Gehäuse"})
    ed.patch(board, {"mount": {"to": "Gehäuse"}})
    ed.patch_scene({"collision_ignore": [["Gehäuse", "Quader 2"]]})
    ed.patch(housing, {"name": "Unterteil"})
    assert ed.scene.get(board).mount.to == "Unterteil"
    assert ed.scene.collision_ignore == [("Unterteil", "Quader 2")]


def test_delete_takes_the_children(ed):
    a = add(ed)
    b = add(ed, parent=a)
    c = add(ed)
    ed.patch(c, {"ref": b})
    ed.delete([a])
    assert [o.id for o in ed.scene.objects] == [c]
    assert ed.scene.get(c).ref == 0


def test_duplicate_a_kinematic(ed):
    a = add(ed, "linear", x=50)
    copy = ed.duplicate(a)
    assert ed.scene.get(copy).name == "Linearachse 2"
    carriage = below(ed.scene, copy)[1]
    assert ed.scene.get(carriage).parent == copy
    assert ed.scene.get(carriage).axis == ed.scene.get(below(ed.scene, a)[1]).axis
    assert ed.scene.get(copy).template.ids == [copy, carriage]
    ed.change_template(copy, {"stroke": 200})  # changes only the copy
    assert ed.scene.get(carriage).axis.max == 200
    assert ed.scene.get(below(ed.scene, a)[1]).axis.max == 600


def test_a_copy_does_not_write_the_same_variables(ed):
    gripper = add(ed, "gripper")
    finger = ed.scene.get(gripper).template.ids[1]
    ed.patch(
        finger, {"axis": {"link": {"name": "Greifer"}, "at_min": "MAIN.bOpen", "at_max": "MAIN.bClosed"}}
    )
    ed.change_template(gripper, {"stroke": 15})  # what the user has entered stays
    axis = ed.scene.get(finger).axis
    assert (axis.max, axis.at_min, axis.at_max) == (15, "MAIN.bOpen", "MAIN.bClosed")
    copy = ed.duplicate(gripper)
    finger = ed.scene.get(copy).template.ids[1]
    assert ed.scene.get(finger).axis == axis.model_copy(update={"at_min": "", "at_max": ""})


def test_patch_several_objects_in_one_step(ed):
    """The links of all axes of a robot are entered at once."""
    a = add(ed, "robot")
    joints = [i for i in ed.scene.get(a).template.ids if ed.scene.get(i).axis]
    before, steps = ed.scene, len(ed.undo_stack)
    ed.patch_all({i: {"axis": {"link": {"name": f"Achse {k}"}}} for k, i in enumerate(joints, 1)})
    assert [ed.scene.get(i).axis.link.name for i in joints] == [f"Achse {k}" for k in range(1, 7)]
    assert len(ed.undo_stack) == steps + 1
    ed.undo()
    assert ed.scene == before
    with pytest.raises(ValueError):  # all or nothing
        ed.patch_all({joints[0]: {"name": "J1"}, joints[1]: {"name": ""}})
    assert ed.scene == before


def test_change_template_keeps_own_changes(ed):
    a = add(ed, "robot", x=300)
    ids = ed.scene.get(a).template.ids
    ed.patch(ids[4], {"axis": {"link": {"name": "Achse 3"}, "scale": -1}, "name": "J3"})
    ed.change_template(a, {"l1": 400, "height": 500})
    joint = ed.scene.get(ids[4])
    assert (joint.pose.z, joint.name, joint.axis.link.name, joint.axis.scale) == (400, "J3", "Achse 3", -1)
    assert ed.scene.get(a).pose == Pose(x=300)
    assert ed.scene.get(ids[1]).pose == Pose(z=500)
    assert joint.geometry.asset == ed.scene.get(a).template.asset
    ed.change_template(a, {"body": False})
    assert all(ed.scene.get(i).geometry is None for i in ids)
    ed.change_template(a, {"body": True})
    assert all(ed.scene.get(i).geometry for i in ids if i != ids[1])


def test_robot_has_the_kinematic_of_twincat(ed):
    """Flange of the zero position: (D1 - D3, D2, height + L1 + L2 + L3), not turned."""
    a = ed.insert_template(
        "robot", {"l1": 270, "l2": 295, "l3": 80, "d1": 75, "d2": 10, "d3": 30, "height": 320}
    )
    ids = ed.scene.get(a).template.ids
    assert np.allclose(world(ed.scene, ids[-1]), frames.translation([45, 10, 965]))
    ed.patch(ids[4], {"axis": {"value": 90}})  # axis 3: the forearm lies D3 above axis 3
    m = world(ed.scene, ids[-1])
    assert np.allclose(m[:3, 3], [75 + 295 + 80, 10, 320 + 270 + 30])
    assert np.allclose(m[:3, 2], [1, 0, 0])


def test_import_and_split(ed, tmp_path):
    from prodsim import solids as so

    part, pin = [(so.box(20, 20, 5), "#ff0000")], [(so.cylinder(4, 10), "#00ff00")]
    group = [("Platte", part, np.eye(4)), ("Stift", pin, frames.pose_to_mat(5, 0, 5, 0, 0, 0))]
    so.write_step(
        tmp_path / "a.step", "Modul", [*group, ("Stift", pin, frames.pose_to_mat(-5, 0, 5, 0, 90, 0))]
    )
    asset = ed.project.import_file((tmp_path / "a.step").read_bytes(), "a.step")
    whole = ed.insert_asset(asset, pose=Pose(x=100))
    assert ed.scene.get(whole).name == "a"
    parts = ed.insert_asset(asset, "parts", pose=Pose(x=100))
    names = [ed.scene.get(i).name for i in below(ed.scene, parts)]
    assert names == ["a 2", "Platte", "Stift", "Stift 2"]
    pin2 = below(ed.scene, parts)[3]
    assert np.allclose(world(ed.scene, pin2), frames.pose_to_mat(95, 0, 5, 0, 90, 0), atol=1e-5)
    ed.split(whole)
    assert np.allclose(world(ed.scene, below(ed.scene, whole)[3]), world(ed.scene, pin2), atol=1e-5)
    with pytest.raises(ValueError, match="nur aus einem Teil"):
        ed.split(pin2)
    assert ed.project.import_file((tmp_path / "a.step").read_bytes(), "a.step") == asset


def test_part_with_several_solids_stays_one_object(ed, tmp_path):
    from prodsim import solids as so

    board = [(so.box(20, 20, 2), "#00aa00"), (so.box(5, 5, 3, (0, 0, 2)), "#222222")]
    parts = [("Platine", board, np.eye(4)), ("Stift", [(so.cylinder(4, 10), "#aaaaaa")], np.eye(4))]
    so.write_step(tmp_path / "a.step", "Modul", parts)
    top = ed.insert_asset(ed.project.import_file((tmp_path / "a.step").read_bytes(), "a.step"), "parts")
    _, first, second = below(ed.scene, top)
    assert [ed.scene.get(i).name for i in (first, second)] == ["Platine", "Stift"]
    ed.split(first)  # but it can still be split if the user wants to
    assert len(below(ed.scene, first)) == 3


def test_fast_changes_of_one_value_are_one_step(ed, monkeypatch):
    i = ed.insert_template("box", {})
    for x in (1, 2, 3):
        ed.patch(i, {"pose": {"x": x}})
    ed.patch(i, {"pose": {"y": 5}})
    ed.undo()
    assert (ed.scene.get(i).pose.x, ed.scene.get(i).pose.y) == (3, 0)
    ed.undo()
    assert ed.scene.get(i).pose.x == 0
    ed.redo()
    assert ed.scene.get(i).pose.x == 3
    monkeypatch.setattr("prodsim.editor.ONE_STEP", 0)
    ed.patch(i, {"pose": {"x": 4}})
    ed.patch(i, {"pose": {"x": 5}})
    ed.undo()
    assert ed.scene.get(i).pose.x == 4


def test_import_stl_with_unit_and_errors(ed):
    data = binary_stl(cube_triangles())
    asset = ed.project.import_file(data, "Würfel.stl", 25.4)
    v, _ = ed.project.assets[asset].triangles(0)
    assert v.max() == pytest.approx(254)
    for name in ("x.step", "x.obj"):
        with pytest.raises(ValueError, match="STEP"):
            ed.project.import_file(b"abc", name)


def test_magazine_keeps_numbered_parts(ed):
    mag = ed.insert_template("magazine", {"nx": 3, "ny": 1, "dx": 40})
    assert len(ed.scene.objects) == 1
    ed.patch(mag, {"magazine": {"geometry": box().model_dump(), "part_type": "Platine", "pool": 4}})
    parts = [o for o in ed.scene.objects if o.stock_of == mag]
    assert [o.name for o in parts] == ["Platine 1", "Platine 2", "Platine 3", "Platine 4"]
    assert [o.pose.x for o in parts] == [0, 40, 80, 0]
    ids = [o.id for o in parts]
    ed.patch(mag, {"magazine": {"dx": 50, "pool": 3}})
    parts = [o for o in ed.scene.objects if o.stock_of == mag]
    assert [o.id for o in parts] == ids[:3]
    assert [o.pose.x for o in parts] == [0, 50, 100]
    sim = Sim(ed.scene)
    assert sim.states[mag].count == 3
    ed.delete([mag])
    assert ed.scene.objects == []


def test_numbers_of_magazine_parts_are_used_again(ed, workspace):
    """The PLC has only 500 numbers, they must not run out while trays are tried out."""

    def parts():
        return {o.id for o in ed.scene.objects if o.stock_of}

    def tray():
        params = {"nx": 5, "ny": 2}
        return ed.insert_template("magazine", params), {
            "magazine": {"geometry": box().model_dump(), "pool": 10}
        }

    first, changes = tray()
    ed.patch(first, changes)
    numbers = parts()
    assert len(numbers) == 10
    ed.delete([first])
    assert ed.scene.spare == sorted(numbers)
    part = add(ed)
    assert part not in numbers  # the PLC program knows such an object by its number
    ed = Editor(workspace.open("Test"))
    second, changes = tray()
    ed.patch(second, changes)
    assert parts() == numbers and ed.scene.spare == []
    copy = ed.duplicate(second)
    assert len(parts()) == 20
    highest = ed.scene.next_id
    for _ in range(3):
        ed.delete([copy])
        copy = ed.duplicate(second)
    assert ed.scene.next_id == highest + 3  # only the trays themselves took new numbers


def test_nothing_hangs_on_a_magazine_part_in_the_layout(ed):
    """The parts come and go, only the PLC attaches something to them."""
    mag = ed.insert_template("magazine", {})
    ed.patch(mag, {"magazine": {"geometry": box().model_dump()}})
    part = next(o.id for o in ed.scene.objects if o.stock_of)
    other = add(ed)
    with pytest.raises(ValueError, match="aus einem Magazin"):
        ed.patch(other, {"parent": part})
    ed.patch(other, {"parent": mag})


def test_numbers_of_magazine_parts_after_undo_and_redo(ed):
    mag = ed.insert_template("magazine", {})
    for pool in (4, 2, 5):
        ed.patch(mag, {"magazine": {"geometry": box().model_dump(), "pool": pool}})
        ed._last = ("", 0.0)  # a step of its own
    states = [ed.scene]
    while ed.undo_stack:
        ed.undo()
        states.insert(0, ed.scene)
    while ed.redo_stack:
        ed.redo()
    for scene in states:
        ids = [o.id for o in scene.objects]
        assert not set(ids) & set(scene.spare)
    assert len({o.id for scene in states for o in scene.objects}) == 1 + 5


def test_copy_of_a_sensor_has_no_variable(ed):
    light = add(ed, "beam")
    ed.patch(light, {"sensor": {"symbol": "MAIN.bLight"}})
    copy = ed.duplicate(light)
    assert (ed.scene.get(light).sensor.symbol, ed.scene.get(copy).sensor.symbol) == ("MAIN.bLight", "")


def test_unused_bodies_go_when_the_project_is_opened(ed, workspace):
    robot = add(ed, "robot")
    for l1 in (410, 420, 430):
        ed.change_template(robot, {"l1": l1})
    imported = ed.project.import_file(binary_stl(cube_triangles()), "Würfel.stl")
    mag = ed.insert_template("magazine", {})
    ed.patch(mag, {"magazine": {"geometry": ed.scene.get(robot).geometry.model_dump()}})
    kept = {imported, ed.scene.get(robot).template.asset}
    assert len(ed.project.assets) == 5  # undo needs the old ones
    again = workspace.open("Test")
    assert Editor(again).scene == ed.scene
    assert set(again.assets) == kept
    assert len(list(again.assets.folder.iterdir())) == 2 * len(kept)


def test_settings(ed):
    ed.patch_scene({"ads": {"enabled": True, "ip": "10.0.0.1"}, "collision": False})
    assert (ed.scene.ads.ip, ed.scene.ads.plc_port, ed.scene.collision) == ("10.0.0.1", 851, False)
    with pytest.raises(ValueError):
        ed.patch_scene({"objects": []})


def test_workspace(workspace):
    workspace.create("Zelle 1")
    for name in ("Zelle 1", "../x", "", "a/b", ".versteckt"):
        with pytest.raises(ValueError):
            workspace.create(name)
    with pytest.raises(ValueError):
        workspace.open("../Zelle 1")
    ed = Editor(workspace.open("Zelle 1"))
    ed.insert_template("table", {})
    copy = workspace.copy("Zelle 1", "Zelle 2")
    assert copy.load() == ed.scene
    geometry = copy.load().objects[0].geometry
    assert isinstance(geometry, Geometry) and geometry.asset in copy.assets
    assert set(workspace.projects()) == {"Zelle 1", "Zelle 2"}


def test_every_camera_has_its_own_port(ed):
    def port(i):
        return ed.scene.get(i).camera.port

    a, b = add(ed, "camera"), add(ed, "camera")
    assert (port(a), port(b)) == (8101, 8102)
    ed.delete([a])
    copy = ed.duplicate(b)
    assert port(copy) == 8101
    ed.patch(copy, {"camera": {"port": 9000}})
    with pytest.raises(ValueError, match="Den Port 9000 benutzt schon „Kamera 2"):
        ed.patch(b, {"camera": {"port": 9000}})


def test_camera_from_the_data_sheet(ed):
    i = ed.insert_template("camera", {"width": 2448, "height": 2048, "focal": 16, "distance": 400})
    camera, pose = ed.scene.get(i).camera, ed.scene.get(i).pose
    assert (camera.fx, camera.fy, camera.cx, camera.cy) == (4637.681, 4637.681, 1223.5, 1023.5)
    assert pose == Pose(z=400, w=180)  # looks down
    with pytest.raises(ValueError, match="„Breite“ muss ein Vielfaches von 8 sein"):
        ed.insert_template("camera", {"width": 1001})
    with pytest.raises(ValueError, match="Verzeichnung"):
        ed.patch(i, {"camera": {"distortion": [-9, 0, 0, 0, 0], "fx": 1000}})
