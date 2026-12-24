"""Command line: python -m prodsim [--project NAME] [--demo] ..."""

from __future__ import annotations

import argparse
import logging
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .project import Workspace
from .server import create_app

PROJECTS = Path(__file__).resolve().parents[2] / "projects"


def main() -> None:
    p = argparse.ArgumentParser(prog="prodsim", description="3D-Produktionssimulator im Browser")
    p.add_argument("--project", help="dieses Projekt öffnen (sonst das zuletzt geänderte)")
    p.add_argument("--demo", action="store_true", help="die Demo-Zelle öffnen und starten")
    p.add_argument("--projects", type=Path, default=PROJECTS, help="Ordner mit den Projekten")
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 = auch von anderen Rechnern erreichbar")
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
    app = create_app(workspace, project, only_local=args.host == "127.0.0.1", show_demo=args.demo)
    url = f"http://localhost:{args.port}"
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    print(f"Simulator: {url}   (Beenden mit Strg+C)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", ws_max_size=1 << 20)


if __name__ == "__main__":
    main()
