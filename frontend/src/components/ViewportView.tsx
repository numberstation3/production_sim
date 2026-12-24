import { useEffect, useRef, useState } from "react";
import { endPlayback, getViewport, loadProjectFile, setViewport } from "../actions";
import { useMoving, useSelected } from "../hooks";
import { get, isMoving, set, toast, useStore } from "../store";
import { type Side, Viewport } from "../viewport/Viewport";
import { Button, Segmented } from "./fields";

const PICK_TEXT = {
  origin: "Fläche für den neuen Nullpunkt anklicken: Ebene = Mitte der Fläche, Bohrung oder Zapfen = Mittelachse",
  axis: "Zylinderfläche anklicken, um deren Mittelachse als Achse zu nehmen",
  place: "Fläche anklicken, auf die das Objekt gesetzt werden soll",
};

export function ViewportView() {
  const container = useRef<HTMLDivElement>(null);
  const tool = useStore((s) => s.tool);
  const space = useStore((s) => s.space);
  const snap = useStore((s) => s.snap);
  const pick = useStore((s) => s.pick);
  const originMode = useStore((s) => s.originMode);
  const playback = useStore((s) => s.playback);
  const note = useStore((s) => s.status.note);
  const moving = useMoving();
  const selected = useSelected();
  const [problem, setProblem] = useState("");
  const [drop, setDrop] = useState(false);

  useEffect(() => {
    if (!container.current) return;
    let viewport: Viewport;
    try {
      viewport = new Viewport(container.current);
    } catch (e) {
      setProblem(String(e)); // no WebGL
      return;
    }
    setViewport(viewport);
    return () => {
      setViewport(null);
      viewport.dispose();
    };
  }, []);

  const look = (side: Side) => getViewport()?.look(side);

  return (
    <main
      className={`view ${pick ? "picking" : ""} ${drop ? "drop" : ""}`}
      onDragOver={(e) => {
        if (!e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setDrop(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrop(false);
      }}
      onDrop={(e) => {
        setDrop(false);
        const file = e.dataTransfer.files[0];
        if (!file) return;
        e.preventDefault();
        takeFile(file);
      }}
    >
      <div className="canvas" ref={container} data-testid="viewport" />
      {problem && (
        <p className="empty">
          Die 3D-Ansicht braucht WebGL. Bitte die Hardwarebeschleunigung im Browser einschalten. ({problem})
        </p>
      )}
      <div className="overlay top-left">
        {!moving && (
          <>
            <Segmented
              value={tool}
              onChange={(value) => set({ tool: value })}
              options={[
                ["move", "Bewegen", "Verschieben (W)"],
                ["rotate", "Drehen", "Drehen (E)"],
              ]}
            />
            <Segmented
              value={space}
              onChange={(value) => set({ space: value })}
              options={[
                ["world", "Welt", "Pfeile entlang der Weltachsen"],
                ["local", "Objekt", "Pfeile entlang der Achsen des Objekts"],
              ]}
            />
            <select
              className="snap"
              value={snap}
              title="Fangraster beim Ziehen, Drehen dann in 5-Grad-Schritten"
              aria-label="Fangraster"
              onChange={(e) => set({ snap: Number(e.target.value) })}
            >
              <option value={0}>Raster aus</option>
              {[1, 5, 10, 50, 100].map((v) => (
                <option key={v} value={v}>
                  Raster {v} mm
                </option>
              ))}
            </select>
            <Button
              icon="target"
              pressed={originMode}
              disabled={!selected || selected.stock_of !== null}
              title="Nur den Nullpunkt des Objekts bewegen, sein Körper bleibt stehen (N)"
              onClick={() => set({ originMode: !originMode })}
            >
              Nullpunkt
            </Button>
          </>
        )}
      </div>
      <div className="overlay top-right">
        <Button onClick={() => look("iso")} title="Schrägansicht (1)">
          3D
        </Button>
        <Button onClick={() => look("top")} title="Von oben (2)">
          Oben
        </Button>
        <Button onClick={() => look("front")} title="Von vorn (3)">
          Vorn
        </Button>
        <Button onClick={() => look("right")} title="Von rechts (4)">
          Rechts
        </Button>
        <Button icon="fit" onClick={() => getViewport()?.fit()} title="Alles zeigen (F)" />
      </div>
      {pick && (
        <div className="overlay banner">
          {PICK_TEXT[pick.use]}
          <Button onClick={() => set({ pick: null })}>Abbrechen (Esc)</Button>
        </div>
      )}
      {note && !playback && !pick && <div className="overlay banner">{note}</div>}
      {playback && (
        <div className="overlay banner">
          Hier läuft die Aufzeichnung, nicht die Anlage.
          <Button onClick={endPlayback}>Beenden (Esc)</Button>
        </div>
      )}
      {originMode && !pick && (
        <div className="overlay banner">
          Der Nullpunkt wird bewegt, der Körper bleibt stehen.
          <Button onClick={() => set({ originMode: false })}>Fertig (Esc)</Button>
        </div>
      )}
    </main>
  );
}

function takeFile(file: File): void {
  if (/\.zip$/i.test(file.name)) loadProjectFile(file);
  else if (!get().project) toast("Bitte zuerst ein Projekt öffnen", true);
  else if (isMoving()) toast("Objekte lassen sich nur beim Bearbeiten einfügen, nicht im Live-Betrieb", true);
  else if (!/\.(step|stp|stl)$/i.test(file.name)) toast("Hier gehen STEP- und STL-Dateien und als ZIP gespeicherte Projekte", true);
  else set({ dialog: { kind: "import", file } });
}
