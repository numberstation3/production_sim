"""Import of STEP and STL files.

An asset is a tree of nodes with triangle meshes. It is stored as <id>.glb (what
the browser loads) and <id>.json (tree and the surfaces a user can pick).
"""

from __future__ import annotations

import json
import re
import struct
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import frames

GREY = (0.55, 0.57, 0.60)  # linear RGB of shapes without a colour
CREASE = 30.0  # STL: edges flatter than this are shown smooth, in degrees


@dataclass
class Mesh:
    vertices: np.ndarray  # (n, 3) float32, mm
    normals: np.ndarray  # (n, 3) float32
    colors: np.ndarray  # (n, 3) float32, linear RGB
    triangles: np.ndarray  # (m, 3) uint32
    edges: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float32))  # pairs of points
    # surfaces for picking: first and count of the triangles, kind, point, direction, radius
    faces: list[dict] = field(default_factory=list)


@dataclass
class Node:
    name: str
    parent: int  # index, -1 = root
    mat: frames.Mat  # relative to the parent
    mesh: int | None = None
    body: bool = False  # one of several solids of a part, no part of its own


@dataclass
class Asset:
    name: str
    nodes: list[Node]
    meshes: list[Mesh]

    def children(self, i: int) -> list[int]:
        return [k for k, n in enumerate(self.nodes) if n.parent == i]

    def global_mat(self, i: int) -> frames.Mat:
        m = np.eye(4)
        while i >= 0:
            m = self.nodes[i].mat @ m
            i = self.nodes[i].parent
        return m

    def triangles(self, node: int) -> tuple[np.ndarray, np.ndarray]:
        """Vertices and triangles of a node and its children in the frame of the node."""
        vs, ts, n = [np.zeros((0, 3))], [np.zeros((0, 3), np.int64)], 0
        todo = [(node, np.eye(4))]
        while todo:
            i, m = todo.pop()
            k = self.nodes[i].mesh
            if k is not None:
                v = self.meshes[k].vertices @ m[:3, :3].T + m[:3, 3]
                vs.append(v)
                ts.append(self.meshes[k].triangles.astype(np.int64) + n)
                n += len(v)
            todo += [(c, m @ self.nodes[c].mat) for c in self.children(i)]
        return np.concatenate(vs), np.concatenate(ts)

    # ------------------------------------------------------------ files

    def info(self) -> dict:
        """Tree and surfaces for the browser."""
        nodes = [
            {
                "name": n.name,
                "parent": n.parent,
                "mat": [round(float(c), 9) for c in n.mat.reshape(-1)],
                "mesh": n.mesh,
                "body": n.body,
            }
            for n in self.nodes
        ]
        return {"name": self.name, "nodes": nodes, "faces": [m.faces for m in self.meshes]}

    def save(self, folder: Path, asset_id: str) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{asset_id}.glb").write_bytes(write_glb(self))
        (folder / f"{asset_id}.json").write_text(json.dumps(self.info(), ensure_ascii=False), "utf-8")

    @staticmethod
    def load(folder: Path, asset_id: str) -> Asset:
        glb, info = ((folder / f"{asset_id}.{kind}").read_bytes() for kind in ("glb", "json"))
        return Asset.read(glb, info)

    @staticmethod
    def read(glb: bytes, tree: bytes, looks: bool = False) -> Asset:
        """The two files of an asset. looks: also normals and colours, only pictures need them."""
        info = json.loads(tree)
        nodes = [
            Node(n["name"], n["parent"], np.array(n["mat"], float).reshape(4, 4), n["mesh"], n["body"])
            for n in info["nodes"]
        ]
        meshes = read_glb(glb, looks)
        for m, faces in zip(meshes, info["faces"], strict=True):
            m.faces = faces
        return Asset(info["name"], nodes, meshes)


def import_file(path: Path, name: str | None = None, scale: float = 1.0) -> Asset:
    """Read a STEP or STL file. scale: mm per unit of an STL file, STEP files know their unit."""
    name = name or path.name
    suffix = Path(name).suffix.lower()
    if suffix in (".step", ".stp"):
        return read_step(path, Path(name).stem)
    if suffix == ".stl":
        return read_stl(path.read_bytes(), Path(name).stem, scale)
    raise ValueError(f"Dateityp {suffix or name} wird nicht unterstützt (STEP oder STL)")


