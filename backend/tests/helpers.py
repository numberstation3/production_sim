"""Small builders for scenes in the tests."""

from prodsim import plcif
from prodsim.contact import Shapes
from prodsim.engine import state_for_plc
from prodsim.model import Axis, Geometry, Obj, Pose, Scene
from prodsim.sim import Command, PlcData, Sim


def box(x=10.0, y=10.0, z=10.0, **offset):
    return Geometry(type="box", size=(x, y, z), offset=Pose(**offset))


def obj(i, name=None, parent=0, at=(0, 0, 0), turn=(0, 0, 0), **kw):
    x, y, z = at
    u, v, w = turn
    return Obj(id=i, name=name or f"O{i}", parent=parent, pose=Pose(x=x, y=y, z=z, u=u, v=v, w=w), **kw)


def lin(direction=(1, 0, 0), **kw):
    return Axis(type="lin", dir=direction, **kw)


def rot(direction=(0, 0, 1), **kw):
    return Axis(type="rot", dir=direction, **kw)


PROBLEMS = ("collision", "unreachable", "below", "above")  # events that no example may have


class Runner:
    """Simulation in live mode with a clock, a PLC and axes to play with."""

    def __init__(self, *objects, shapes=None, **scene):
        self.sim = Sim(Scene(objects=list(objects), **scene), shapes)
        self.sim.set_live(True)
        self.axes: dict[int, float] = {}
        self.commands: dict[int, Command] = {}

    def attach(self, i, to):
        self.commands[i] = Command(attach=True, attached_to=to)

    def release(self, i):
        self.commands[i] = Command()

    def step(self, dt=0.01, reset=False, cycle=False):
        self.sim.step(dt, self.axes, PlcData(self.commands, reset, cycle))
        return self

    def __getitem__(self, i):
        return self.sim.states[i]

    def pos(self, i):
        return self[i].world[:3, 3].round(6).tolist()

    def events(self, *kinds):
        return [(e.kind, e.obj, e.other) for e in self.sim.drain_events() if not kinds or e.kind in kinds]


class Cell:
    """Demo cell in lockstep with a program, without ADS and faster than real time.

    program: has the memory of the PLC (plc), the NC (nc) and one cycle. Its task may
    be slower than the simulator, then it only runs in every n-th cycle (every).
    """

    CYCLE = 0.01

    def __init__(self, project, scene, program):
        self.scene, self.program, self.events = scene, program, []
        self.names = {o.id: o.name for o in scene.objects}
        self.sim = Sim(scene, Shapes(project.assets))
        self.sim.set_live(True)
        self.links = {o.id: o.axis for o in scene.objects if o.axis and o.axis.link}
        self.sensors = {o.id: o.sensor.symbol for o in scene.objects if o.sensor and o.sensor.symbol}
        self.live = True
        self.cycles = 0
        self.program.plc.ctrl.nVersion = plcif.VERSION

    def cycle(self):
        plc, sim = self.program.plc, self.sim
        plc.ctrl.bLive = self.live
        plc.ctrl.nLifeCount += 1
        for i, s in sim.states.items():
            plc.obj[i - 1 : i][list(plcif.OBJ_STATE.names)] = state_for_plc(sim, s)
        for i, symbol in self.sensors.items():
            plc[symbol] = sim.states[i].detect
        self.cycles += 1
        if self.cycles % getattr(self.program, "every", 1) == 0:
            self.program.cycle()
        nc = {a.name: a.actual for a in self.program.nc.axes}
        values = {
            i: a.scale * (nc[a.link.name] if a.link.source == "nc" else plc[a.link.name]) + a.offset
            for i, a in self.links.items()
        }
        fields = ("bAttach", "AttachedTo", "bRemove", "bRefill")
        commands = {i: Command(*(plc.obj[f][i - 1].item() for f in fields)) for i in sim.states}
        sim.step(self.CYCLE, values, PlcData(commands, bool(plc.ctrl.bReset[0]), bool(plc.ctrl.bCycle[0])))
        names = self.names
        self.events += [(e.kind, names.get(e.obj, ""), names.get(e.other, "")) for e in sim.drain_events()]

    def run(self, seconds, until=None):
        """Stops as soon as the condition is fulfilled, and it has to be in this time."""
        for _ in range(round(seconds / self.CYCLE)):
            self.cycle()
            if until and until(self):
                return
        assert until is None, (self.program.note, self.events)
