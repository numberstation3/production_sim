import struct

import numpy as np
import pytest

from prodsim import cad, frames


@pytest.fixture(scope="module")
def step_file(tmp_path_factory):
    """Assembly: a blue plate with a hole and the same red pin twice, one of them moved and turned."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
    from OCP.Quantity import Quantity_Color, Quantity_TypeOfColor
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

    doc = cad.new_document()
    shapes = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    drill = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 15, -5), gp_Dir(0, 0, 1)), 4, 20).Shape()
    plate = BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(60, 30, 10).Shape(), drill).Shape()
    pin = BRepPrimAPI_MakeCylinder(4, 25).Shape()

    def part(shape, name, rgb):
        label = shapes.AddShape(shape, False)
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name, True))
        color = Quantity_Color(*rgb, Quantity_TypeOfColor.Quantity_TOC_RGB)
        colors.SetColor(label, color, XCAFDoc_ColorType.XCAFDoc_ColorSurf)
        return label

    def at(m):
        t = gp_Trsf()
        t.SetValues(*(float(c) for c in m[:3].reshape(-1)))
        return TopLoc_Location(t)

    plate, pin = part(plate, "Grundplatte", (0, 0, 1)), part(pin, "Stift Ø8", (1, 0, 0))
    top = shapes.NewShape()
    TDataStd_Name.Set_s(top, TCollection_ExtendedString("Baugruppe", True))
    shapes.AddComponent(top, plate, at(np.eye(4)))
    shapes.AddComponent(top, pin, at(frames.pose_to_mat(20, 15, 0, 0, 0, 0)))
    shapes.AddComponent(top, pin, at(frames.pose_to_mat(100, 0, 50, 0, 90, 0)))
    shapes.UpdateAssemblies()
    path = tmp_path_factory.mktemp("step") / "Baugruppe.step"
    writer = STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.SetColorMode(True)
    writer.Transfer(doc, STEPControl_StepModelType.STEPControl_AsIs)
    writer.Write(str(path))
    return path


@pytest.fixture(scope="module")
def asset(step_file):
    return cad.import_file(step_file)


def volume(asset, node):
    v, t = asset.triangles(node)
    return float(np.einsum("ij,ij->", v[t[:, 0]], np.cross(v[t[:, 1]], v[t[:, 2]])) / 6)


def test_step_tree(asset):
    names = [n.name for n in asset.nodes]
    assert names == ["Baugruppe", "Baugruppe", "Grundplatte", "Stift Ø8", "Stift Ø8"]
    assert asset.nodes[3].mesh == asset.nodes[4].mesh  # equal parts share the mesh
    assert asset.children(1) == [2, 3, 4]


def test_step_placement(asset):
    v, _ = asset.triangles(0)
    assert np.allclose(v.min(axis=0), (0, -4, 0), atol=0.1)
    assert np.allclose(v.max(axis=0), (125, 30, 54), atol=0.1)
    v, _ = asset.triangles(4)  # in its own frame
    assert np.allclose(v.max(axis=0), (4, 4, 25), atol=0.1)


def test_step_volume_and_normals(asset):
    """Triangles are oriented outwards and fit the exact volume."""
    assert volume(asset, 2) == pytest.approx(60 * 30 * 10 - np.pi * 16 * 10, rel=2e-3)
    assert volume(asset, 3) == pytest.approx(np.pi * 16 * 25, rel=5e-3)
    for m in asset.meshes:
        a, b, c = (m.vertices[m.triangles[:, k]] for k in range(3))
        face = np.cross(b - a, c - a)
        assert np.all(np.einsum("ij,ij->i", face, m.normals[m.triangles[:, 0]]) > 0)
        assert np.allclose(np.linalg.norm(m.normals, axis=1), 1, atol=1e-5)


def test_step_colours(asset):
    assert np.allclose(asset.meshes[asset.nodes[2].mesh].colors, (0, 0, 1))
    assert np.allclose(asset.meshes[asset.nodes[3].mesh].colors, (1, 0, 0))


def test_step_surfaces_for_picking(asset):
    plate = asset.meshes[asset.nodes[2].mesh]
    holes = [f for f in plate.faces if f["kind"] == "cylinder"]
    assert len(holes) == 1
    assert holes[0]["p"] == pytest.approx([20, 15, 5], abs=0.01)
    assert np.abs(holes[0]["d"]) == pytest.approx([0, 0, 1])
    assert holes[0]["r"] == 4
    planes = [f for f in plate.faces if f["kind"] == "plane"]
    assert len(planes) == 6
    assert sorted(tuple(np.round(f["d"], 6)) for f in planes) == sorted(
        [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    )


def test_step_edges(asset):
    plate, pin = (asset.meshes[asset.nodes[k].mesh] for k in (2, 3))
    assert len(plate.edges) % 2 == 0
    # 12 edges of the box, two circles; the seam of the cylinder is no edge
    length = np.linalg.norm(plate.edges[1::2] - plate.edges[::2], axis=1).sum()
    assert length == pytest.approx(4 * (60 + 30 + 10) + 2 * 2 * np.pi * 4, rel=2e-3)
    length = np.linalg.norm(pin.edges[1::2] - pin.edges[::2], axis=1).sum()
    assert length == pytest.approx(2 * 2 * np.pi * 4, rel=5e-3)


def test_save_and_load(asset, tmp_path):
    asset.save(tmp_path, "a1")
    again = cad.Asset.load(tmp_path, "a1")
    assert [n.name for n in again.nodes] == [n.name for n in asset.nodes]
    for k in range(len(asset.nodes)):
        (v1, t1), (v2, t2) = asset.triangles(k), again.triangles(k)
        assert np.allclose(v1, v2, atol=1e-4)
        assert np.array_equal(t1, t2)
    assert again.meshes[0].faces == asset.meshes[0].faces


def cube_triangles():
    s = 10.0
    v = np.array([[x, y, z] for z in (0, s) for y in (0, s) for x in (0, s)])
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return v[[tri for a, b, c, d in quads for tri in ((a, b, c), (a, c, d))]]


def binary_stl(tri, header=b"solid looks like ascii"):
    body = b"".join(struct.pack("<12fH", 0, 0, 0, *t.reshape(-1), 0) for t in tri)
    return header.ljust(80, b"\0") + struct.pack("<I", len(tri)) + body


def ascii_stl(tri):
    lines = ["solid cube"]
    for t in tri:
        lines += ["facet normal 0 0 0", "outer loop"]
        lines += ["vertex " + " ".join(f"{c:e}" for c in p) for p in t]
        lines += ["endloop", "endfacet"]
    return "\n".join([*lines, "endsolid cube"]).encode()


@pytest.mark.parametrize("write", [binary_stl, ascii_stl])
def test_stl(write, tmp_path):
    path = tmp_path / "Würfel.STL"
    path.write_bytes(write(cube_triangles()))
    asset = cad.import_file(path)
    assert asset.nodes[0].name == "Würfel"
    assert volume(asset, 0) == pytest.approx(1000)
    mesh = asset.meshes[0]
    assert len(mesh.vertices) == 24  # sharp edges: every corner once for each of its 3 sides
    assert np.allclose(np.abs(mesh.normals).max(axis=1), 1)


def test_stl_smooth_surface():
    """Normals of a finely divided cylinder point away from its axis."""
    a = np.linspace(0, 2 * np.pi, 49)
    p = np.stack([10 * np.cos(a), 10 * np.sin(a), np.zeros(49)], axis=1)
    q = p + np.array([0, 0, 20])
    tri = np.array([t for k in range(48) for t in ((p[k], p[k + 1], q[k + 1]), (p[k], q[k + 1], q[k]))])
    mesh = cad.read_stl(binary_stl(tri), "Rohr").meshes[0]
    assert len(mesh.vertices) == 96
    out = mesh.vertices * [1, 1, 0] / 10
    assert np.allclose(np.einsum("ij,ij->i", out, mesh.normals), 1, atol=1e-3)


@pytest.mark.parametrize("name", ["x.stl", "x.step", "x.obj"])
def test_unreadable_files(name, tmp_path):
    path = tmp_path / name
    path.write_bytes(b"this is no CAD file")
    with pytest.raises(ValueError):
        cad.import_file(path)
