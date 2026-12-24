import { type ReactNode, useState } from "react";
import { set } from "../store";
import { Button } from "./fields";

let kept = 330; // height, stays while the panel is closed

/** Area at the bottom with a height that can be changed with the mouse. */
export function Panel(p: { title: string; head: ReactNode; children: ReactNode }) {
  const [height, setHeight] = useState(kept);
  const resize = (value: number) => {
    kept = Math.min(Math.max(value, 140), window.innerHeight * 0.75);
    setHeight(kept);
  };
  return (
    <section className="panel" style={{ height }} aria-label={p.title}>
      <div
        className="grip"
        role="separator"
        aria-orientation="horizontal"
        aria-label="Höhe ändern"
        tabIndex={0}
        onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
        onPointerMove={(e) => {
          if (e.currentTarget.hasPointerCapture(e.pointerId)) resize(window.innerHeight - e.clientY);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowUp") resize(height + 20);
          else if (e.key === "ArrowDown") resize(height - 20);
        }}
      />
      <header>
        <h2>{p.title}</h2>
        {p.head}
        <Button look="quiet" icon="close" title="Schließen" onClick={() => set({ panel: "none" })} />
      </header>
      {p.children}
    </section>
  );
}
