"""Changes of the layout with undo and redo.

Every change works on a copy of the scene, is checked and then replaces it. So the
scene is always valid, and the old one is the undo step.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np
from pydantic import TypeAdapter

from . import frames
from .camera import lens
from .mechanism import mechanisms
from .model import WORLD, Geometry, Obj, Pose, Scene, TemplateUse
from .project import Project, free_name
from .templates import GENERATED, TEMPLATES, Built, Machine, Unreachable

STEPS = 200  # undo steps
ONE_STEP = 1.0  # seconds, equal changes in a row are undone together (slider, arrow keys)
FIRST_PORT = 8101  # of the cameras


class Editor:
    def __init__(self, project: Project):
        self.project = project
        self.scene = project.load()
        project.tidy(self.scene)
        self.undo_stack: list[Scene] = []
        self.redo_stack: list[Scene] = []
        self._last = ("", 0.0)  # what was changed last and when

    # ---------------------------------------------------------------- history

    def change(self, action: Callable[[Scene], Any], what: str = "") -> Any:
        """Do one step that can be undone. what: fast changes of the same thing are one step."""
        scene = self.scene.model_copy(deep=True)
        result = action(scene)
        _stock(scene)
        _drive(scene)
        _ports(scene)
        check(scene)
        now, old = time.monotonic(), self._set(scene)
        if not (what and self.undo_stack and what == self._last[0] and now - self._last[1] < ONE_STEP):
            self.undo_stack = [*self.undo_stack[1 - STEPS :], old]
        self._last = (what, now)
        self.redo_stack = []
        return result

    def undo(self) -> None:
        if self.undo_stack:
            self.redo_stack.append(self._set(self.undo_stack[-1]))
            self.undo_stack.pop()
            self._last = ("", 0.0)

    def redo(self) -> None:
        if self.redo_stack:
            self.undo_stack.append(self._set(self.redo_stack[-1]))
            self.redo_stack.pop()

    def _set(self, scene: Scene) -> Scene:
        """Save another scene and take it over; returns the one before. What cannot be saved is not done."""
        old = self.scene
        # numbers stay used after an undo, the PLC program may know them already
        scene.next_id = max(scene.next_id, old.next_id)
        parts = {o.id for o in old.objects if o.stock_of}
        scene.spare = sorted({*old.spare, *scene.spare, *parts} - {o.id for o in scene.objects})
        self.project.save(scene)
        self.scene = scene
        return old

    # ---------------------------------------------------------------- objects

    def insert_template(
        self, kind: str, params: dict[str, Any], parent: int = WORLD, pose: Pose | None = None
    ) -> int:
        """Add the objects of a template, returns the number of the first one."""
        built, full, asset = self._build(kind, params)

        def action(scene: Scene) -> int:
            ids = [_new_id(scene) for _ in built.objects]
            number = dict(zip((o.id for o in built.objects), ids, strict=True))
            for o in built.objects:
                o.id = number[o.id]
                if o.parent == WORLD:
                    o.parent = parent
                    if pose is not None:
                        o.pose = pose
                    o.name = _free_name(scene, o.name)
                else:
                    o.parent = number[o.parent]
                scene.objects.append(o)
            if TEMPLATES[kind].adjustable:
                scene.get(ids[0]).template = TemplateUse(kind=kind, params=full, ids=ids, asset=asset)
            return ids[0]

        return self.change(action)

    def change_template(self, oid: int, params: dict[str, Any]) -> None:
        """Other dimensions. What the user has changed by hand stays."""
        use = self.scene.get(oid).template
        if use is None:
            raise ValueError("Dieses Objekt stammt nicht aus einer Vorlage")
        old = self._build(use.kind, use.params, use.asset)[0]
        new, full, asset = self._build(use.kind, params)

        def action(scene: Scene) -> None:
            known = {o.id: o for o in scene.objects}
            for number, before, after in zip(use.ids, old.objects, new.objects, strict=True):
                o = known.get(number)
                if o is None:
                    continue
                for name in ("pose", "geometry", "axis", "sensor", "magazine"):
                    if name == "pose" and before.parent == WORLD:
                        continue
                    a, b = (getattr(t, name) and getattr(t, name).model_dump() for t in (before, after))
                    current = getattr(o, name)
                    merged = _merge(a, b, current and current.model_dump())
                    kind = type(o).model_fields[name]
                    setattr(o, name, _parse(kind, merged))
            if isinstance(new, Machine) and new.solve:
                motors = [(known[i], made) for i, made in zip(use.ids, new.objects, strict=True) if made.axis]
                try:
                    new.solve([o.axis.value for o, _ in motors])
                except Unreachable:  # the axes stand where the new dimensions do not allow it
                    for o, made in motors:
                        o.axis.value = made.axis.value
            scene.get(oid).template = TemplateUse(kind=use.kind, params=full, ids=use.ids, asset=asset)

        self.change(action)

    def _build(
        self, kind: str, params: dict[str, Any], asset: str | None = None
    ) -> tuple[Built, dict[str, Any], str]:
        """Objects, all parameters and the asset. asset: the bodies exist already."""
        if kind not in TEMPLATES:
            raise ValueError(f"Es gibt keine Vorlage {kind}")
        built, full = TEMPLATES[kind].make(params)
        if built.asset is None:
            return built, full, ""
        if asset is None:
            name = "t" + hashlib.sha1(json.dumps([kind, full], sort_keys=True).encode()).hexdigest()[:12]
            asset = name if name in self.project.assets else self.project.assets.add(built.asset(), name)
        for o in built.objects:
            if o.geometry and o.geometry.asset == GENERATED:
                o.geometry.asset = asset
        return built, full, asset

    def insert_asset(
        self, asset_id: str, split: str = "one", parent: int = WORLD, pose: Pose | None = None
    ) -> int:
        """Add an imported file. split: one = one object, parts = an object for each part."""
        asset = self.project.assets[asset_id]

        def action(scene: Scene) -> int:
            root = 0  # skip levels that hold nothing but the next one
            while asset.nodes[root].mesh is None and len(asset.children(root)) == 1:
                root = asset.children(root)[0]
            first = Obj(
                id=_new_id(scene),
                name=_free_name(scene, asset.name),
                parent=parent,
                pose=pose or Pose(),
                geometry=Geometry(type="mesh", asset=asset_id),
            )
            scene.objects.append(first)
            if split == "parts":
                first.geometry.node = root
                first.geometry.offset = Pose.of(asset.global_mat(root))
                self._split(scene, first, all_levels=True)
            return first.id

        return self.change(action)

    def split(self, oid: int) -> None:
        """Make an object of each part of the assembly."""

        def action(scene: Scene) -> None:
            if not self._split(scene, scene.get(oid)):
                raise ValueError("Die Geometrie dieses Objekts besteht nur aus einem Teil")

        self.change(action)

    def _split(self, scene: Scene, o: Obj, all_levels: bool = False) -> bool:
        g = o.geometry
        if g is None or g.type != "mesh":
            return False
        asset = self.project.assets[g.asset]
        node = g.node
        children = asset.children(node)
        while len(children) == 1 and asset.nodes[node].mesh is None:
            node = children[0]
            children = asset.children(node)
        if len(children) < 2:
            return False
        # frame of the node in the frame of the object
        base = g.offset.mat() @ frames.inv(asset.global_mat(g.node)) @ asset.global_mat(node)
        o.geometry = None
        for k in children:
            part = Obj(
                id=_new_id(scene),
                name=_free_name(scene, asset.nodes[k].name),
                parent=o.id,
                pose=Pose.of(base @ asset.nodes[k].mat),
                collide=o.collide,
                geometry=Geometry(type="mesh", asset=g.asset, node=k, color=g.color),
            )
            scene.objects.append(part)
            # a part that consists of several solids stays one object
            below = asset.children(k)
            if all_levels and below and not asset.nodes[below[0]].body:
                self._split(scene, part, all_levels)
        return True

    def patch(self, oid: int, changes: dict[str, Any], keep_world: bool = False) -> None:
        """Change fields of an object. Nested objects are merged, null removes them.

        keep_world: a new parent does not move the object.
        """
        self.patch_all({oid: changes}, keep_world)

    def patch_all(self, changes: dict[int, dict[str, Any]], keep_world: bool = False) -> None:
        """Change several objects in one step, for example the links of all axes of a robot."""

        def action(scene: Scene) -> None:
            closed = {i: m.name for m in mechanisms(scene.objects) for i in m.parts}
            for oid, fields in changes.items():
                o = scene.get(oid)
                if oid in closed and fields.keys() & {"parent", "pose"}:
                    raise ValueError(
                        f"{o.name} gehört zu „{closed[oid]}“, seine Lage folgt aus den Achsen und den Maßen"
                    )
                new = Obj.model_validate(_merge_patch(o.model_dump(), fields) | {"id": oid})
                if keep_world and new.parent != o.parent:
                    if _inside(scene, new.parent, oid):
                        raise ValueError("Ein Objekt kann nicht an einem seiner eigenen Teile hängen")
                    m = frames.inv(world(scene, new.parent)) @ world(scene, oid, own_axis=False)
                    new.pose = Pose.of(m)
                scene.objects[scene.objects.index(o)] = new
                _rename_type(scene, o.part_type, new.part_type)

        self.change(action, str(_fields(changes)))

    def move_origin(self, oid: int, frame: Pose, with_axis: bool = False) -> None:
        """Move the reference frame of an object. Its body and its children stay where they are.

        frame: the new frame in the old one. with_axis: the axis is the new Z afterwards.
        """

        def action(scene: Scene) -> None:
            o = scene.get(oid)
            for m in mechanisms(scene.objects):
                if oid in m.ids:
                    raise ValueError(f"Bei „{m.name}“ legen die Maße alle Koordinatensysteme fest")
            f = frame.mat()
            back = frames.inv(f)
            before = o.axis.mat(o.axis.value) if o.axis else np.eye(4)
            if o.axis and with_axis:
                o.axis.dir = (0.0, 0.0, 1.0)
            elif o.axis:
                o.axis.dir = tuple(round(float(c), 9) + 0.0 for c in back[:3, :3] @ np.array(o.axis.dir))
            after = o.axis.mat(o.axis.value) if o.axis else np.eye(4)
            o.pose = Pose.of(o.pose.mat() @ before @ f @ frames.inv(after))
            if o.geometry:
                o.geometry.offset = Pose.of(back @ o.geometry.offset.mat())
            for c in scene.objects:
                if c.parent == oid:
                    c.pose = Pose.of(back @ c.pose.mat())
                if c.mount and c.mount.to == o.part_type:
                    c.mount.pose = Pose.of(back @ c.mount.pose.mat())
            if o.mount:
                o.mount.pose = Pose.of(o.mount.pose.mat() @ f)

        self.change(action)

    def delete(self, ids: Iterable[int]) -> None:
        """Delete objects with everything that belongs to them."""

        def action(scene: Scene) -> None:
            gone = {i for top in ids for i in below(scene, top)}
            scene.objects = [o for o in scene.objects if o.id not in gone]
            for o in scene.objects:
                if o.ref in gone:
                    o.ref = WORLD

        self.change(action)

    def duplicate(self, oid: int) -> int:
        """Copy an object with everything below it, returns the number of the copy."""

        def action(scene: Scene) -> int:
            number = {i: _new_id(scene, bool(scene.get(i).stock_of)) for i in below(scene, oid)}
            for o in [o for o in scene.objects if o.id in number]:
                c = o.model_copy(deep=True)
                c.id = number[o.id]
                c.parent = number.get(o.parent, o.parent)
                c.ref = number.get(o.ref, o.ref)
                c.stock_of = number.get(o.stock_of, o.stock_of) if o.stock_of else None
                if o.id == oid:
                    c.name = _free_name(scene, o.name)
                    if o.geometry and not o.ptype:
                        o.ptype = c.ptype = o.name  # equal parts
                if c.template:
                    c.template.ids = [number.get(i, i) for i in c.template.ids]
                # only one object can write a variable
                if c.sensor:
                    c.sensor.symbol = ""
                if c.axis:
                    c.axis.at_min = c.axis.at_max = ""
                if c.camera:
                    c.camera.port = 0  # a free one
                scene.objects.append(c)
            return number[oid]

        return self.change(action)

    def patch_scene(self, changes: dict[str, Any]) -> None:
        """Settings of the project, not the objects."""
        if not changes.keys() <= {"collision", "collision_ignore", "ads"}:
            raise ValueError("Unbekannte Einstellung")

        def action(scene: Scene) -> None:
            new = Scene.model_validate(_merge_patch(scene.model_dump(), changes))
            scene.collision, scene.collision_ignore, scene.ads = new.collision, new.collision_ignore, new.ads

        self.change(action)


# ---------------------------------------------------------------------- scene


def world(scene: Scene, oid: int, own_axis: bool = True) -> frames.Mat:
    """World pose in the layout, axes at their manual values."""
    m = np.eye(4)
    first = True
    while oid != WORLD:
        o = scene.get(oid)
        if o.axis and (own_axis or not first):
            m = o.axis.mat(o.axis.value) @ m
        m = o.pose.mat() @ m
        oid, first = o.parent, False
    return m


def below(scene: Scene, top: int) -> list[int]:
    """The object and everything below it in the layout, parents first."""
    result = [top]
    for i in result:  # grows while it runs
        result += [o.id for o in scene.objects if i in (o.parent, o.stock_of) and o.id not in result]
    return result


def _inside(scene: Scene, oid: int, top: int) -> bool:
    while oid != WORLD:
        if oid == top:
            return True
        oid = scene.get(oid).parent
    return False


def check(scene: Scene) -> None:
    ids = [o.id for o in scene.objects]
    known = set(ids)
    if len(known) != len(ids):
        raise ValueError("Eine Objektnummer ist doppelt vergeben")
    for o in scene.objects:
        if not o.name.strip():
            raise ValueError("Ein Objekt braucht einen Namen")
        for number, what in (
            (o.parent, "Elternobjekt"),
            (o.ref, "Bezugsobjekt"),
            (o.stock_of or WORLD, "Magazin"),
        ):
            if number != WORLD and number not in known:
                raise ValueError(f"{o.name}: Das {what} {number} gibt es nicht")
    parent = {o.id: o.parent for o in scene.objects}
    stock = {o.id for o in scene.objects if o.stock_of}
    for o in scene.objects:
        if o.parent in stock:
            raise ValueError(f"{o.name}: An einem Teil aus einem Magazin lässt sich nichts befestigen")
        i, steps = o.parent, 0
        while i != WORLD:
            i, steps = parent[i], steps + 1
            if i == o.id or steps > len(ids):
                raise ValueError("Ein Objekt kann nicht an einem seiner eigenen Teile hängen")
    ports: dict[int, str] = {}
    for o in [o for o in scene.objects if o.camera]:
        lens.check(o.camera)
        if o.camera.port in ports:
            raise ValueError(f"Den Port {o.camera.port} benutzt schon „{ports[o.camera.port]}“")
        ports[o.camera.port] = o.name


def _new_id(scene: Scene, stock: bool = False) -> int:
    """stock: for a part of a magazine."""
    if stock and scene.spare:
        return scene.spare.pop(0)
    scene.next_id += 1
    return scene.next_id - 1


def _free_name(scene: Scene, name: str) -> str:
    used = {o.name for o in scene.objects}
    return free_name(name, used.__contains__)


def _rename_type(scene: Scene, old: str, new: str) -> None:
    """Let everything that refers to a part type follow a new name of its last part."""
    if old == new or any(o.part_type == old for o in scene.objects):
        return
    for o in scene.objects:
        for mount in (o.mount, o.magazine and o.magazine.mount):
            if mount and mount.to == old:
                mount.to = new
        if o.sensor:
            o.sensor.types = [new if t == old else t for t in o.sensor.types]
    pairs = [tuple(new if t == old else t for t in pair) for pair in scene.collision_ignore]
    scene.collision_ignore = pairs


def _stock(scene: Scene) -> None:
    """Keep the parts of the magazines as the magazines describe them.

    Each part is an object with a fixed number, because the PLC addresses it by that.
    """
    for mag in [o for o in scene.objects if o.magazine]:
        m = mag.magazine
        parts = [o for o in scene.objects if o.stock_of == mag.id]
        count = m.pool if m.geometry else 0
        extra = {o.id for o in parts[count:]}
        scene.objects = [o for o in scene.objects if o.id not in extra]
        parts = parts[:count]
        for _ in range(count - len(parts)):
            part = Obj(id=_new_id(scene, stock=True), name="", parent=mag.id, stock_of=mag.id)
            parts.append(part)
            scene.objects.append(part)
        for k, part in enumerate(parts):
            part.name, part.ptype, part.parent = f"{m.part_type} {k + 1}", m.part_type, mag.id
            part.pose = Pose.of(m.place(k)) if k < m.places else Pose()
            part.geometry = m.geometry.model_copy(deep=True)
            part.mount = m.mount.model_copy(deep=True) if m.mount else None
            part.collide, part.ref = mag.collide, mag.ref
    magazines = {o.id for o in scene.objects if o.magazine}
    scene.objects = [o for o in scene.objects if o.stock_of is None or o.stock_of in magazines]


def _ports(scene: Scene) -> None:
    """Each new camera gets a port of its own."""
    used = {o.camera.port for o in scene.objects if o.camera}
    for o in scene.objects:
        if o.camera and not o.camera.port:
            o.camera.port = next(p for p in range(FIRST_PORT, 65536) if p not in used)
            used.add(o.camera.port)


def _drive(scene: Scene) -> None:
    """Keep closed kinematics as their templates describe them.

    Only the motors can be moved, all other parts follow them.
    """
    known = {o.id: o for o in scene.objects}
    for m in mechanisms(scene.objects):
        motors = [known.get(i) for i in m.axes]
        if any(o is None or o.axis is None for o in motors):
            raise ValueError(f"„{m.name}“ braucht alle Achsen. Es lässt sich nur im Ganzen löschen")
        for i, part in m.parts.items():
            o = known.get(i)
            if o is None:
                continue
            o.parent, o.pose = m.parent[i], part.pose
            if part.axis:
                o.axis.type, o.axis.dir = part.axis.type, part.axis.dir
        try:
            poses = m.poses([o.axis.value for o in motors])
        except Unreachable as e:
            raise ValueError(f"{m.name}: {e}") from None
        for i, pose in poses.items():
            if i in known:
                known[i].pose = Pose.of(pose)


def _fields(changes: Any) -> Any:
    """Names of the changed fields without their values."""
    if not isinstance(changes, dict):
        return None
    return {k: _fields(v) for k, v in changes.items()}


def _merge(old: Any, new: Any, current: Any) -> Any:
    """Take over the difference between old and new where current is still the old value."""
    if all(isinstance(v, dict) for v in (old, new, current)):
        return {k: _merge(old.get(k), new.get(k), v) for k, v in current.items()}
    return new if current == old else current


def _merge_patch(data: Any, changes: Any) -> Any:
    """JSON merge patch (RFC 7396), but null stays as a value."""
    if not isinstance(changes, dict) or not isinstance(data, dict):
        return changes
    return data | {k: _merge_patch(data.get(k), v) for k, v in changes.items()}


def _parse(field: Any, value: Any) -> Any:
    """Dictionary to the model class of the field."""
    return TypeAdapter(field.annotation).validate_python(value)
