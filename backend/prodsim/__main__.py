"""Command line: python -m prodsim [--project NAME] [--demo [KIND]] ..."""

from __future__ import annotations

import argparse
import logging
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .camera.process import CameraProcess
from .demo.stand_in import DEMOS
from .project import Workspace
from .server import create_app

PROJECTS = Path(__file__).resolve().parents[2] / "projects"


def main() -> None:
    p = argparse.ArgumentParser(prog="prodsim", description="3D-Produktionssimulator im Browser")
    p.add_argument("--project", help="dieses Projekt öffnen (sonst das zuletzt geänderte)")
    p.add_argument(
        "--demo",
        nargs="?",
        const="montage",
        choices=DEMOS,
        help="ein Beispiel öffnen und starten: montage (Demo-Zelle, voreingestellt) oder umsetzen "
        "(Links nach rechts, mit zwei Kameras)",
    )
    p.add_argument("--projects", type=Path, default=PROJECTS, help="Ordner mit den Projekten")
    p.add_argument(
        "--host",
        default="127.0.0.1",
        help="0.0.0.0 = Oberfläche und Kameras auch von anderen Rechnern erreichbar",
    )
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true", help="den Browser nicht öffnen")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    args.projects.mkdir(parents=True, exist_ok=True)
    workspace = Workspace(args.projects)
    known = workspace.projects()
    if args.project and args.project not in known:
        p.error(f"Das Projekt „{args.project}“ gibt es nicht. Vorhanden: {', '.join(known) or 'keines'}")
    project = args.project or next(iter(known), None)
    local = args.host in ("127.0.0.1", "localhost")
    url = f"http://{'localhost' if local or args.host == '0.0.0.0' else args.host}:{args.port}"
    cameras = CameraProcess(url, args.host)
    app = create_app(workspace, project, only_local=local, show_demo=args.demo, cameras=cameras)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    print(f"Simulator: {url}   (Beenden mit Strg+C)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", ws_max_size=1 << 20)


if __name__ == "__main__":
    main()