# ---------------------------------------------------------------------- STEP


def read_step(path: Path, name: str) -> Asset:
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPCAFControl import STEPCAFControl_Reader

    doc = new_document()
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError("Die Datei ist keine lesbare STEP-Datei")
    if not reader.Transfer(doc):
        raise ValueError("Die STEP-Datei enthält keine Geometrie")
    asset = from_document(doc, name)
    if not asset.meshes:
        raise ValueError("Die STEP-Datei enthält keine Flächen")
    return asset


def new_document():
    from OCP.Message import Message, Message_Gravity
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFApp import XCAFApp_Application

    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)  # no statistics on the console
    fmt = TCollection_ExtendedString("BinXCAF")
    doc = TDocStd_Document(fmt)
    XCAFApp_Application.GetApplication_s().NewDocument(fmt, doc)
    return doc


def from_document(doc, name: str) -> Asset:
    """Tree and meshes of an XCAF document. Repeated parts share their mesh."""
    from OCP.collections import Sequence_TDF_Label
    from OCP.Quantity import Quantity_Color
    from OCP.TCollection import TCollection_AsciiString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDF import TDF_Label, TDF_Tool
    from OCP.TopAbs import TopAbs_ShapeEnum
    from OCP.TopExp import TopExp_Explorer
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool, XCAFDoc_ShapeTool

    shapes = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    kinds = (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen)

    def label_name(label) -> str:
        attr = TDataStd_Name()
        if not label.FindAttribute(TDataStd_Name.GetID_s(), attr):
            return ""
        return attr.Get().ToExtString().strip()

    def color_of(shape_or_label) -> tuple[float, float, float] | None:
        c = Quantity_Color()
        get = colors.GetColor_s if isinstance(shape_or_label, TDF_Label) else colors.GetColor
        for kind in kinds:
            if get(shape_or_label, kind, c):
                return c.Red(), c.Green(), c.Blue()
        return None

    nodes = [Node(name, -1, np.eye(4))]
    meshes: list[Mesh] = []
    known: dict[str, list[tuple[str, int]]] = {}  # part -> its solids as (name, mesh)

    def solids(label) -> list[tuple[str, int]]:
        entry = TCollection_AsciiString()
        TDF_Tool.Entry_s(label, entry)
        key = entry.ToCString()
        if key in known:
            return known[key]
        shape = XCAFDoc_ShapeTool.GetShape_s(label)
        base = color_of(label)
        parts = []
        ex = TopExp_Explorer(shape, TopAbs_ShapeEnum.TopAbs_SOLID)
        while ex.More():
            parts.append(ex.Current())
            ex.Next()
        if len(parts) < 2:
            parts = [shape]
        result = []
        for k, part in enumerate(parts):
            own = color_of(part) or base
            mesh = _mesh_of_shape(part, own or GREY, color_of)
            if len(mesh.triangles):
                meshes.append(mesh)
                result.append((f"Körper {k + 1}", len(meshes) - 1))
        known[key] = result
        return result

    def visit(label, parent: int) -> None:
        part = TDF_Label()
        if not XCAFDoc_ShapeTool.GetReferredShape_s(label, part):
            part = label
        mat = _trsf(XCAFDoc_ShapeTool.GetLocation_s(label).Transformation())
        # exporters often number the instances (NAUO12), the name of the part is more useful
        own = label_name(label)
        title = label_name(part) or own
        if own and not re.fullmatch(r"(NAUO|=>\[)?[\d:\]]*", own):
            title = own
        me = len(nodes)
        nodes.append(Node(title or f"Teil {me}", parent, mat))
        if XCAFDoc_ShapeTool.IsAssembly_s(part):
            seq = Sequence_TDF_Label()
            XCAFDoc_ShapeTool.GetComponents_s(part, seq, False)
            for i in range(1, seq.Length() + 1):
                visit(seq.Value(i), me)
            return
        parts = solids(part)
        if len(parts) == 1:
            nodes[me].mesh = parts[0][1]
        else:
            nodes.extend(Node(n, me, np.eye(4), k, body=True) for n, k in parts)

    free = Sequence_TDF_Label()
    shapes.GetFreeShapes(free)
    for i in range(1, free.Length() + 1):
        visit(free.Value(i), 0)
    return Asset(name, nodes, meshes)


