import { useMemo, useState } from "react";
import { api } from "../api";
import { useMotionTick, useMoving } from "../hooks";
import { ERRORS, kindOf, templateIcon } from "../kinds";
import { isInside } from "../math";
import { ATTACHED, COLLISION, DETECT, EXISTS } from "../motion";
import { run, set, shownMotion, useIsPart, useStore } from "../store";
import { type Obj, WORLD } from "../types";
import { Button } from "./fields";
import { Icon } from "./icons";

const DRAG_TYPE = "application/x-prodsim-object";
const INDENT = 10; // pixels, a robot with a gripper is ten levels deep

export function Tree() {
  const objects = useStore((s) => s.scene.objects);
  const moving = useMoving();
  const [search, setSearch] = useState("");
  const parents = useParents(objects, moving);

  const children = useMemo(() => {
    const result = new Map<number, Obj[]>();
    for (const o of objects) {
      const parent = parents.get(o.id);
      if (parent === undefined) continue; // not in the scene at the moment
      result.set(parent, [...(result.get(parent) ?? []), o]);
    }
    return result;
  }, [objects, parents]);

  const words = search.trim().toLowerCase();
  const found = words ? objects.filter((o) => `${o.name} #${o.id}`.toLowerCase().includes(words)) : null;

  return (
    <aside className="tree">
      <div className="toolbar">
        <input
          type="search"
          placeholder="Suchen (Name oder #Nummer)"
          aria-label="Objekte suchen"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      <InsertMenu />
      {/* dropping on the free area below the rows puts an object into the world */}
      <div className="rows" role="tree" aria-label="Objekte" {...dropTarget(WORLD)}>
        {found
          ? found.map((o) => <Row key={o.id} o={o} depth={0} children={new Map()} />)
          : (children.get(WORLD) ?? []).map((o) => <Row key={o.id} o={o} depth={0} children={children} />)}
        {!objects.length && (
          <p className="empty">Noch keine Objekte. Mit „Einfügen“ beginnen oder eine STEP- oder STL-Datei in die Ansicht ziehen.</p>
        )}
        {found && !found.length && <p className="empty">Nichts gefunden.</p>}
      </div>
    </aside>
  );
}

/** Parent of each object: in the layout, or while it moves where it hangs at the moment. */
function useParents(objects: Obj[], moving: boolean): Map<number, number> {
  useMotionTick();
  const states = shownMotion().states;
  const key = moving ? objects.map((o) => parentNow(o, states)).join() : "";
  // biome-ignore lint: the key stands for the states
  return useMemo(() => {
    const result = new Map<number, number>();
    for (const o of objects) {
      const parent = moving ? parentNow(o, states) : o.parent;
      if (parent >= 0) result.set(o.id, parent);
    }
    return result;
  }, [objects, moving, key]);
}

function parentNow(o: Obj, states: ReturnType<typeof shownMotion>["states"]): number {
  const s = states.get(o.id);
  if (!s) return o.stock_of === null ? o.parent : -1;
  return s.flags & EXISTS ? s.parent : -1;
}

function dropTarget(parent: number) {
  return {
    onDragOver: (e: React.DragEvent) => {
      if (!e.dataTransfer.types.includes(DRAG_TYPE)) return;
      e.preventDefault();
      e.stopPropagation();
      e.currentTarget.classList.add("drop");
    },
    onDragLeave: (e: React.DragEvent) => e.currentTarget.classList.remove("drop"),
    onDrop: (e: React.DragEvent) => {
      e.currentTarget.classList.remove("drop");
      const id = Number(e.dataTransfer.getData(DRAG_TYPE));
      if (!id) return;
      e.preventDefault();
      e.stopPropagation();
      const { byId, scene } = useStore.getState();
      const o = byId.get(id);
      if (o && o.parent !== parent && !isInside(scene.objects, parent, id)) run(api.patch(id, { parent }, true));
    },
  };
}

/** There is something below that does not belong to the template itself, like the gripper on a robot. */
function carries(id: number, own: number[], children: Map<number, Obj[]>): boolean {
  return (children.get(id) ?? []).some((c) => !own.includes(c.id) || carries(c.id, own, children));
}

