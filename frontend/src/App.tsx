import { useEffect, useRef } from "react";
import { duplicateSelected, endPlayback, getViewport, removeSelected, togglePlaying } from "./actions";
import { api } from "./api";
import { Dialogs } from "./components/Dialogs";
import { Events } from "./components/Events";
import { Icon } from "./components/icons";
import { Inspector } from "./components/Inspector";
import { Timeline } from "./components/Timeline";
import { Topbar } from "./components/Topbar";
import { Tree } from "./components/Tree";
import { ViewportView } from "./components/ViewportView";
import { dismiss, get, isMoving, run, set, toast, useStore } from "./store";

export function App() {
  const connected = useStore((s) => s.connected);
  const project = useStore((s) => s.project);
  const panel = useStore((s) => (s.project ? s.panel : "none"));

  useEffect(() => {
    if (connected) run(api.templates()).then((templates) => templates && set({ templates }));
  }, [connected]);
  useEffect(() => {
    if (project === null) set({ dialog: { kind: "projects" } });
    document.title = project ? `${project} – Produktionssimulator` : "Produktionssimulator";
  }, [project]);
  useEffect(() => {
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);

  return (
    <div className="app">
      <Topbar />
      {!connected && project !== undefined && (
        <p className="lost" role="alert">
          Keine Verbindung zum Simulator. Sobald er wieder läuft, geht es von selbst weiter.
        </p>
      )}
      <div className="main">
        <Tree />
        <ViewportView />
        <Inspector />
      </div>
      {panel === "timeline" && <Timeline />}
      {panel === "events" && <Events />}
      <Dialogs />
      <Toasts />
    </div>
  );
}

function Toasts() {
  const toasts = useStore((s) => s.toasts);
  const dialog = useStore((s) => s.dialog);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // what is shown last lies on top, also above a dialog
    ref.current?.hidePopover();
    if (toasts.length) ref.current?.showPopover();
  }, [toasts, dialog]);
  return (
    <div className="toasts" ref={ref} popover="manual" aria-live="polite">
      {toasts.map((t) => (
        <button key={t.id} type="button" className={t.error ? "bad" : ""} title="Ausblenden" onClick={() => dismiss(t.id)}>
          <Icon name={t.error ? "warning" : "check"} />
          {t.text}
        </button>
      ))}
    </div>
  );
}

const SIDES = { 1: "iso", 2: "top", 3: "front", 4: "right" } as const;

function shortcut(e: KeyboardEvent): void {
  const target = e.target as HTMLElement;
  const key = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && key === "s") {
    e.preventDefault(); // the browser would save its page
    target.blur(); // takes over what has just been typed
    if (get().project) toast("Alles ist gespeichert. Für eine Datei zum Sichern auf den Projektnamen klicken.");
    return;
  }
  if (get().dialog || target.closest("input:not([type=range], [type=checkbox]), textarea, select")) return;
  const edit = get().project && !isMoving();
  const actions: Record<string, (() => void) | false | null | undefined | ""> = e.ctrlKey || e.metaKey
    ? {
        z: edit && (() => run(e.shiftKey ? api.redo() : api.undo())),
        y: edit && (() => run(api.redo())),
        d: edit && duplicateSelected,
      }
    : {
        w: edit && (() => set({ tool: "move" })),
        e: edit && (() => set({ tool: "rotate" })),
        n: edit && get().selection !== null && (() => set({ originMode: !get().originMode })),
        f: () => getViewport()?.fit(),
        delete: edit && removeSelected,
        escape: escape,
        // a focused button takes the space bar itself
        " ": get().panel === "timeline" && !target.closest("button, summary, [role=treeitem]") && togglePlaying,
      };
  const side = SIDES[key as unknown as keyof typeof SIDES];
  const action = actions[key] || (side && !e.ctrlKey && !e.altKey && (() => getViewport()?.look(side)));
  if (!action) return;
  e.preventDefault();
  action();
}

/** Leave the present mode, one after the other. */
function escape(): void {
  const { pick, originMode, playback } = get();
  if (pick) set({ pick: null });
  else if (originMode) set({ originMode: false });
  else if (playback) endPlayback();
  else set({ selection: null });
}
