"""Runtime of the simulation: axes, closed kinematics, chain of attached objects, magazines, sensors.

The layout (model.Scene) is never changed here. In live mode the runtime starts
from the layout and follows the NC and the PLC; reset() goes back to the layout.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np

from . import frames, plcif
from .contact import ContactWorld, Shapes
from .mechanism import Mechanism, mechanisms
from .model import WORLD, Magazine, Obj, Pose, Scene, Sensor
from .templates import Unreachable

RELEASED = (False, WORLD)  # bAttach, AttachedTo
SHOWN = 0.1  # seconds that a short state lasts at least, so every task of the PLC sees it
BEYOND = 0.1  # mm or degrees that an axis may be out of its range, a real one is never quite still
SWITCH = 0.5  # mm or degrees before the end of an axis where its limit switch closes


@dataclass(slots=True)
class Command:
    """What the PLC wants from one object."""

    attach: bool = False
    attached_to: int = WORLD
    remove: bool = False
    refill: bool = False


@dataclass(slots=True)
class PlcData:
    """What the PLC wants in this cycle."""

    commands: dict[int, Command] = field(default_factory=dict)  # by object number
    reset: bool = False
    cycle: bool = False  # rising edge = start of a production cycle


@dataclass(slots=True)
class Event:
    t: float
    # attach, release, detect, clear, collision, unreachable, below, above, remove, refill, cycle, reset
    kind: str
    obj: int = 0
    other: int = 0


@dataclass(slots=True)
class State:
    """Runtime state of one object."""

    obj: Obj
    parent: int
    rel: frames.Mat  # relative to the parent, without the motion of the own axis
    world: frames.Mat = field(default_factory=lambda: np.eye(4))
    q: float = 0.0  # position of the axis
    in_pos: bool = True  # the axis has reached the value of the PLC
    exists: bool = True
    attached: bool = False  # hangs on its parent because the PLC wanted it
    seen: tuple[bool, int] = RELEASED  # last command of the PLC that was carried out
    error: int = plcif.ERR_NONE  # of the last command
    stuck: bool = False  # base and flange of a closed kinematic that cannot follow its axes
    beyond: bool = False  # the axis is out of its range
    detect: bool = False
    found: int = 0  # sensor: detected object; magazine: next part
    count: int = 0  # attached objects of the whole chain; magazine: parts left
    collision: bool = False
    mount_ok: bool = False
    mount_dev: float = 0.0
    dirty: bool = True  # own pose changed since the last update
    moved: bool = True  # world pose changed in this step
    changed: bool = True  # something the browser shows changed
    remove_seen: bool = False
    refill_seen: bool = False
    empty_since: float | None = None
    gone: float = -SHOWN  # time when it was taken out of the scene
    held_until: float = 0.0  # sink: its signal stays until then

    @property
    def code(self) -> int:
        """The error for the PLC and the browser."""
        rest = plcif.ERR_KIN if self.stuck else plcif.ERR_RANGE if self.beyond else plcif.ERR_NONE
        return self.error or rest

    def tells(self, what: str) -> bool:
        """State of one of its outputs, see Obj.outputs."""
        a = self.obj.axis
        if what == "min":
            return a.min is not None and self.q <= a.min + SWITCH
        if what == "max":
            return a.max is not None and self.q >= a.max - SWITCH
        return self.detect


NO_COMMAND = Command()


class Sim:
    def __init__(self, scene: Scene, shapes: Shapes | None = None):
        self.shapes = shapes or Shapes({})
        self.time = 0.0
        self.events: list[Event] = []
        self.live = False
        self.plc = PlcData()
        self._reset_seen = False
        self._cycle_seen = False
        self.load(scene)

    # ---------------------------------------------------------------- layout

    def load(self, scene: Scene) -> None:
        """Take over a changed layout. In edit mode only, the runtime starts again."""
        self.scene = scene
        axes = {o.id for o in scene.objects if o.axis}
        self.mechanisms = [m for m in mechanisms(scene.objects) if axes.issuperset(m.axes)]
        self._member: dict[int, Mechanism] = {i: m for m in self.mechanisms for i in m.ids}
        self.reset()

    def reset(self, keep_commands: bool = False) -> None:
        """Back to the layout.

        keep_commands: the present commands of the PLC count as done, nothing is
        attached until the PLC changes them (reset by the user in the browser).
        """
        old = self.states if keep_commands else {}
        self.states: dict[int, State] = {}
        for o in self.scene.objects:
            s = State(o, o.parent, o.pose.mat(), q=o.axis.value if o.axis else 0.0)
            if o.id in old:
                before = old[o.id]
                s.seen, s.remove_seen, s.refill_seen = before.seen, before.remove_seen, before.refill_seen
            self.states[o.id] = s
        self.stock: dict[int, list[State]] = {
            o.id: [s for s in self.states.values() if s.obj.stock_of == o.id]
            for o in self.scene.objects
            if o.magazine
        }
        self.slots: dict[int, list[State | None]] = {}
        for mid, parts in self.stock.items():
            places = self.states[mid].obj.magazine.places
            for p in parts:
                p.exists = False
            self.slots[mid] = [None] * places
            self._fill(self.states[mid], parts)
        self._outputs = [(s, what) for s in self.states.values() for what, *_ in s.obj.outputs]
        # contacts are only checked in live mode, the shapes of large files take a while
        self.contacts = ContactWorld(self.scene if self.live else Scene(), self.shapes)
        for i, s in self.states.items():
            self.contacts.enable(i, s.exists)
        self.collisions: set[tuple[int, int]] = set()
        self._driven: set[int] = set()  # parts of closed kinematics that follow the motors
        self._sunk: list[int] = []  # products in a sink, they go in the next cycle
        self._next_collision_check = 0.0
        self._sort()
        self._update_world()
        self._magazines({})
        self._chain_info()

    # ---------------------------------------------------------------- one cycle

    def step(
        self,
        dt: float,
        axes: Mapping[int, float],
        plc: PlcData | None = None,
    ) -> None:
        """One simulation cycle.

        axes: position of the axes by object number, axes without a new value stand
        still. plc: None = no new data, the last commands stay valid. So nothing is
        dropped when the connection is lost.
        """
        self.time += dt
        if self.live:
            self.plc = plc or self.plc
            if self.plc.reset and not self._reset_seen:
                self.reset()
                self._event("reset")
            if self.plc.cycle and not self._cycle_seen:
                self._event("cycle")
            self._reset_seen, self._cycle_seen = self.plc.reset, self.plc.cycle
        else:
            axes = {}

        for i, value in axes.items():
            s = self.states.get(i)
            if s is None or s.obj.axis is None:
                continue
            way = value - s.q
            limit = s.obj.axis.speed * dt
            in_pos = not s.obj.axis.speed or abs(way) <= limit
            self._set(s, in_pos=in_pos)
            if way:
                s.q = value if in_pos else s.q + (limit if way > 0 else -limit)
                s.dirty = s.changed = True
            self._check_range(s)
        # first the motion, then the commands: a part is attached where it is in this cycle
        self._update_world()
        if self.live:
            commands = {} if self.plc.reset else self.plc.commands
            self._attach(commands)
            self._remove(commands)
            self._magazines(commands)
            self._update_world()
            self._sensors()
            self._check_collisions()
        self._chain_info()

    def set_live(self, live: bool) -> None:
        if live != self.live:
            self.live = live
            self.plc = PlcData()
            self.reset()

    def set_rules(self, scene: Scene) -> None:
        """Other settings of the collision check, the runtime goes on."""
        self.scene = scene
        self.contacts.ignore = {frozenset(pair) for pair in scene.collision_ignore}
        self.contacts.recheck()

    def set_manual(self, i: int, q: float) -> None:
        """Move an axis by hand."""
        s = self.states[i]
        s.q = q
        s.dirty = s.changed = True
        self._check_range(s)

    def signals(self) -> dict[tuple[int, str], bool]:
        """State of all outputs, by object and what they tell."""
        return {(s.obj.id, what): s.tells(what) for s, what in self._outputs}

    def drain_events(self) -> list[Event]:
        events, self.events = self.events, []
        return events

    def _check_range(self, s: State) -> None:
        """Report an axis that moves to where the real one cannot go."""
        if not self.live:
            return
        a, slack = s.obj.axis, BEYOND / 2 if s.beyond else BEYOND
        below = a.min is not None and s.q < a.min - slack
        above = a.max is not None and s.q > a.max + slack
        if (below or above) and not s.beyond:
            self._event("below" if below else "above", s.obj.id)
        self._set(s, beyond=below or above)

    # ---------------------------------------------------------------- poses

    def _sort(self) -> None:
        """Order the objects so that parents come first."""
        order: list[State] = []
        done: set[int] = {WORLD}

        def visit(s: State) -> None:
            if s.obj.id in done:
                return
            done.add(s.obj.id)
            if s.parent != WORLD:
                visit(self.states[s.parent])
            order.append(s)

        for s in self.states.values():
            visit(s)
        self.order = order

    def _drive(self) -> None:
        """Let the parts of closed kinematics follow their motors."""
        for m in self.mechanisms:
            motors = [self.states[i] for i in m.axes]
            if not any(s.dirty for s in motors):
                continue
            try:
                poses = m.poses([s.q for s in motors])
            except Unreachable:
                if not self.states[m.top].stuck:
                    self._event("unreachable", m.top)
                self._stuck(m, True)  # the parts stay where they are
                continue
            self._stuck(m, False)
            self._driven |= poses.keys()
            for i, rel in poses.items():
                s = self.states.get(i)
                # a part that the PLC has attached to something else follows that
                if s is not None and s.parent == s.obj.parent and not s.attached:
                    s.rel, s.dirty = rel, True

    def _stuck(self, m: Mechanism, stuck: bool) -> None:
        for i in (m.top, m.flange):
            if i in self.states:
                self._set(self.states[i], stuck=stuck)

    def driven_poses(self, values: Mapping[int, float]) -> dict[int, Pose]:
        """Where the parts of closed kinematics are for other positions of their motors."""
        result = {}
        for m in self.mechanisms:
            if not values.keys().isdisjoint(m.axes):
                q = [values.get(i, self.states[i].q) for i in m.axes]
                result |= {i: Pose.of(rel) for i, rel in m.poses(q).items()}
        return result

    def _update_world(self) -> None:
        self._drive()
        for s in self.order:
            p = self.states[s.parent] if s.parent != WORLD else None
            s.moved = s.dirty or (p is not None and p.moved)
            s.dirty = False
            if not s.moved:
                continue
            w = s.rel if p is None else p.world @ s.rel
            if s.obj.axis is not None:
                w = w @ s.obj.axis.mat(s.q)
            s.world = w
            s.changed = True
            self.contacts.move(s.obj.id, w)

    def _place(self, s: State, parent: int, world: frames.Mat) -> None:
        """New parent, the object stays where it is."""
        if s.obj.axis is not None:
            world = world @ frames.inv(s.obj.axis.mat(s.q))
        s.parent = parent
        s.rel = world if parent == WORLD else frames.inv(self.states[parent].world) @ world
        s.changed = True

    def _above(self, i: int) -> list[int]:
        """The object and everything it is attached to, up to the world."""
        chain = []
        while i != WORLD:
            chain.append(i)
            i = self.states[i].parent
        return chain

    def _below(self, i: int) -> list[State]:
        """The object and everything that hangs on it."""
        return [s for s in self.states.values() if i in self._above(s.obj.id)]

    # ---------------------------------------------------------------- AttachedTo

    def _attach(self, commands: Mapping[int, Command]) -> None:
        """Follow bAttach and AttachedTo. The result does not depend on the order of
        the objects: first all changed ones are released, then they are attached."""
        todo: list[tuple[State, tuple[bool, int]]] = []
        refused: list[tuple[State, tuple[bool, int]]] = []
        for i, s in self.states.items():
            c = commands.get(i, NO_COMMAND)
            want = (c.attach, c.attached_to) if c.attach else RELEASED
            if not s.exists:
                s.seen = want  # a part that appears again does not follow an old command
            elif want == s.seen or (want == RELEASED and not s.attached):
                s.seen = want  # parts in a magazine or tray are not released by this
                self._set(s, error=plcif.ERR_NONE)
            elif want[1] != WORLD and not self._exists(want[1]):
                # stays where it is, tried again in every cycle
                self._set(s, error=plcif.ERR_TARGET)
            elif s.error == plcif.ERR_LOOP and i in self._above(want[1]):
                refused.append((s, want))
            else:
                todo.append((s, want))
        if not todo:
            return  # a loop stays one until another part of the chain changes
        todo += refused
        held_by = {s.obj.id: s.parent for s, _ in todo if s.attached}
        for s, _ in todo:
            self._place(s, WORLD, s.world)
            s.attached, s.seen, s.error = False, RELEASED, plcif.ERR_NONE
        for s, want in todo:
            i, target = s.obj.id, want[1]
            if target != WORLD and i in self._above(target):
                s.error = plcif.ERR_LOOP  # stays released
                continue
            s.seen = want
            if target != WORLD:
                self._place(s, target, s.world)
                s.attached = True
                self._event("attach", i, target)
            elif i in held_by:
                self._event("release", i, held_by[i])
        self._sort()
        self.contacts.recheck()

    def _exists(self, i: int) -> bool:
        return i in self.states and self.states[i].exists

    def _remove(self, commands: Mapping[int, Command]) -> None:
        sunk, self._sunk = self._sunk, []
        for i in sunk:
            if self.states[i].exists:
                self._take_out(i)
        for i, s in self.states.items():
            remove = commands.get(i, NO_COMMAND).remove
            if remove and not s.remove_seen and s.exists:
                self._take_out(i)
            s.remove_seen = remove

    def _take_out(self, i: int) -> None:
        """Remove an object with everything attached to it."""
        for s in self._below(i):
            s.exists = s.attached = s.detect = False
            s.found, s.error, s.gone = 0, plcif.ERR_NONE, self.time
            s.changed = True
            self.contacts.enable(s.obj.id, False)
        self._event("remove", i)

    # ---------------------------------------------------------------- magazines

    def _in_place(self, mag: State, part: State | None) -> bool:
        return part is not None and part.exists and not part.attached and part.parent == mag.obj.id

    def _can_return(self, part: State) -> bool:
        """The PLC must have noticed that a part was gone, and its old commands must be cleared."""
        cleared = part.seen == RELEASED and not part.remove_seen
        return not part.exists and cleared and self.time - part.gone >= SHOWN

    def _fill(self, mag: State, free: list[State]) -> bool:
        """Put these parts on the free places."""
        m: Magazine = mag.obj.magazine
        slots = self.slots[mag.obj.id]
        places = [k for k, part in enumerate(slots) if part is None]
        for k, new in zip(places, free, strict=False):
            slots[k] = new
            new.parent, new.rel = mag.obj.id, m.place(k)
            new.exists = new.dirty = new.changed = True
            new.attached, new.error = False, plcif.ERR_NONE
        return bool(places and free)

    def _magazines(self, commands: Mapping[int, Command]) -> None:
        for mid, slots in self.slots.items():
            mag = self.states[mid]
            if not mag.exists:  # it was taken out itself, so there is no place for parts
                self._set(mag, found=0, count=0)
                continue
            m: Magazine = mag.obj.magazine
            slots[:] = [p if self._in_place(mag, p) else None for p in slots]
            refill = commands.get(mid, NO_COMMAND).refill
            due = refill and not mag.refill_seen
            mag.refill_seen = refill
            if any(slots):
                mag.empty_since = None
            elif mag.empty_since is None:
                mag.empty_since = self.time
            if m.auto and mag.empty_since is not None and self.time - mag.empty_since >= m.delay:
                due = True
            if due and self._fill(mag, [p for p in self.stock[mid] if self._can_return(p)]):
                for p in filter(None, slots):
                    self.contacts.enable(p.obj.id, True)
                self._sort()
                self._event("refill", mid)
            # the next part is on the highest layer
            layer = m.nx * m.ny
            left = [k for k, p in enumerate(slots) if p]
            nxt = slots[min(left, key=lambda k: (-(k // layer), k))].obj.id if left else 0
            self._set(mag, found=nxt, count=len(left))

    # ---------------------------------------------------------------- results

    def _sensors(self) -> None:
        for s in self.states.values():
            sensor = s.obj.sensor
            if sensor is None or not s.exists:
                continue
            hits = [
                i
                for i in self.contacts.touched_by_sensor(s.obj.id, set(self._above(s.obj.id)))
                if self.states[i].exists and self._reacts(sensor, self.states[i].obj)
            ]
            found = hits[0] if hits else 0
            if sensor.removes and found:
                self._sunk += [self._product(i, sensor) for i in hits]
                s.held_until = self.time + SHOWN
            elif s.detect and self.time < s.held_until:
                continue  # the product has just gone
            if bool(found) != s.detect:
                self._event("detect" if found else "clear", s.obj.id, found or s.found)
            self._set(s, detect=bool(found), found=found)

    @staticmethod
    def _reacts(sensor: Sensor, o: Obj) -> bool:
        """A sink without a choice of types takes only parts from magazines, for nothing else comes back."""
        if sensor.types:
            return o.part_type in sensor.types
        return not sensor.removes or o.stock_of is not None

    def _product(self, i: int, sink: Sensor) -> int:
        """The lowest part of the product. A carrier stays in the scene, also when it is attached itself."""
        lowest = i
        while self.states[i].attached:
            i = self.states[i].parent
            o = self.states[i].obj
            if self.states[i].attached and (o.stock_of is not None or o.part_type in sink.types):
                lowest = i
        return lowest

    def _check_collisions(self) -> None:
        if not self.scene.collision:
            if self.collisions:
                self._set_collisions(set())
            return
        if self.time < self._next_collision_check:
            return
        self._next_collision_check = self.time + 0.05
        self._set_collisions(self.contacts.collisions(self._together))

    def _set_collisions(self, pairs: set[tuple[int, int]]) -> None:
        for a, b in pairs - self.collisions:
            self._event("collision", a, b)
        self.collisions = pairs
        touched = {i for pair in pairs for i in pair}
        for i, s in self.states.items():
            self._set(s, collision=i in touched)

    def _together(self, i: int, j: int) -> bool:
        """Objects whose contact is no collision."""
        if self.states[i].parent == j or self.states[j].parent == i:
            return True
        if i in self._member and self._member[i] is self._member.get(j):
            return True  # rods and joints of one kinematic
        return self._cluster(i) == self._cluster(j)

    def _cluster(self, i: int) -> int:
        """Objects with the same cluster never move relative to each other."""
        while i != WORLD and self.states[i].obj.axis is None and i not in self._driven:
            i = self.states[i].parent
        return i

    def _chain_info(self) -> None:
        """Number of attached parts and check of the nominal place."""
        count = dict.fromkeys(self.states, 0)
        for s in self.states.values():
            if s.exists and s.attached:
                for k in self._above(s.parent):
                    count[k] += 1
        for i, s in self.states.items():
            if s.obj.magazine is None:
                self._set(s, count=count[i])
            m = s.obj.mount
            if m is None:
                continue
            ok, dev = False, 0.0
            if s.exists and s.attached:
                for k in self._above(s.parent):
                    if self.states[k].obj.part_type == m.to:
                        d = frames.inv(m.pose.mat()) @ frames.inv(self.states[k].world) @ s.world
                        dev = float(np.linalg.norm(d[:3, 3]))
                        ok = dev <= m.tol_mm and frames.rotation_angle(d) <= m.tol_deg
                        break
            self._set(s, mount_ok=ok, mount_dev=round(dev, 4))

    def _set(self, s: State, **values: object) -> None:
        for k, v in values.items():
            if getattr(s, k) != v:
                setattr(s, k, v)
                s.changed = True

    def _event(self, kind: str, obj: int = 0, other: int = 0) -> None:
        self.events.append(Event(self.time, kind, obj, other))

    def pose_for_plc(self, s: State) -> tuple[float, ...]:
        """Pose relative to the reference object chosen in the layout."""
        ref = self.states.get(s.obj.ref)
        return frames.mat_to_pose(s.world if ref is None else frames.inv(ref.world) @ s.world)

    def relative_pose(self, i: int, to: int) -> Pose:
        w = self.states[i].world
        return Pose.of(w if to == WORLD else frames.inv(self.states[to].world) @ w)
