"""Building blocks for the layout of a demo project. Every step uses the same functions as the browser."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Sequence
from typing import Any

from .. import demo
from .. import solids as so
from ..editor import Editor
from ..model import AxisLink, Geometry, Obj, Pose, Scene
from ..project import Project, Workspace
from .program import AXES, HOME


class Builder:
    def __init__(self, project: Project):
        self.project, self.ed = project, Editor(project)

    def body(self, key: str, bodies: Sequence[so.Body]) -> Geometry:
        asset = self.project.assets.add(so.asset(key, [(key, bodies)]), f"demo_{key}")
        return Geometry(type="mesh", asset=asset, node=1)

    def add(self, **fields: Any) -> int:
        def action(scene: Scene) -> int:
            scene.objects.append(Obj(id=scene.next_id, **fields))
            scene.next_id += 1
            return scene.next_id - 1

        return self.ed.change(action)

    def robot(self, on: int, pose: Pose) -> tuple[int, int]:
        """Six-axis robot, linked with the NC axes. Returns its MCS and its flange."""
        robot = self.ed.insert_template("robot", {}, on, pose)
        mcs, *joints = self.ed.scene.get(robot).template.ids[1:]
        for joint, name, q in zip(joints, AXES, HOME, strict=True):
            self.ed.patch(joint, {"axis": {"value": q, **nc(name)}})
        return mcs, joints[-1]

    def gripper(self, flange: int, params: dict[str, float], symbol: str, **axis: float) -> None:
        """Gripper that follows a variable of the PLC program."""
        grip = self.ed.insert_template("gripper", params, flange, Pose())
        link = AxisLink(source="plc", name=symbol).model_dump()
        for finger in self.ed.scene.get(grip).template.ids[1:3]:
            self.ed.patch(finger, {"axis": {**axis, "link": link}})


def nc(name: str) -> dict[str, Any]:
    """Link of an axis with the NC axis of this name."""
    return {"link": AxisLink(source="nc", name=name).model_dump()}


def create(workspace: Workspace, name: str, kind: str, build: Callable[[Builder], None]) -> Project:
    """kind: the program in stand_in.DEMOS that controls the project."""
    project = workspace.create(name)
    try:
        b = Builder(project)
        build(b)
        b.ed.patch_scene({"ads": {"enabled": True, "ip": demo.IP}})
        b.ed.change(lambda scene: setattr(scene, "demo", kind))
    except BaseException:
        shutil.rmtree(project.folder)  # nothing is better than half a project
        raise
    return project
