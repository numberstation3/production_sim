"""The files in plc/ fit to the simulator: layout, pose functions and the programs of the examples."""

import math
import re
from pathlib import Path

import numpy as np
import pytest
from helpers import PROBLEMS, Cell
from st import Plc, Record, Routine, StError, layout

from prodsim import fakeplc, frames, plcif
from prodsim.demo import cell, transfer
from prodsim.demo.stand_in import DEMOS
from prodsim.editor import Editor
from prodsim.project import Workspace
from prodsim.server import object_enum

PLC = Path(__file__).parents[2] / "plc"
FILES = sorted(PLC.glob("*/*.Tc*"))
FOLDERS = {"montage": "Demo", "umsetzen": "LinksRechts"}  # with the programs of the examples

# ---------------------------------------------------------------------- Tc2_MC2, as far as the demo uses it


def _reset(plc, v):
    """The NC needs more time for it than the simulator for a restart."""
    state, start = v["Axis"]["NcToPlc"], v["Execute"] and not v["Old"]
    v["Old"] = v["Execute"]
    if start:
        assert state["ErrorCode"]  # a sound axis is left alone
        v["Busy"], v["Since"] = True, plc.time
    if v["Busy"] and plc.time - v["Since"] > 0.3:
        v["Busy"], state["ErrorCode"] = False, 0
    v["Done"] = v["Execute"] and not v["Busy"]


def _power(plc, v):
    axis = v["Axis"]
    v["Error"] = axis["NcToPlc"]["ErrorCode"] != 0
    enable = v["Enable"] and v["Enable_Positive"] and v["Enable_Negative"] and not v["Error"]
    v["Count"] = v["Count"] + 1 if enable else 0
    v["Status"] = axis["Enabled"] = v["Count"] > 5
    assert 0 <= v["Override"] <= 100
    axis["Clock"] += (plc.time - axis["Time"]) * v["Override"] / 100  # time of its motions
    axis["Time"] = plc.time


def _way(t, way, speed, ramp):
    """Position after t seconds with constant acceleration and deceleration."""
    speed = min(speed, math.sqrt(way * ramp))
    rise = speed / ramp
    end = way / speed + rise
    if t < rise:
        return ramp * t * t / 2
    return speed * (t - rise / 2) if t < end - rise else way - ramp * max(end - t, 0) ** 2 / 2


def _move(plc, v):
    axis, start = v["Axis"], v["Execute"] and not v["Old"]
    state = axis["NcToPlc"]
    v["Old"] = v["Execute"]
    if start:
        assert axis["Enabled"]
        assert min(v["Velocity"], v["Acceleration"], v["Deceleration"], v["Jerk"]) > 0
        v["From"], v["To"], v["Since"] = state["SetPos"], v["Position"], axis["Clock"]
        v["Speed"], v["Ramp"], v["Busy"] = v["Velocity"], v["Acceleration"], v["From"] != v["To"]
    if v["Busy"] and state["ErrorCode"]:
        v["Busy"], v["Error"] = False, True
    if v["Busy"]:
        way = v["To"] - v["From"]
        done = _way(axis["Clock"] - v["Since"], abs(way), v["Speed"], v["Ramp"])
        state["SetPos"] = state["ActPos"] = v["From"] + math.copysign(done, way)
        v["Busy"] = done < abs(way)
    v["Error"] = v["Error"] and v["Execute"]
    v["Done"] = v["Execute"] and not v["Busy"] and not v["Error"]