def _trsf(t) -> frames.Mat:
    m = np.eye(4)
    m[:3, :] = [[t.Value(r, c) for c in range(1, 5)] for r in range(1, 4)]
    return m


def _mesh_of_shape(
    shape, color: tuple, face_color: Callable = lambda face: None, deviation: float | None = None
) -> Mesh:
    """Triangles, exact normals, sharp edges and surfaces of a B-rep shape.

    color: linear RGB of all faces for which face_color returns None.
    deviation: allowed distance of the triangles from the surface in mm, default by the size.
    """
    from OCP.Bnd import Bnd_Box
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepLib import BRepLib, BRepLib_ToolTriangulatedShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GeomAbs import GeomAbs_Shape, GeomAbs_SurfaceType
    from OCP.TopAbs import TopAbs_Orientation, TopAbs_ShapeEnum
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    if box.IsVoid():
        return _concat([], [], [], [], [], [])
    if deviation is None:
        deviation = float(np.clip(np.sqrt(box.SquareExtent()) / 1500, 0.02, 0.5))
    BRepMesh_IncrementalMesh(shape, deviation, False, 0.3, True)
    BRepLib.EncodeRegularity_s(shape, 0.03)

    vs, ns, cs, ts, es, faces = [], [], [], [], [], []
    n_vertices = n_triangles = 0
    seen_edges: set[tuple] = set()
    ex = TopExp_Explorer(shape, TopAbs_ShapeEnum.TopAbs_FACE)
    while ex.More():
        face = TopoDS.Face(ex.Current())
        ex.Next()
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None:
            continue
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(face, tri)
        m = _trsf(loc.Transformation())
        flip = face.Orientation() == TopAbs_Orientation.TopAbs_REVERSED
        points = [tri.Node(i) for i in range(1, tri.NbNodes() + 1)]
        v = np.array([(p.X(), p.Y(), p.Z()) for p in points]) @ m[:3, :3].T + m[:3, 3]
        dirs = [tri.Normal(i) for i in range(1, tri.NbNodes() + 1)]
        n = np.array([(d.X(), d.Y(), d.Z()) for d in dirs]) @ m[:3, :3].T
        t = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)], np.int64) - 1
        if flip:
            t = t[:, ::-1]
            n = -n
        vs.append(v)
        ns.append(n)
        cs.append(np.tile(face_color(face) or color, (len(v), 1)))
        ts.append(t + n_vertices)

        surface = BRepAdaptor_Surface(face)
        entry = {"first": n_triangles, "count": len(t)}
        kind = surface.GetType()
        if kind in (GeomAbs_SurfaceType.GeomAbs_Cylinder, GeomAbs_SurfaceType.GeomAbs_Cone):
            cylinder = kind == GeomAbs_SurfaceType.GeomAbs_Cylinder
            shape_data = surface.Cylinder() if cylinder else surface.Cone()
            axis = shape_data.Axis()
            p0, d0 = axis.Location(), axis.Direction()
            d = np.array([d0.X(), d0.Y(), d0.Z()])
            p = np.array([p0.X(), p0.Y(), p0.Z()])
            p = p + d * float(d @ (v.mean(axis=0) - p))  # point on the axis next to the surface
            radius = shape_data.Radius() if cylinder else shape_data.RefRadius()
            faces.append(entry | {"kind": "cylinder", "p": _r(p), "d": _r(d), "r": round(radius, 4)})
        elif kind == GeomAbs_SurfaceType.GeomAbs_Plane:
            p = (v.min(axis=0) + v.max(axis=0)) / 2
            faces.append(entry | {"kind": "plane", "p": _r(p), "d": _r(n[0]), "r": 0.0})
        n_vertices += len(v)
        n_triangles += len(t)

        edge_ex = TopExp_Explorer(face, TopAbs_ShapeEnum.TopAbs_EDGE)
        while edge_ex.More():
            edge = TopoDS.Edge(edge_ex.Current())
            edge_ex.Next()
            if BRep_Tool.IsClosed_s(edge, face):
                continue  # seam of a cylinder
            if BRep_Tool.MaxContinuity_s(edge) != GeomAbs_Shape.GeomAbs_C0:
                continue  # smooth transition
            poly = BRep_Tool.PolygonOnTriangulation_s(edge, tri, loc)
            if poly is None:
                continue
            line = v[[poly.Node(i) - 1 for i in range(1, poly.NbNodes() + 1)]]
            ends = sorted((tuple(np.round(line[0], 3)), tuple(np.round(line[-1], 3))))
            key = (*ends, tuple(np.round(line[len(line) // 2], 2)) if len(line) % 2 else len(line))
            if key not in seen_edges:
                seen_edges.add(key)
                es.append(np.stack([line[:-1], line[1:]], axis=1).reshape(-1, 3))
    return _concat(vs, ns, cs, ts, es, faces)


def _r(v: np.ndarray) -> list[float]:
    return [round(float(c), 6) + 0.0 for c in v]


def _concat(vs, ns, cs, ts, es, faces) -> Mesh:
    def join(parts, dtype):
        return np.concatenate(parts).astype(dtype) if parts else np.zeros((0, 3), dtype)

    f = np.float32
    return Mesh(join(vs, f), join(ns, f), join(cs, f), join(ts, np.uint32), join(es, f), faces)


# ---------------------------------------------------------------------- STL


def read_stl(data: bytes, name: str, scale: float = 1.0) -> Asset:
    corners = _stl_corners(data) * scale
    # corners closer than 0.1 um are the same point
    points, index = np.unique(np.round(corners.reshape(-1, 3), 4), axis=0, return_inverse=True)
    t = index.reshape(-1, 3)
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    if len(t) == 0:
        raise ValueError("Die STL-Datei enthält keine Dreiecke")
    normals = _crease_normals(points, t)
    # one vertex for each different pair of point and normal
    key = np.concatenate([t.reshape(-1, 1), np.round(normals * 500).astype(np.int64)], axis=1)
    _, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
    v = points[t.reshape(-1)[first]].astype(np.float32)
    mesh = Mesh(
        v,
        normals[first].astype(np.float32),
        np.tile(np.array(GREY, np.float32), (len(v), 1)),
        index.reshape(-1, 3).astype(np.uint32),
    )
    return Asset(name, [Node(name, -1, np.eye(4), 0)], [mesh])


def _stl_corners(data: bytes) -> np.ndarray:
    """Corners of the triangles (m, 3, 3) of a binary or ASCII file."""
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if len(data) >= 84 + 50 * count > 84:
            record = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            return np.frombuffer(data, record, count, 84)["v"].astype(float)
    numbers = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
    if not numbers or len(numbers) % 3:
        raise ValueError("Die Datei ist keine lesbare STL-Datei")
    return np.array(numbers, dtype=float).reshape(-1, 3, 3)


def _crease_normals(points: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Normals of the corners (3 m, 3): mean of the neighbour faces that are not
    separated by a sharp edge."""
    face = np.cross(points[t[:, 1]] - points[t[:, 0]], points[t[:, 2]] - points[t[:, 0]])
    length = np.linalg.norm(face, axis=1, keepdims=True)
    unit = face / np.where(length > 0, length, 1.0)
    corner_face = np.repeat(np.arange(len(t)), 3)
    order = np.argsort(t.reshape(-1), kind="stable")  # corners grouped by point
    _, start, count = np.unique(t.reshape(-1)[order], return_index=True, return_counts=True)
    # all pairs (a, b) of corners at the same point
    per_corner = np.repeat(count, count)
    a = np.repeat(np.arange(len(order)), per_corner)
    offset = np.arange(len(a)) - np.repeat(np.cumsum(per_corner) - per_corner, per_corner)
    b = np.repeat(np.repeat(start, count), per_corner) + offset
    fa, fb = corner_face[order[a]], corner_face[order[b]]
    near = np.einsum("ij,ij->i", unit[fa], unit[fb]) > np.cos(np.radians(CREASE))
    normals = np.zeros((len(order), 3))
    for k in range(3):
        normals[:, k] = np.bincount(order[a[near]], face[fb[near], k], len(order))
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    return normals / np.where(length > 0, length, 1.0)


# ---------------------------------------------------------------------- GLB


def write_glb(asset: Asset) -> bytes:
    """Binary glTF. Node k of the file is node k of the asset, named n<k>."""
    chunks: list[bytes] = []
    views: list[dict] = []
    accessors: list[dict] = []
    offset = 0

    def add(a: np.ndarray, component: int, kind: str, **extra) -> int:
        nonlocal offset
        raw = a.tobytes()
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw)})
        accessors.append(
            {"bufferView": len(views) - 1, "componentType": component, "count": len(a), "type": kind} | extra
        )
        raw += b"\0" * (-len(raw) % 4)
        chunks.append(raw)
        offset += len(raw)
        return len(accessors) - 1

    def points(a: np.ndarray) -> int:
        return add(a, 5126, "VEC3", min=a.min(axis=0).tolist(), max=a.max(axis=0).tolist())

    meshes = []
    for m in asset.meshes:
        rgba = np.ones((len(m.colors), 4))
        rgba[:, :3] = m.colors
        attributes = {
            "POSITION": points(m.vertices),
            "NORMAL": add(m.normals, 5126, "VEC3"),
            "COLOR_0": add(np.round(rgba * 65535).astype("<u2"), 5123, "VEC4", normalized=True),
        }
        flat = m.triangles.astype("<u4").reshape(-1)
        primitives = [{"attributes": attributes, "indices": add(flat, 5125, "SCALAR"), "material": 0}]
        if len(m.edges):
            primitives.append({"attributes": {"POSITION": points(m.edges)}, "mode": 1})
        meshes.append({"primitives": primitives})

    nodes = []
    for i, n in enumerate(asset.nodes):
        node: dict = {"name": f"n{i}", "matrix": n.mat.T.reshape(-1).tolist()}
        if n.mesh is not None:
            node["mesh"] = n.mesh
        if children := asset.children(i):
            node["children"] = children
        nodes.append(node)
    gltf = {
        "asset": {"version": "2.0", "generator": "prodsim"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": [{"pbrMetallicRoughness": {"metallicFactor": 0.1, "roughnessFactor": 0.6}}],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": offset}],
    }
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = b"".join(chunks)
    total = 12 + 8 + len(text) + 8 + len(body)
    head = struct.pack("<4sII", b"glTF", 2, total)
    json_head = struct.pack("<I4s", len(text), b"JSON")
    body_head = struct.pack("<I4s", len(body), b"BIN\0")
    return b"".join([head, json_head, text, body_head, body])


def read_glb(data: bytes, looks: bool = False) -> list[Mesh]:
    """Meshes of a file written by write_glb, without edges. looks: with normals and colours."""
    length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + length])
    body = 20 + length + 8

    def array(i: int, kind: str, columns: int) -> np.ndarray:
        a = gltf["accessors"][i]
        start = body + gltf["bufferViews"][a["bufferView"]]["byteOffset"]
        count = a["count"] * (1 if a["type"] == "SCALAR" else columns)
        return np.frombuffer(data, kind, count, start).reshape(-1, columns)

    def mesh(primitive: dict) -> Mesh:
        a = primitive["attributes"]
        normals = colors = np.zeros((0, 3), np.float32)
        if looks:
            normals = array(a["NORMAL"], "<f4", 3)
            colors = (array(a["COLOR_0"], "<u2", 4)[:, :3] / 65535).astype(np.float32)
        return Mesh(array(a["POSITION"], "<f4", 3), normals, colors, array(primitive["indices"], "<u4", 3))

    return [mesh(m["primitives"][0]) for m in gltf["meshes"]]


if __name__ == "__main__":  # import in an own process, see project.py
    _source, _name, _scale, _folder, _id = sys.argv[1:]
    import_file(Path(_source), _name, float(_scale)).save(Path(_folder), _id)
