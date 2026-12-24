"""Closed kinematics in a scene, for example a delta robot.

In an arm with one axis after the other each object hangs on the one before, so its pose
follows by itself. In a closed kinematic the rods and the platform depend on all motors
together. Their poses come from the template that made them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .frames import Mat
from .model import Obj
from .templates import Machine, machine


class Mechanism:
    """A closed kinematic with the numbers that its objects have in the scene."""

    def __init__(self, top: Obj, made: Machine, ids: Sequence[int]):
        number = dict(zip((o.id for o in made.objects), ids, strict=True))
        self.top = top.id
        self.name = top.name
        self.ids = list(ids)
        self.flange = ids[-1]
        self.axes = [number[o.id] for o in made.objects if o.axis]  # in the order of the motors
        self.parts = {number[o.id]: o for o in made.objects[1:]}  # as the template describes them
        self.parent = {number[o.id]: number[o.parent] for o in made.objects[1:]}
        self._number = {o.name: number[o.id] for o in made.objects}
        self._solve = made.solve

    def poses(self, values: Sequence[float]) -> dict[int, Mat]:
        """Poses of the driven parts for these positions of the motors.

        They are relative to the parent in the template and do not contain the motion of an
        own axis. Raises Unreachable if the parts cannot follow the motors.
        """
        assert self._solve is not None
        return {self._number[name]: m for name, m in self._solve(values).items()}


def mechanisms(objects: Iterable[Obj]) -> list[Mechanism]:
    """All closed kinematics of a scene."""
    result = []
    for o in objects:
        made = machine(o.template.kind, o.template.params) if o.template else None
        if made is not None and made.solve is not None:
            result.append(Mechanism(o, made, o.template.ids))
    return result
