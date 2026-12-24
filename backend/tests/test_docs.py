"""The documentation fits to the program: links, tables and the examples."""

import re
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from prodsim import frames, templates
from prodsim.demo import transfer
from prodsim.editor import world
from prodsim.project import Workspace
from prodsim.server import create_app
from prodsim.templates import TEMPLATES, machine, serial

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted((ROOT / "docs").glob("*.md"))
KINEMATICS = [k for k, t in TEMPLATES.items() if t.tc_type]


def read(name: str) -> str:
    return (ROOT / "docs" / name).read_text("utf-8")


def prose(text: str) -> str:
    """Without the pieces of code."""
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def section(text: str, number: str) -> str:
    """One chapter, from its heading to the next one of the same level."""
    head = re.search(rf"^(#+) {re.escape(number)}\.? .*$", text, re.M)
    assert head, number
    following = re.search(rf"^#{{1,{len(head[1])}}} ", text[head.end() :], re.M)
    return text[head.end() :][: following.start() if following else None]


def rows(text: str) -> list[list[str]]:
    """Cells of all tables without their heads."""
    lines = re.findall(r"^\s*\|(.*)\|\s*$", text, re.M)
    cells = [[c.strip() for c in line.split("|")] for line in lines]
    rules = [k for k, c in enumerate(cells) if set("".join(c)) <= set("-: ")]
    return [c for k, c in enumerate(cells) if k not in rules and k + 1 not in rules]


@pytest.mark.parametrize("path", [ROOT / "README.md", *DOCS], ids=lambda p: p.name)
def test_links(path: Path):
    text = prose(path.read_text("utf-8"))
    for target in re.findall(r"\]\(([^)#]+)\)", text):
        assert target.startswith("http") or (path.parent / target).exists(), target
    # "file.md §3.4, §5" and "file.md Stufe 6" name chapters that exist
    for name, chapters in re.findall(r"\]\(([\w./]+\.md)\)(?: in)?((?:,? §[\d.]*\d)+)", text):
        for number in re.findall(r"[\d.]*\d", chapters):
            section((path.parent / name).read_text("utf-8"), number)
    for name, number in re.findall(r"\]\(([\w./]+\.md)\)(?: in)? Stufe (\d)", text):
        assert f"## Stufe {number}: " in (path.parent / name).read_text("utf-8"), (name, number)


def test_every_document_and_picture_is_used():
    texts = "".join(p.read_text("utf-8") for p in (ROOT / "README.md", *DOCS))
    assert [p.name for p in DOCS if f"({p.name})" not in texts and f"/{p.name})" not in texts] == []
    pictures = (ROOT / "docs/bilder").iterdir()
    assert [p.name for p in pictures if f"bilder/{p.name})" not in texts] == []


# ---------------------------------------------------------------------- kinematics


def axes_text(kind: str) -> str:
    """The axes like in the table, for example M1–M2 °, M3 mm, M4 °."""
    axes = [(o.name, "°" if o.axis.type == "rot" else "mm") for o in machine(kind, {}).objects if o.axis]
    result = []
    for unit, group in groupby(axes, key=lambda a: a[1]):
        names = [name for name, _ in group]
        result.append(f"{names[0]}{f'–{names[-1]}' if len(names) > 1 else ''} {unit}")
    return ", ".join(result)


def test_table_of_kinematics():
    table = {row[0]: row[1:] for row in rows(section(read("07_kinematiken.md"), "3"))}
    for kind in KINEMATICS:
        t = TEMPLATES[kind]
        assert table[t.title] == [t.tc_type, t.tc_function, axes_text(kind)]
    families = {f"**{TEMPLATES[k].group}**" for k in KINEMATICS}
    assert table.keys() == {TEMPLATES[k].title for k in KINEMATICS} | families


def test_assumptions_and_start_values():
    text = read("07_kinematiken.md")
    assumptions = " ".join(section(text, "4").split())
    start = {row[0]: row[2] for row in rows(section(text, "5"))}
    for kind in KINEMATICS:
        t = TEMPLATES[kind]
        assert t.note in assumptions
        m = machine(kind, {})
        if m.solve is None or t.title not in start:
            continue
        values = {}
        for names, value in re.findall(r"(M\d(?:–M\d)?) = (\d+(?:,\d+)?)", start[t.title]):
            first, last = int(names[1]), int(names[-1])
            values |= {f"M{k}": float(value.replace(",", ".")) for k in range(first, last + 1)}
        real = {o.name: round(o.axis.value, 1) for o in m.objects if o.axis}
        assert values == real, t.title


# ---------------------------------------------------------------------- cameras


def test_code_and_addresses_of_the_cameras():
    text = read("08_kameras.md")
    example = (ROOT / "examples/pick.py").read_text("utf-8")
    pieces = re.findall(r"^```python\n(.*?)^```", text, re.S | re.M)
    assert pieces and all(p in example for p in pieces)
    station = (ROOT / "backend/prodsim/camera/station.py").read_text("utf-8")
    pages = set(re.findall(r"`http://localhost:8101(/[\w.]*)`", section(text, "4")))
    assert pages == {"/", "/image.png", "/stream.mjpg", "/info.json"}
    assert all(re.search(rf"^GET {re.escape(p)}\s", station, re.M) for p in pages)


# ---------------------------------------------------------------------- program structure