def program(example="montage", *folders):
    """folders: with files that replace the ones of the example."""
    plc = Plc(PLC / "Sim", PLC / "Robot", PLC / FOLDERS[example], *folders)
    plc.native("NCTOPLC_AXIS_REF", "VAR SetPos : LREAL; ActPos : LREAL; ErrorCode : UDINT; END_VAR")
    plc.native(
        "AXIS_REF",
        "VAR NcToPlc : NCTOPLC_AXIS_REF; Enabled : BOOL; Clock : LREAL; Time : LREAL; END_VAR",
    )
    plc.native(
        "MC_Reset",
        """VAR_IN_OUT Axis : AXIS_REF; END_VAR
        VAR_INPUT Execute : BOOL; END_VAR
        VAR_OUTPUT Done : BOOL; Busy : BOOL; Error : BOOL; END_VAR
        VAR Old : BOOL; Since : LREAL; END_VAR""",
        _reset,
    )
    plc.native(
        "MC_Power",
        """VAR_IN_OUT Axis : AXIS_REF; END_VAR
        VAR_INPUT Enable : BOOL; Enable_Positive : BOOL; Enable_Negative : BOOL; Override : LREAL; END_VAR
        VAR_OUTPUT Status : BOOL; Error : BOOL; END_VAR
        VAR Count : DINT; END_VAR""",
        _power,
    )
    plc.native(
        "MC_MoveAbsolute",
        """VAR_IN_OUT Axis : AXIS_REF; END_VAR
        VAR_INPUT Execute : BOOL; Position : LREAL; Velocity : LREAL;
        Acceleration : LREAL; Deceleration : LREAL; Jerk : LREAL; END_VAR
        VAR_OUTPUT Done : BOOL; Busy : BOOL; Error : BOOL; END_VAR
        VAR Old : BOOL; From : LREAL; To : LREAL; Since : LREAL; Speed : LREAL; Ramp : LREAL; END_VAR""",
        _move,
    )
    return plc


class PlcProgram:
    """The files of plc/ with the memory that the simulator sees."""

    def __init__(self, scene, *folders, every=1):
        self.every = every
        self.st = program(scene.demo, *folders)
        self.main, self.sim = self.st.variables("MAIN"), self.st.variables("GVL_Sim")
        self.plc = fakeplc.Plc(500, DEMOS[scene.demo].program.SYMBOLS)
        self.inputs = [o.sensor.symbol for o in scene.objects if o.sensor and o.sensor.symbol]
        links = [o.axis.link for o in scene.objects if o.axis and o.axis.link]
        self.outputs = {link.name for link in links if link.source == "plc"}
        names = [link.name for link in links if link.source == "nc"]
        self.nc = fakeplc.Nc([fakeplc.NcAxis(k, name) for k, name in enumerate(names, 1)])
        self.numbers = [o.id for o in scene.objects]

    @property
    def note(self):
        return self.main.get("sInfo", "")

    def cycle(self):
        self.st.time += self.every * Cell.CYCLE
        ctrl, pairs = self.plc.ctrl[0], [(self.plc.obj[i - 1], self.sim["aObj"][i - 1]) for i in self.numbers]
        for name in plcif.CTRL_STATE.names:
            self.sim["stCtrl"][name] = ctrl[name].item()
        for memory, record in pairs:
            for name in plcif.OBJ_STATE.names:
                if name == "stPose":
                    record[name].update(zip(record[name], memory[name].tolist(), strict=True))
                elif name == "sName":
                    record[name] = memory[name].item().decode("cp1252")
                else:
                    record[name] = memory[name].item()
        for name in self.inputs:
            self.main[name.removeprefix("MAIN.")] = self.plc[name]
        self.st.run("MAIN")
        for name in self.outputs:
            self.plc[name] = self.main.get(name.removeprefix("MAIN."), 0)
        for name in plcif.CTRL_CMD.names:
            self.plc.ctrl[name] = self.sim["stCtrl"][name]
        for memory, record in pairs:
            for name in plcif.OBJ_CMD.names:
                memory[name] = record[name]
        if "aRobot" in self.main:
            axes = [*self.main["aRobot"], *(self.main[n] for n in ["stShuttle"] if n in self.main)]
            for axis, value in zip(self.nc.axes, axes, strict=True):
                axis.actual = value["NcToPlc"]["ActPos"]


