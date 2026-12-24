"""Projects on the disk: <root>/<name>/project.json, assets/ and recordings/."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

from .cad import Asset
from .model import Scene

NAME = re.compile(r"[\w][\w .,()+-]{0,79}")
GENERATED = re.compile(r"t[0-9a-f]{12}")  # asset made by a template, see Editor._build


class Assets(Mapping):
    """Assets of a project, loaded when they are needed."""

    def __init__(self, folder: Path):
        self.folder = folder
        self._loaded: dict[str, Asset] = {}

    def __getitem__(self, asset_id: str) -> Asset:
        if asset_id not in self._loaded:
            if not re.fullmatch(r"\w+", asset_id) or not (self.folder / f"{asset_id}.json").is_file():
                raise KeyError(asset_id)
            self._loaded[asset_id] = Asset.load(self.folder, asset_id)
        return self._loaded[asset_id]

    def __iter__(self):
        return (p.stem for p in sorted(self.folder.glob("*.json")))

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def add(self, asset: Asset, asset_id: str) -> str:
        asset.save(self.folder, asset_id)
        self._loaded.pop(asset_id, None)
        return asset_id

    def remove(self, asset_id: str) -> None:
        for suffix in (".json", ".glb"):
            (self.folder / f"{asset_id}{suffix}").unlink(missing_ok=True)
        self._loaded.pop(asset_id, None)


class Project:
    def __init__(self, folder: Path):
        self.folder = folder
        self.assets = Assets(folder / "assets")

    @property
    def name(self) -> str:
        return self.folder.name

    def load(self) -> Scene:
        return Scene.model_validate_json((self.folder / "project.json").read_text("utf-8"))

    def save(self, scene: Scene) -> None:
        """Write to a new file first, so a crash never leaves half a project."""
        self.folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(scene.model_dump(mode="json", exclude_defaults=True), indent=1, ensure_ascii=False)
        new = self.folder / "project.json.new"
        new.write_text(text, "utf-8")
        os.replace(new, self.folder / "project.json")

    def tidy(self, scene: Scene) -> None:
        """Delete the bodies of templates that nothing uses any more: each new dimension makes other ones."""
        shapes = [g for o in scene.objects for g in (o.geometry, o.magazine and o.magazine.geometry) if g]
        used = {g.asset for g in shapes} | {o.template.asset for o in scene.objects if o.template}
        for asset_id in list(self.assets):
            if GENERATED.fullmatch(asset_id) and asset_id not in used:
                self.assets.remove(asset_id)

    def import_file(self, data: bytes, name: str, scale: float = 1.0) -> str:
        """Import a STEP or STL file. Equal files give the same asset."""
        suffix = Path(name).suffix.lower()
        asset_id = hashlib.sha1(data + f"{name}|{scale}".encode()).hexdigest()[:12]
        if asset_id in self.assets:
            return asset_id
        # OpenCascade needs long for large files and may crash on damaged ones: use an own process
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / f"file{suffix}"
            source.write_bytes(data)
            command = [sys.executable, "-m", "prodsim.cad", str(source), name, str(scale)]
            command += [str(self.assets.folder), asset_id]
            done = subprocess.run(command, capture_output=True, text=True, check=False)
        if done.returncode == 0:
            return asset_id
        problem = [line for line in done.stderr.splitlines() if line.startswith("ValueError: ")]
        if problem:
            raise ValueError(problem[-1].removeprefix("ValueError: "))
        raise ValueError(f"Der Import von {name} ist abgebrochen (Code {done.returncode})")


class Workspace:
    """Folder with all projects."""

    def __init__(self, root: Path):
        self.root = root

    def projects(self) -> list[str]:
        found = [p.parent for p in self.root.glob("*/project.json")]
        return [
            f.name for f in sorted(found, key=lambda f: (f / "project.json").stat().st_mtime, reverse=True)
        ]

    def open(self, name: str) -> Project:
        if name not in self.projects():
            raise ValueError(f"Das Projekt „{name}“ gibt es nicht")
        return Project(self.root / name)

    def create(self, name: str) -> Project:
        name = name.strip()
        if not NAME.fullmatch(name) or name.endswith("."):
            raise ValueError(
                "Bitte einen Namen aus Buchstaben, Ziffern, Leerzeichen und . , ( ) + - _ wählen"
            )
        if (self.root / name).exists():
            raise ValueError(f"Es gibt schon ein Projekt „{name}“")
        project = Project(self.root / name)
        project.assets.folder.mkdir(parents=True)
        project.save(Scene())
        return project

    def copy(self, source: str, name: str) -> Project:
        """Save a project under another name, without its recordings."""
        old = self.open(source)
        project = self.create(name)
        project.save(old.load())
        shutil.copytree(old.assets.folder, project.assets.folder, dirs_exist_ok=True)
        return project
