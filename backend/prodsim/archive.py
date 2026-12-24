"""A project as one file, to keep its present state or to pass it on.

The file is an ordinary ZIP archive of the project folder, without the recordings
and without imported bodies that nothing uses.
"""

from __future__ import annotations

import io
import re
import tempfile
import zipfile
import zlib
from pathlib import Path

from pydantic import ValidationError

from .editor import check
from .project import Project, Workspace, used_assets

SCENE = "project.json"
MEMBER = re.compile(r"project\.json|assets/\w+\.(glb|json)")  # nothing else is unpacked
LIMIT = 4 << 30  # bytes of all unpacked files, no real cell is that large


def pack(project: Project) -> bytes:
    needed = used_assets(project.load())
    _need_bodies(project, needed)
    names = [SCENE, *(f"assets/{asset_id}.{kind}" for asset_id in needed for kind in ("glb", "json"))]
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.write(project.folder / name, f"{project.name}/{name}")
    return result.getvalue()


def unpack(workspace: Workspace, data: bytes, file: str) -> Project:
    """Make a new project from such a file. It is called like the file, if necessary with a number."""
    try:
        with (
            zipfile.ZipFile(io.BytesIO(data)) as z,
            tempfile.TemporaryDirectory(prefix=".", dir=workspace.root) as tmp,
        ):
            project = Project(Path(tmp) / "project")
            _extract(z, project.folder)
            scene = project.load()
            check(scene)
            _need_bodies(project, used_assets(scene))
            return workspace.adopt(project.folder, Path(file).stem)
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as e:  # RuntimeError: with a password
        raise ValueError(f"{file} ist beschädigt oder keine Projektdatei des Simulators") from e
    except ValidationError as e:
        problem = e.errors()[0]
        where = ".".join(str(k) for k in problem["loc"]) or SCENE
        raise ValueError(
            f"{file} passt nicht zu dieser Version des Simulators ({where}: {problem['msg']})"
        ) from e
    except ValueError as e:
        raise ValueError(f"{file} lässt sich nicht laden: {e}") from e


def _extract(z: zipfile.ZipFile, folder: Path) -> None:
    """The files of the project, wherever its folder is in the archive."""
    roots = [n.removesuffix(SCENE) for n in z.namelist() if n == SCENE or n.endswith(f"/{SCENE}")]
    if len(roots) != 1:
        raise ValueError("Darin sind mehrere Projekte" if roots else f"Darin fehlt {SCENE}")
    inside = {i.filename.removeprefix(roots[0]): i for i in z.infolist() if i.filename.startswith(roots[0])}
    files = {name: info for name, info in inside.items() if MEMBER.fullmatch(name)}
    if sum(info.file_size for info in files.values()) > LIMIT:
        raise ValueError("Der Inhalt ist zu groß")
    (folder / "assets").mkdir(parents=True)
    for name, info in files.items():
        (folder / name).write_bytes(z.read(info))


def _need_bodies(project: Project, needed: dict[str, str]) -> None:
    """Better no file than one without a part of the cell."""
    for asset_id, owner in needed.items():
        try:
            project.assets[asset_id]
        except Exception as e:  # missing, or the content is something else
            raise ValueError(f"Der Körper von „{owner}“ fehlt oder ist beschädigt") from e