def test_numbers_of_the_second_example(tmp_path: Path):
    text = read("10_beispiel_links_rechts.md")
    project = transfer.create(Workspace(tmp_path))
    scene = project.load()
    for numbers, names, _ in rows(section(text, "2")):
        first, *_, last = re.findall(r"\d+", numbers) * 2
        named = re.findall(r"`([^`]+)`", names)
        assert (scene.get(int(first)).name, scene.get(int(last)).name) == (named[0], named[-1])
    steps = {n for row in rows(section(text, "4")) for n in re.findall(r"\d+", row[0])}
    main = (ROOT / "plc/LinksRechts/MAIN.TcPOU").read_text("utf-8")
    assert steps == set(re.findall(r"nStep := (\d+);", main))
    blocks = "".join(p.read_text("utf-8") for p in (ROOT / "plc").glob("*/*.TcPOU"))
    messages = [row[0].strip("`") for row in rows(section(text, "3.4"))]
    assert messages and all(f"sInfo := '{m}';" in blocks for m in messages)

    # the values for the picture processing
    source = (ROOT / "examples/pick.py").read_text("utf-8")
    changes = re.findall(r"^\| [^|]+ \| `([^`|]+)` \| `([^`|]+)` \|$", section(text, "5"), re.M)
    assert len(changes) == 3 and all(source.count(old) == 1 for old, _ in changes)
    mcs = world(scene, 3)
    for name in ("Relais 1", "Relais 2"):
        o = next(o for o in scene.objects if o.name == name)
        corners, _ = project.assets[o.geometry.asset].triangles(o.geometry.node)
        lying = frames.inv(mcs) @ world(scene, o.id)
        # label and lamp stand out by half a millimetre
        assert lying[2, 3] + corners[:, 2].max() == pytest.approx(float(changes[0][1]), abs=0.6)


def test_modules():
    text = read("06_programmaufbau.md")
    package = ROOT / "backend/prodsim"
    known = {row[0].strip("`"): row[2] for row in rows(section(text, "2")) if len(row) == 3}
    parts = {p.name + "/" for p in package.iterdir() if (p / "__init__.py").is_file()}
    assert known.keys() == {p.name for p in package.glob("*.py")} - {"__init__.py"} | parts
    for module, names in known.items():
        path = package / module
        source = "".join(p.read_text("utf-8") for p in (path.glob("*.py") if path.is_dir() else [path]))
        for name in re.findall(r"`([\w.]+)`", names):
            assert re.search(rf"^(def|class) {name.split('.')[-1]}\b|^{name}\b", source, re.M), name

    kinds = " ".join(row[0] for row in rows(section(text, "8")))
    assert set(re.findall(r"\w+\.py", kinds)) == {p.name for p in (package / "templates").glob("*.py")}
    tests = " ".join(row[0] for row in rows(section(text, "14")))
    here = {p.name for p in Path(__file__).parent.glob("test_*.py")}
    assert set(re.findall(r"test_\w+\.py", tests)) == here


def test_names_in_the_program_structure_exist():
    folders = [ROOT / f for f in ("backend/prodsim", "backend/tests", "frontend/src", "plc")]
    files = [p for f in folders for p in f.rglob("*") if p.suffix in {".py", ".ts", ".tsx", ".TcPOU"}]
    words = set(re.findall(r"\w+", " ".join(p.read_text("utf-8") for p in files)))
    known = {p.name for p in [*files, *DOCS]} | {"project.json"}
    text = prose(read("06_programmaufbau.md"))
    for name in re.findall(r"`((?:\w+\.)?[A-Za-z_]\w+)(?:\([^`]*\))?`", text):
        assert name in known or set(name.split(".")) <= words, name


def test_addresses_of_the_server(tmp_path: Path):
    def plain(path: str) -> str:
        return re.sub(r"\{\w+\}", "{}", path)

    documented = set()
    for _, cell in rows(section(section(read("06_programmaufbau.md"), "11"), "REST")):
        for name in re.findall(r"`([^`]+)`", cell):
            documented.add(plain(name.replace("…", "objects/{id}")))
    paths = {getattr(r, "path", "") for r in create_app(Workspace(tmp_path)).routes}
    assert documented == {plain(p.removeprefix("/api/")) for p in paths if p.startswith("/api/")}


def test_example_of_a_new_kinematic(monkeypatch: pytest.MonkeyPatch):
    """The three pieces of code together give a type that moves like its equation."""
    chapter = section(read("06_programmaufbau.md"), "12")
    module, table, check = re.findall(r"^```python\n(.*?)^```", chapter, re.S | re.M)
    names = dict(vars(serial))
    exec(module, names)
    made = SimpleNamespace(XCParams=names["XCParams"], xc=names["xc"])
    entry = eval(f"{{{table}}}", {"_kinematic": templates._kinematic, "serial": made})
    for kind, make in entry.items():
        monkeypatch.setitem(TEMPLATES, kind, make("Roboterarme"))
    assert machine("xc", {}).sketch()["paths"]

    def flange(kind: str, values: list[float], **params: float) -> np.ndarray:
        world = machine(kind, params).worlds(values)
        return np.linalg.inv(world["MCS"]) @ world["Flansch"]

    def turned(deg: float) -> np.ndarray:
        return np.array([np.cos(np.radians(deg)), np.sin(np.radians(deg)), 0])

    space = {"flange": flange, "turned": turned, "np": np}
    exec(check, space)
    space["test_xc"]()