def main_program(folder, code):
    """Folder with a MAIN that replaces the one of the demo."""
    head, end, body = code.partition("END_VAR\n")
    (folder / "MAIN.TcPOU").write_text(
        f"""<TcPlcObject><POU Name="MAIN"><Declaration><![CDATA[{head}{end}]]></Declaration>
        <Implementation><ST><![CDATA[{body}]]></ST></Implementation></POU></TcPlcObject>""",
        "utf-8",
    )
    return folder


# ---------------------------------------------------------------------- files


def test_files_have_the_format_of_twincat():
    assert len(FILES) > 15
    ids = []
    for path in FILES:
        data = path.read_bytes()
        assert data.startswith(b'<?xml version="1.0" encoding="utf-8"?>\r\n<TcPlcObject '), path.name
        assert data.count(b"\n") == data.count(b"\r\n"), path.name
        ids += re.findall(r'Id="\{([-0-9a-f]{36})\}"', data.decode("utf-8"))
    assert len(set(ids)) == len(ids) > len(FILES)


@pytest.mark.parametrize("example", DEMOS)
def test_everything_can_be_translated(example):
    assert program(example).compile() == []


@pytest.mark.parametrize(
    "code",
    [
        "nX := 1.5;",
        "nX := bX;",
        "nX := 40000;",
        "nY := 1;",
        "nX = 1;",
        "nX := 1",
        "IF nX THEN bX := TRUE; END_IF",
        "IF bX THEN nX := 1;",
        "aX[5] := 1.0;",
        "tonX(IM := TRUE);",
        "stX.fR := 1.0;",
        "stX := F_SimPoseInv();",
        "stX := F_SimPoseInv(stX, stX);",
        "nX := E_SimObj.Fehlt;",
    ],
)
def test_interpreter_finds_mistakes(code):
    """What this test tool does not notice, nobody would notice before TwinCAT."""
    plc = program()
    variables = "VAR nX : INT; bX : BOOL; aX : ARRAY[1..4] OF LREAL; tonX : TON; stX : ST_SimPose; END_VAR"
    plc.native("FB_Test", variables, lambda plc, v: None)
    block = plc.types["FB_Test"]
    with pytest.raises(StError):
        plc.call(Routine("Test", code), block, block.new(), Record())


@pytest.mark.parametrize(
    ("name", "state", "commands"),
    [
        ("ST_SimCtrl", plcif.CTRL_STATE, plcif.CTRL_CMD),
        ("ST_SimObject", plcif.OBJ_STATE, plcif.OBJ_CMD),
    ],
)
def test_layout(name, state, commands):
    """The structures in the PLC and the ones in Python have the same members in the same places."""
    plc = program()
    plc.find(name)
    expected = [
        (n, start + part.fields[n][1], part.fields[n][0].itemsize)
        for part, start in ((state, 0), (commands, state.itemsize))
        for n in part.names
    ]
    assert list(layout(plc.types[name])) == expected


@pytest.mark.parametrize("example", DEMOS)
def test_version_and_object_numbers(tmp_path, example):
    assert program(example).variables("GVL_SimConst")["VERSION"] == plcif.VERSION
    text = object_enum(Editor(DEMOS[example].create(Workspace(tmp_path))))
    assert (PLC / FOLDERS[example] / "E_SimObj.TcDUT").read_bytes().decode("utf-8") == text


# ---------------------------------------------------------------------- blocks


def test_pose_functions():
    plc, rng = program(), np.random.default_rng(3)
    plc.find("ST_SimPose")

    def pose(values):
        record = plc.types["ST_SimPose"].new()
        record.update(zip(record, map(float, values), strict=True))
        return record

    def mat(record):
        return frames.pose_to_mat(*record.values())

    for turn in [*rng.uniform(-180, 180, (50, 3)), (30, 90, 0), (0, -90, 45), (180, 0, 0), (0, 0, -180)]:
        a, b = pose([*rng.uniform(-500, 500, 3), *turn]), pose(rng.uniform(-90, 90, 6))
        product = plc.function("F_SimPoseMul", a, b)
        assert np.allclose(list(product.values()), frames.mat_to_pose(mat(a) @ mat(b)))
        assert np.allclose(mat(plc.function("F_SimPoseInv", a)), frames.inv(mat(a)))


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    return cell.create(Workspace(tmp_path_factory.mktemp("demo")))


