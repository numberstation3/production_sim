"""Projects on the disk: names, trash and a project as one file."""

import io
import zipfile

import pytest
from test_cad import binary_stl, cube_triangles

from prodsim import archive
from prodsim.editor import Editor
from prodsim.model import Pose
from prodsim.project import Workspace


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path)


@pytest.fixture
def cell(workspace):
    """Project with an imported body, a kinematic with its own bodies and settings."""
    editor = Editor(workspace.create("Zelle Süd"))
    asset = editor.project.import_file(binary_stl(cube_triangles()), "Würfel.stl")
    editor.insert_asset(asset, pose=Pose(x=12.5))
    editor.insert_template("gripper", {})
    editor.patch_scene({"ads": {"ip": "10.0.0.7"}})
    return editor.project


def packed(**files):
    """ZIP file with these texts."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return data.getvalue()


def test_project_as_a_file(workspace, cell):
    unused = cell.import_file(binary_stl(2 * cube_triangles()), "Rest.stl")
    (cell.folder / "recordings").mkdir()
    (cell.folder / "recordings/film.rec").write_bytes(b"x")
    data = archive.pack(cell)
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert names[0] == "Zelle Süd/project.json"
    assert not [n for n in names if unused in n or "recordings" in n]

    # on another computer
    other = Workspace(workspace.root / "other")
    other.root.mkdir()
    copy = archive.unpack(other, data, "Zelle Süd.zip")
    assert copy.name == "Zelle Süd" and list(other.projects()) == ["Zelle Süd"]
    assert copy.load() == cell.load()
    assert {*copy.assets} == {*cell.assets} - {unused}
    assert all((copy.assets.folder / p.name).read_bytes() == p.read_bytes()
               for p in cell.assets.folder.iterdir() if unused not in p.name)  # fmt: skip
    assert Editor(copy).insert_template("box", {}) == cell.load().next_id  # numbers go on


def test_a_loaded_project_never_replaces_another_one(workspace, cell):
    data = archive.pack(cell)
    names = ["Zelle Süd.zip", "Zelle Süd.zip", "Zelle Süd (1).zip", "../§$%.zip", "Papierkorb.zip", ".zip"]
    found = [archive.unpack(workspace, data, n).name for n in names]
    assert found == ["Zelle Süd 2", "Zelle Süd 3", "Zelle Süd (1)", "Projekt", "Papierkorb 2", "zip"]
    assert set(workspace.projects()) == {"Zelle Süd", *found}
    assert not [p for p in workspace.root.iterdir() if p.name.startswith(".")]  # nothing is left over


def test_folder_packed_by_hand(workspace, cell):
    """The file may be made with any program: without the folder, or with other files in it."""
    folder = cell.folder
    files = {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    for root in ("", "Zelle/", "a/b/"):
        extra = {"__MACOSX/x": "x", f"{root}notes.txt": "x", f"{root}assets/../../../evil.json": "x"}
        data = packed(**{root + name: text for name, text in files.items()}, **extra)
        project = archive.unpack(workspace, data, "Von Hand.zip")
        assert project.load() == cell.load()
        assert {str(p.relative_to(project.folder)) for p in project.folder.rglob("*") if p.is_file()} == set(
            files
        )
    assert not list(workspace.root.parent.rglob("evil.json"))


@pytest.mark.parametrize(
    ("data", "text"),
    [
        (b"", "beschädigt oder keine Projektdatei"),
        (b"ISO-10303-21;", "beschädigt oder keine Projektdatei"),
        (packed(**{"Zelle/readme.txt": "x"}), "Darin fehlt project.json"),
        (packed(**{"a/project.json": "{}", "b/project.json": "{}"}), "Darin sind mehrere Projekte"),
        (packed(**{"project.json": "{"}), "passt nicht zu dieser Version des Simulators (project.json: "),
        (packed(**{"project.json": '{"version": 2}'}), "Version des Simulators (version: "),
        (packed(**{"project.json": b"\xff"}), "lässt sich nicht laden"),
        (
            packed(**{"project.json": '{"objects": [{"id": 1, "name": "A", "parent": 7}]}'}),
            "A: Das Elternobjekt 7 gibt es nicht",
        ),
    ],
)
def test_other_files_are_refused(workspace, data, text):
    with pytest.raises(ValueError, match=r"^x\.zip ") as e:
        archive.unpack(workspace, data, "x.zip")
    assert text in str(e.value)
    assert not list(workspace.root.iterdir())


def test_damaged_file(workspace, cell):
    data = archive.pack(cell)
    for broken in (data[:-100], data[: len(data) // 2], data[:3000] + bytes(200) + data[3200:]):
        with pytest.raises(ValueError, match=r"^x\.zip "):
            archive.unpack(workspace, broken, "x.zip")
    assert list(workspace.projects()) == ["Zelle Süd"]


def test_no_file_without_a_part_of_the_cell(workspace, cell):
    """Better no file than a backup that is not complete."""
    part = cell.load().objects[0]
    data = archive.pack(cell)
    z = zipfile.ZipFile(io.BytesIO(data))
    files = {n: z.read(n) for n in z.namelist()}
    glb = f"Zelle Süd/assets/{part.geometry.asset}.glb"
    for changed in ({n: d for n, d in files.items() if n != glb}, files | {glb: b"glTF"}):
        with pytest.raises(ValueError, match="Der Körper von „Würfel“ fehlt oder ist beschädigt"):
            archive.unpack(workspace, packed(**changed), "x.zip")
    (cell.folder / f"assets/{part.geometry.asset}.glb").unlink()
    with pytest.raises(ValueError, match="Der Körper von „Würfel“ fehlt oder ist beschädigt"):
        archive.pack(Workspace(workspace.root).open("Zelle Süd"))


def test_size_limit(workspace, cell, monkeypatch):
    monkeypatch.setattr(archive, "LIMIT", 1000)
    with pytest.raises(ValueError, match="zu groß"):
        archive.unpack(workspace, archive.pack(cell), "x.zip")


def test_rename(workspace, cell):
    editor = Editor(cell)
    asset = cell.load().objects[0].geometry.asset
    workspace.create("Andere")
    for name, text in (
        ("Andere", "schon ein Projekt „Andere“"),
        ("a/b", "Bitte einen Namen"),
        ("papierkorb", "schon ein Projekt „papierkorb“"),
    ):
        with pytest.raises(ValueError, match=text):
            workspace.rename(cell, name)
    workspace.rename(cell, " Zelle Nord ")
    assert set(workspace.projects()) == {"Zelle Nord", "Andere"}
    # it is still open: changes and bodies go to the new place
    editor.insert_template("box", {})
    assert len(workspace.open("Zelle Nord").load().objects) == len(editor.scene.objects)
    assert cell.name == "Zelle Nord" and asset in cell.assets
    assert not (workspace.root / "Zelle Süd").exists()
    workspace.rename(cell, "Zelle Nord")  # the same name is no error


def test_deleted_projects_can_be_taken_back(workspace, cell):
    before = cell.load()
    places = [workspace.delete("Zelle Süd")]
    assert not workspace.projects()
    workspace.create("Zelle Süd")
    places.append(workspace.delete("Zelle Süd"))
    assert [str(p.relative_to(workspace.root)) for p in places] == [
        "Papierkorb/Zelle Süd",
        "Papierkorb/Zelle Süd 2",
    ]
    places[0].rename(workspace.root / "Zelle Süd")
    assert workspace.open("Zelle Süd").load() == before
    with pytest.raises(ValueError, match="gibt es nicht"):
        workspace.delete("Papierkorb")


def test_what_cannot_be_saved_is_not_done(cell, monkeypatch):
    editor = Editor(cell)
    editor.insert_template("box", {})
    editor.undo()
    before, saved = editor.scene, cell.load()
    steps = len(editor.undo_stack), len(editor.redo_stack)

    def full(*_):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr("prodsim.project.os.replace", full)
        for action in (lambda: editor.insert_template("box", {}), editor.redo):
            with pytest.raises(OSError):
                action()
    assert editor.scene is before and cell.load() == saved
    assert (len(editor.undo_stack), len(editor.redo_stack)) == steps
    editor.redo()
    assert cell.load() == editor.scene != before
