"""The TwinCAT project in Production_Sim-Demo/: the files of plc/, linked axes and the page of the HMI."""

import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
PROJECT = next(ROOT.glob("Production_Sim-Demo/*/*/LinksRechts/LinksRechts.plcproj"), None)
FOLDERS = ("Sim", "Robot", "LinksRechts")

pytestmark = pytest.mark.skipif(PROJECT is None, reason="the TwinCAT project is not in the repository")


def content(path):
    """Names, declarations and code. XAE may arrange the rest of the file in its own way."""
    kept = {"POU", "Method", "Action", "DUT", "GVL", "Declaration", "ST"}
    return [(e.tag, e.get("Name"), (e.text or "").strip()) for e in ET.parse(path).iter() if e.tag in kept]


def test_same_files_as_in_plc():
    """After a change in plc/ copy the files to the project, after a change in XAE copy them to plc/."""
    ours = {f"{f}/{p.name}": p for f in FOLDERS for p in (ROOT / "plc" / f).glob("*.Tc*")}
    listed = [e.get("Include", "").replace("\\", "/") for e in ET.parse(PROJECT).findall(".//{*}Compile")]
    assert sorted(n for n in listed if n.startswith(FOLDERS)) == sorted(ours)
    assert [name for name, p in ours.items() if content(p) != content(PROJECT.parent / name)] == []


def test_axes_are_linked():
    root = ET.parse(next(PROJECT.parents[1].glob("*.tsproj"))).getroot()
    axes = [f"Roboter A{i}" for i in range(1, 7)]
    assert [a.findtext("Name") for a in root.iter("Axis")] == axes
    links = {
        frozenset([f"{a.get('Name')}^{x.get('VarA')}", f"{b.get('Name')}^{x.get('VarB')}"])
        for a in root.iter("OwnerA")
        for b in a.iter("OwnerB")
        for x in b.iter("Link")
    }
    plc = "TIPC^LinksRechts^LinksRechts Instance^PlcTask"
    for i, name in enumerate(axes, 1):
        nc = f"TINC^NC-Task 1 SAF^Axes^{name}"
        assert {f"{plc} Inputs^MAIN.aRobot[{i}].NcToPlc", f"{nc}^Outputs^ToPlc"} in links
        assert {f"{plc} Outputs^MAIN.aRobot[{i}].PlcToNc", f"{nc}^Inputs^FromPlc"} in links


class Page(HTMLParser):
    """The controls of a page and the texts of its attributes."""

    def __init__(self, text):
        super().__init__()
        self.ids, self.texts, self.data = [], [], None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.data = ""
        else:
            self.ids.append(dict(attrs)["id"])
            self.texts += [value or "" for _, value in attrs]

    def handle_data(self, data):
        if self.data is not None:
            self.data += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.texts.append(json.dumps(json.loads(self.data)))
            self.data = None


def test_page_fits_to_the_plc():
    page = next(ROOT.glob("Production_Sim-Demo/*/*/Pages/ProductionSimDemo.content"))
    page = Page(page.read_text("utf-8-sig"))
    assert len(set(page.ids)) == len(page.ids)
    text = "\n".join(page.texts)
    assert set(re.findall(r'"event": "(\w+)\.', text)) <= set(page.ids)

    declared = (ROOT / "plc/LinksRechts/ST_Hmi.TcDUT").read_text("utf-8")
    last = dict(re.findall(r"^    (\w+) +: (?:ARRAY\[0\.\.(\d+)\])?", declared, re.M))  # "" without an array
    used = re.findall(r"%s%ADS\.PLC1\.MAIN\.stHmi::(\w+)(?:\[(\d+)\])?[|%]", text)
    assert len(used) == text.count("%s%")
    assert {name for name, _ in used} == set(last)
    for name, index in used:
        assert bool(index) == bool(last[name]), name
        assert not index or 1 <= int(index) <= int(last[name]), (name, index)