def one_part_each(project):
    """The demo cell with only one part in each tray, so the same numbers come back again and again."""
    editor = Editor(project)
    for i in [o.id for o in editor.scene.objects if o.magazine]:
        editor.patch(i, {"magazine": {"nx": 1, "ny": 1, "pool": 1}})
    return editor.scene


@pytest.mark.parametrize("every", [1, 3])
def test_commands_end_with_the_part(tmp_path_factory, tmp_path, every):
    """Without a release in the program, although the next command for the part is the same as the last."""
    code = """PROGRAM MAIN
VAR
    fbLink : FB_SimLink;
    nStep  : INT;
    nPart  : UINT;
    nDone  : UINT;
END_VAR
fbLink();
CASE nStep OF
0:  nPart := GVL_Sim.aObj[E_SimObj.Tray_Gehaeuse].nObject;
    IF fbLink.bOk AND nPart > 0 THEN
        nStep := 1;
    END_IF
1:  IF F_SimAttach(nPart, E_SimObj.Greifer) THEN
        GVL_Sim.aObj[nPart].bRemove := TRUE;
        nStep := 2;
    END_IF
2:  IF NOT GVL_Sim.aObj[nPart].bExists THEN
        nDone := nDone + 1;
        nStep := 0;
    END_IF
END_CASE
"""
    project = cell.create(Workspace(tmp_path_factory.mktemp("own")))
    scene = one_part_each(project)
    run = Cell(project, scene, PlcProgram(scene, main_program(tmp_path, code), every=every))
    run.run(4, lambda c: c.program.main["nDone"] == 3)
    assert {e[1] for e in run.events if e[0] == "attach"} == {"Gehäuse 1"}


def test_attach_to_the_world_is_a_release(project, tmp_path):
    code = """PROGRAM MAIN
VAR
    fbLink : FB_SimLink;
    nStep  : INT;
END_VAR
fbLink();
CASE nStep OF
0:  IF fbLink.bOk AND F_SimAttach(E_SimObj.Werkstuecktraeger, E_SimObj.Greifer) THEN
        nStep := 1;
    END_IF
1:  IF F_SimAttach(E_SimObj.Werkstuecktraeger, E_SimObj.World) THEN
        nStep := 2;
    END_IF
END_CASE
"""
    scene = project.load()
    run = Cell(project, scene, PlcProgram(scene, main_program(tmp_path, code)))
    run.run(1, lambda c: c.program.main["nStep"] == 2)
    assert [e for e in run.events if e[0] != "reset"] == [
        ("attach", "Werkstückträger", "Greifer"),
        ("release", "Werkstückträger", "Greifer"),
    ]


# ---------------------------------------------------------------------- demo program


def test_demo_program(project):
    scene = project.load()
    run = Cell(project, scene, PlcProgram(scene))
    main = run.program.main
    run.run(30, lambda c: main["nPassed"] == 2)
    assert [e for e in run.events if e[0] in PROBLEMS] == []
    assert main["nDevices"] == 2
    attached = [e[1:] for e in run.events if e[0] == "attach" and e[2] != "Greifer"]
    assert attached[4:8] == [
        ("Gehäuse 2", "Werkstückträger"),
        ("Platinenhalter 2", "Gehäuse 2"),
        ("Platine 2", "Platinenhalter 2"),
        ("Deckel 2", "Gehäuse 2"),
    ]