function Row({ o, depth, children }: { o: Obj; depth: number; children: Map<number, Obj[]> }) {
  const selected = useStore((s) => s.selection === o.id);
  const holdsSelection = useStore((s) => s.selection !== null && isInside(s.scene.objects, s.selection, o.id));
  const ownError = useStore((s) => s.status.ads.errors[o.id] ?? (s.status.cameras[o.id]?.error || undefined));
  const templates = useStore((s) => s.templates);
  const isPart = useIsPart(o.id);
  const moving = useMoving();
  const all = children.get(o.id) ?? [];
  // the parts in a magazine are many and alike
  const stock = all.filter((c) => c.stock_of === o.id);
  const below = all.filter((c) => c.stock_of !== o.id);
  const [open, setOpen] = useState<boolean | null>(null);
  const [stockOpen, setStockOpen] = useState(false);
  const isOpen = open ?? (o.template === null || holdsSelection || carries(o.id, o.template.ids, children));
  const [icon, word] = kindOf(o, templates);
  const state = moving ? shownMotion().states.get(o.id) : undefined;
  const flags = state?.flags ?? 0;
  const error = ownError ?? (state?.error ? (ERRORS[state.error] ?? `Fehler ${state.error}`) : undefined);

  return (
    <>
      <div
        className={`row ${selected ? "selected" : ""} ${o.visible ? "" : "off"}`}
        style={{ paddingLeft: 6 + depth * INDENT }}
        role="treeitem"
        tabIndex={0}
        aria-selected={selected}
        aria-expanded={all.length ? isOpen : undefined}
        title={error ?? `${o.name}, Nummer ${o.id} (${word})`}
        draggable={!moving && o.stock_of === null && !isPart}
        onDragStart={(e) => {
          e.dataTransfer.setData(DRAG_TYPE, String(o.id));
          e.dataTransfer.effectAllowed = "move";
        }}
        {...(moving || o.stock_of !== null ? {} : dropTarget(o.id))}
        onClick={() => set({ selection: o.id })}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") set({ selection: o.id });
          else if (e.key === "ArrowRight") setOpen(true);
          else if (e.key === "ArrowLeft") setOpen(false);
        }}
      >
        <button
          type="button"
          className={`twist ${isOpen ? "open" : ""}`}
          style={{ visibility: all.length ? "visible" : "hidden" }}
          aria-label={isOpen ? "Zuklappen" : "Aufklappen"}
          tabIndex={-1}
          onClick={(e) => {
            e.stopPropagation();
            setOpen(!isOpen);
          }}
        >
          <Icon name="chevron" size={11} />
        </button>
        <Icon name={icon} size={15} />
        <span className="name">{o.name}</span>
        {error && <Icon name="warning" size={13} />}
        {(flags & DETECT) !== 0 && <i className="dot on" title="Sensor belegt" />}
        {(flags & COLLISION) !== 0 && <i className="dot bad" title="Kollision" />}
        {(flags & ATTACHED) !== 0 && <Icon name="link" size={12} />}
        <span className="id">{o.id}</span>
        {!moving && o.stock_of === null && (
          <button
            type="button"
            className="eye"
            title={o.visible ? "Ausblenden" : "Einblenden"}
            onClick={(e) => {
              e.stopPropagation();
              run(api.patch(o.id, { visible: !o.visible }));
            }}
          >
            <Icon name={o.visible ? "eye" : "hidden"} size={14} />
          </button>
        )}
      </div>
      {isOpen && below.map((c) => <Row key={c.id} o={c} depth={depth + 1} children={children} />)}
      {isOpen && stock.length > 0 && (
        <button
          type="button"
          className="row stock"
          style={{ paddingLeft: 24 + depth * INDENT }}
          aria-expanded={stockOpen}
          onClick={() => setStockOpen(!stockOpen)}
        >
          <Icon name="chevron" size={11} />
          {stock.length === 1 ? "1 Teil" : `${stock.length} Teile`} im Magazin
        </button>
      )}
      {isOpen && stockOpen && stock.map((c) => <Row key={c.id} o={c} depth={depth + 2} children={children} />)}
    </>
  );
}

function InsertMenu() {
  const templates = useStore((s) => s.templates);
  const live = useMoving();
  const [open, setOpen] = useState(false);
  const devices = templates.filter((t) => !t.tc_type);
  const groups = [...new Set(devices.map((t) => t.group))];
  if (live) return null;
  return (
    <div className="insert">
      <Button icon="plus" look="primary" pressed={open} onClick={() => setOpen(!open)}>
        Einfügen
      </Button>
      <label className="button">
        <Icon name="file" />
        STEP / STL
        <input
          type="file"
          accept=".step,.stp,.stl"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) set({ dialog: { kind: "import", file } });
          }}
        />
      </label>
      {open && (
        <div className="choices">
          {groups.map((g) => (
            <div key={g}>
              <h3>{g}</h3>
              {g === "Kinematik" && (
                <button
                  type="button"
                  title="Alle Kinematiken der TwinCAT Kinematic Transformation"
                  onClick={() => {
                    setOpen(false);
                    set({ dialog: { kind: "gallery" } });
                  }}
                >
                  <Icon name="robot" />
                  Roboter, Delta, SCARA …
                </button>
              )}
              {devices
                .filter((t) => t.group === g)
                .map((t) => (
                  <button
                    key={t.kind}
                    type="button"
                    title={t.hint}
                    onClick={() => {
                      setOpen(false);
                      set({ dialog: { kind: "template", template: t } });
                    }}
                  >
                    <Icon name={templateIcon(t.kind)} />
                    {t.title}
                  </button>
                ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
