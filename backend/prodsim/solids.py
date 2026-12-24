"""Toolbox for generated solids (OpenCascade): templates and the demo project.

All dimensions in mm. Boxes and cylinders stand on their position like the simple
bodies of the simulator (z from 0 upwards).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCylinder,
    BRepPrimAPI_MakePrism,
    BRepPrimAPI_MakeSphere,
)
from OCP.GeomAbs import GeomAbs_CurveType
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.TopAbs import TopAbs_ShapeEnum
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Compound, TopoDS_Shape

from . import frames
from .cad import Asset, Mesh, Node, _concat, _mesh_of_shape, new_document

Point = Sequence[float]
Body = tuple[TopoDS_Shape, str]  # solid and its colour '#rrggbb'

X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)

# colours of the generated machines
BODY, DARK, STEEL, ALU, ACCENT = "#e6e9ec", "#3b4148", "#a9b1b9", "#c9ced3", "#0f8a8f"


def box(x: float, y: float, z: float, at: Point = (0, 0, 0)) -> TopoDS_Shape:
    """Box, centred in x and y."""
    return BRepPrimAPI_MakeBox(gp_Pnt(at[0] - x / 2, at[1] - y / 2, at[2]), x, y, z).Shape()


def cylinder(d: float, h: float, at: Point = (0, 0, 0), axis: Point = Z) -> TopoDS_Shape:
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*at), gp_Dir(*axis)), d / 2, h).Shape()


def bolt(d: float, width: float, at: Point = (0, 0, 0)) -> TopoDS_Shape:
    """Cylinder along Y, centred at its position."""
    return cylinder(d, width, (at[0], at[1] - width / 2, at[2]), Y)


def sphere(d: float, at: Point = (0, 0, 0)) -> TopoDS_Shape:
    return BRepPrimAPI_MakeSphere(gp_Pnt(*at), d / 2).Shape()


def plate(x: float, y: float, z: float, r: float, at: Point = (0, 0, 0)) -> TopoDS_Shape:
    """Box with rounded vertical edges."""
    return fillet(box(x, y, z, at), r, lambda e: abs(e.direction[2]) > 0.99)


def prism(outline: Sequence[tuple[float, float]], width: float) -> TopoDS_Shape:
    """Outline in the XZ plane, extruded along Y and centred."""
    polygon = BRepBuilderAPI_MakePolygon()
    for x, z in outline:
        polygon.Add(gp_Pnt(x, -width / 2, z))
    polygon.Close()
    face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, width, 0)).Shape()


def fuse(first: TopoDS_Shape, *others: TopoDS_Shape) -> TopoDS_Shape:
    for other in others:
        first = BRepAlgoAPI_Fuse(first, other).Shape()
    unify = ShapeUpgrade_UnifySameDomain(first, True, True, False)
    unify.Build()
    return unify.Shape()


def cut(shape: TopoDS_Shape, *tools: TopoDS_Shape) -> TopoDS_Shape:
    for tool in tools:
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    return shape


class Edge:
    """What the selection of edges for a fillet needs."""

    def __init__(self, edge):
        self.edge = edge
        curve = BRepAdaptor_Curve(edge)
        a, b = curve.FirstParameter(), curve.LastParameter()
        p, q, m = (curve.Value(t) for t in (a, b, (a + b) / 2))
        self.line = curve.GetType() == GeomAbs_CurveType.GeomAbs_Line
        d = np.array([q.X() - p.X(), q.Y() - p.Y(), q.Z() - p.Z()])
        length = float(np.linalg.norm(d))
        self.direction = d / length if self.line and length > 0 else np.zeros(3)
        self.middle = (m.X(), m.Y(), m.Z())


def fillet(shape: TopoDS_Shape, r: float, select: Callable[[Edge], bool] = lambda e: True) -> TopoDS_Shape:
    """Round the selected edges. A radius that does not fit leaves the edges sharp."""
    edges: list[Edge] = []
    ex = TopExp_Explorer(shape, TopAbs_ShapeEnum.TopAbs_EDGE)
    while ex.More():
        edge = TopoDS.Edge(ex.Current())
        if not any(edge.IsSame(e.edge) for e in edges):
            edges.append(Edge(edge))
        ex.Next()
    chosen = [e.edge for e in edges if select(e)]
    if not chosen:
        return shape
    try:
        maker = BRepFilletAPI_MakeFillet(shape)
        for edge in chosen:
            maker.Add(r, edge)
        maker.Build()
        return maker.Shape() if maker.IsDone() else shape
    except Exception:  # OpenCascade raises many different types
        return shape


def moved(shape: TopoDS_Shape, m: frames.Mat) -> TopoDS_Shape:
    return BRepBuilderAPI_Transform(shape, _trsf(m), True).Shape()


def _trsf(m: frames.Mat) -> gp_Trsf:
    t = gp_Trsf()
    t.SetValues(*(float(c) for c in np.asarray(m)[:3].reshape(-1)))
    return t


# ---------------------------------------------------------------------- colours


def linear_rgb(color: str) -> tuple[float, float, float]:
    """'#rrggbb' (sRGB) to linear RGB as used by OpenCascade and glTF."""
    c = [int(color[k : k + 2], 16) / 255 for k in (1, 3, 5)]
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
    return r, g, b


# ---------------------------------------------------------------------- results


def mesh(bodies: Sequence[Body], deviation: float | None = None) -> Mesh:
    """One mesh of several coloured solids. deviation: see _mesh_of_shape."""
    parts = [_mesh_of_shape(shape, linear_rgb(color), deviation=deviation) for shape, color in bodies]
    triangles, faces, first_vertex, first_triangle = [], [], 0, 0
    for m in parts:
        triangles.append(m.triangles.astype(np.int64) + first_vertex)
        faces += [f | {"first": f["first"] + first_triangle} for f in m.faces]
        first_vertex += len(m.vertices)
        first_triangle += len(m.triangles)
    columns = ([getattr(m, k) for m in parts] for k in ("vertices", "normals", "colors"))
    return _concat(*columns, triangles, [m.edges for m in parts], faces)


def asset(name: str, parts: Sequence[tuple[str, Sequence[Body]]], deviation: float | None = None) -> Asset:
    """Asset with one node for each part (node 1, 2, ...), each in its own frame.

    Parts with the same list of bodies share their mesh.
    """
    nodes = [Node(name, -1, np.eye(4))]
    meshes = []
    known: dict[int, int] = {}
    for title, bodies in parts:
        if id(bodies) not in known:
            known[id(bodies)] = len(meshes)
            meshes.append(mesh(bodies, deviation))
        nodes.append(Node(title, 0, np.eye(4), known[id(bodies)]))
    return Asset(name, nodes, meshes)


def compound(shapes: Sequence[TopoDS_Shape]) -> TopoDS_Compound:
    result = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(result)
    for s in shapes:
        builder.Add(result, s)
    return result


def write_step(path: Path, name: str, parts: Sequence[tuple[str, Sequence[Body], frames.Mat]]) -> None:
    """STEP file: a single part or an assembly of several parts."""
    from OCP.Quantity import Quantity_Color, Quantity_TypeOfColor
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

    doc = new_document()
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def named(label, title: str):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(title, True))
        return label

    def add(title: str, bodies: Sequence[Body]):
        shape = bodies[0][0] if len(bodies) == 1 else compound([s for s, _ in bodies])
        label = named(tool.AddShape(shape, False), title)
        for solid, color in bodies:
            c = Quantity_Color(*linear_rgb(color), Quantity_TypeOfColor.Quantity_TOC_RGB)
            target = label if len(bodies) == 1 else tool.AddSubShape(label, solid)
            colors.SetColor(target, c, XCAFDoc_ColorType.XCAFDoc_ColorSurf)
        return label

    if len(parts) == 1:
        add(name, parts[0][1])
    else:
        top = named(tool.NewShape(), name)
        known: dict[int, object] = {}
        for title, bodies, m in parts:
            if id(bodies) not in known:
                known[id(bodies)] = add(title, bodies)
            tool.AddComponent(top, known[id(bodies)], TopLoc_Location(_trsf(m)))
        tool.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.SetColorMode(True)
    writer.Transfer(doc, STEPControl_StepModelType.STEPControl_AsIs)
    writer.Write(str(path))