def test_demo_program_with_one_part_each(tmp_path):
    """The parts of the first device come back for the second one, and the PLC task is slower."""
    project = cell.create(Workspace(tmp_path))
    scene = one_part_each(project)
    run = Cell(project, scene, PlcProgram(scene, every=3))
    run.run(35, lambda c: c.program.main["nPassed"] == 2)
    assert [e for e in run.events if e[0] in PROBLEMS] == []


def test_demo_program_starts_again(project):
    """After a reset in the browser and after the connection was lost, here with a moved tray."""
    scene = project.load()
    tray = next(o for o in scene.objects if o.name == "Tray Gehäuse")
    tray.pose.x, tray.pose.u = tray.pose.x + 35, 12
    run = Cell(project, scene, PlcProgram(scene))
    main, ctrl = run.program.main, run.program.plc.ctrl

    def on_carrier(c):
        return ("attach", "Platinenhalter 1", "Gehäuse 1") in c.events

    run.run(15, on_carrier)
    main["stShuttle"]["NcToPlc"]["ErrorCode"] = 0x4550  # the reset in the browser clears this, too
    run.run(5, lambda c: main["sInfo"] == "The linear axis reports an error")
    run.live = False
    run.run(0.3)
    assert not run.program.plc.obj["bAttach"].any()
    run.live, run.events = True, []
    run.run(15, on_carrier)
    assert run.events[0][0] == "reset"
    assert (main["sInfo"], main["nShuttle"]) == ("Running", 10)

    count = int(ctrl.nLifeCount[0])
    for _ in range(60):  # nobody writes the life count
        run.program.cycle()
    assert main["sInfo"] == "No connection to the simulator"
    assert not run.program.plc.obj["bAttach"].any()
    assert int(ctrl.nLifeCount[0]) == count
    run.events = []
    run.run(15, on_carrier)
    housing = next(s for s in run.sim.states.values() if s.obj.name == "Gehäuse 1")
    assert np.allclose(frames.inv(run.sim.states[housing.parent].world) @ housing.world, np.eye(4), atol=1e-3)


def test_example_in_the_documentation(project, tmp_path):
    text = (PLC.parent / "docs" / "04_sps.md").read_text("utf-8")
    example = next(b for b in re.findall(r"```iecst\n(.*?)```", text, re.S) if b.startswith("PROGRAM MAIN"))
    scene = project.load()
    run = Cell(project, scene, PlcProgram(scene, main_program(tmp_path, example)))
    run.run(1, lambda c: c.program.main["nStep"] == 60)
    assert run.program.st.compile() == []
    assert [e for e in run.events if e[0] == "attach"] == [
        ("attach", "Gehäuse 1", "Greifer"),
        ("attach", "Gehäuse 1", "Werkstückträger"),
    ]


# ---------------------------------------------------------------------- example "Links nach rechts"


@pytest.mark.parametrize("every", [1, 3])
def test_transfer_program(tmp_path, every):
    """At the end the program itself puts all parts back to the left and begins again."""
    project = transfer.create(Workspace(tmp_path))
    scene = project.load()
    run = Cell(project, scene, PlcProgram(scene, every=every))
    main = run.program.main

    def parts():
        return {s.obj.name: s for s in run.sim.states.values() if s.obj.mount}

    before = {name: s.world for name, s in parts().items()}
    run.run(35, lambda c: main["nStep"] == 40)
    assert [e[1] for e in run.events if e[0] == "attach" and e[2] == transfer.RIGHT] == list(transfer.PARTS)
    assert all(s.mount_ok for s in parts().values())
    run.run(5, lambda c: main["nStep"] == 10)
    assert all(np.allclose(s.world, before[name]) for name, s in parts().items())
    run.events = []
    run.run(5, lambda c: ("attach", "Netzteil 1", transfer.RIGHT) in c.events)
    assert [e for e in run.events if e[0] in PROBLEMS] == []


@pytest.fixture
def transferring(tmp_path):
    """The program at work, the second part has just been set down."""
    project = transfer.create(Workspace(tmp_path))
    scene = project.load()
    run = Cell(project, scene, PlcProgram(scene))
    run.run(12, lambda c: ("attach", "Netzteil 2", transfer.RIGHT) in c.events)
    run.run(0.05)
    return run, run.program.main["stHmi"]


def test_state_for_the_hmi(transferring):
    run, hmi = transferring
    assert (hmi["bOk"], hmi["bError"], hmi["sInfo"]) == (True, False, "Running")
    assert (hmi["nStep"], hmi["nIndex"], hmi["bGripper"]) == (24, 2, False)
    assert hmi["aName"][1:] == list(transfer.PARTS)
    assert hmi["aPlaced"][1:] == [True, True, False, False, False, False]
    assert hmi["aAxes"][1:] == [a.actual for a in run.program.nc.axes]
    assert any(hmi["aAxes"])


def test_speed_from_the_hmi(transferring):
    run, hmi = transferring

    def time_for(part):
        start = run.cycles
        run.run(20, lambda c: ("attach", part, transfer.RIGHT) in c.events)
        return run.cycles - start

    full = time_for("Relais 1")
    hmi["fSpeed"] = 0.0
    run.run(0.05)
    still = list(hmi["aAxes"])
    run.run(2)
    assert hmi["aAxes"] == still
    hmi["fSpeed"] = 50.0
    assert 1.5 * full < time_for("Relais 2") < 2 * full
    assert [e for e in run.events if e[0] in PROBLEMS] == []


@pytest.mark.parametrize("error", [False, True])
def test_restart_from_the_hmi(transferring, error):
    """With a part in the gripper, also after an error of an axis. bRepeat = FALSE: the end is the end."""
    run, hmi = transferring
    if error:
        run.run(5, lambda c: hmi["nStep"] == 21)  # on the way to the right
        run.program.main["aRobot"][2]["NcToPlc"]["ErrorCode"] = 0x4550
        run.run(2, lambda c: hmi["bError"])
        run.run(0.01)  # the text comes one cycle later
        assert (hmi["bError"], hmi["nStep"]) == (True, 21)
        assert hmi["sInfo"] in ("A robot axis reports an error", "A robot axis cannot be switched on")
    else:
        run.run(5, lambda c: hmi["nStep"] == 15)  # still between the parts: first the robot moves up
    hmi["bRestart"], hmi["bRepeat"], run.events = True, False, []
    run.run(0.05 if error else 1, lambda c: not hmi["bRestart"])
    run.run(35, lambda c: hmi["nStep"] == 40)
    assert [e[0] for e in run.events[:4]] == ["release"] * 3 + ["reset"]
    assert [e[1] for e in run.events if e[0] == "attach" and e[2] == transfer.RIGHT] == list(transfer.PARTS)
    assert [e for e in run.events if e[0] in PROBLEMS] == []
    run.run(6)
    assert (hmi["nStep"], hmi["bError"], all(hmi["aPlaced"][1:])) == (40, False, True)


def test_axis_that_cannot_be_switched_on(transferring):
    """Its error comes back at once, also after it was cleared."""
    run, hmi = transferring
    axis = run.program.main["aRobot"][4]["NcToPlc"]
    run.run(20, lambda c: hmi["nStep"] == 40)  # no motion that could report it

    def broken(c):
        axis["ErrorCode"] = 0x4550
        return hmi["bError"] and not hmi["bRestart"]

    run.run(3, broken)
    hmi["bRestart"] = True
    run.run(3, broken)
    run.run(0.01)  # the text comes one cycle later
    assert hmi["sInfo"] == "A robot axis cannot be switched on"
    hmi["bRestart"], run.events = True, []
    run.run(20, lambda c: ("attach", "Netzteil 1", transfer.RIGHT) in c.events)
    assert (hmi["bError"], hmi["sInfo"]) == (False, "Running")
