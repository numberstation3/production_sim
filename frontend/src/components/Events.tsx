import { useMemo, useState } from "react";
import { api } from "../api";
import { WARNINGS } from "../kinds";
import { get, run, set, toast, useStore } from "../store";
import { type Axis, type Obj, partType, type SimEvent, unitOf } from "../types";
import { Button, Check, format } from "./fields";
import { Icon, type IconName } from "./icons";
import { Panel } from "./Panel";

/** Text with the names of both objects and the axis of the first one. */
type Text = (a: string, b: string, axis?: Axis | null) => string;

const limit = (axis: Axis | null | undefined, end: "min" | "max") => {
  const value = axis?.[end];
  return axis && value != null ? ` von ${format(value)} ${unitOf(axis)}` : "";
};

const KINDS: Record<string, [IconName, Text]> = {
  attach: ["link", (a, b) => `${a} angehängt an ${b}`],
  release: ["link", (a, b) => `${a} gelöst von ${b}`],
  detect: ["sensor", (a, b) => `${a} erkennt ${b}`],
  clear: ["sensor", (a) => `${a} ist wieder frei`],
  collision: ["warning", (a, b) => `Kollision: ${a} und ${b}`],
  unreachable: ["warning", (a) => `${a} kann den Achsen nicht folgen, die Stellung ist mit seinen Maßen nicht möglich`],
  below: ["warning", (a, _, axis) => `${a} unterschreitet das Minimum${limit(axis, "min")}`],
  above: ["warning", (a, _, axis) => `${a} überschreitet das Maximum${limit(axis, "max")}`],
  remove: ["sink", (a) => `${a} aus der Szene genommen`],
  refill: ["magazine", (a) => `${a} nachgefüllt`],
  cycle: ["play", () => "Neuer Zyklus"],
  reset: ["reset", () => "Anlage zurückgesetzt"],
};

/** What has happened in the live mode, the newest first. */
export function Events() {
  const all = useStore((s) => s.events);
  const byId = useStore((s) => s.byId);
  const live = useStore((s) => s.status.live);
  const names = useNames();
  const [only, setOnly] = useState(false);
  const events = only ? all.filter((e) => WARNINGS.has(e[1])) : all;
  return (
    <Panel
      title="Meldungen"
      head={
        <>
          <Check value={only} onChange={setOnly}>
            nur Warnungen
          </Check>
          <span className="space" />
          <Button disabled={!all.length} onClick={() => set({ events: [] })}>
            Liste leeren
          </Button>
        </>
      }
    >
      <ol className="events">
        {events.map((e, k) => (
          <Line key={`${e.join()} ${all.length - k}`} event={e} names={names} byId={byId} />
        ))}
        {!events.length && (
          <li className="empty">
            {live ? "Noch nichts passiert." : "Hier steht im Live-Betrieb, was in der Anlage passiert."}
          </li>
        )}
      </ol>
    </Panel>
  );
}

/** Every robot has an A1, so its name belongs to the names of its axes. */
function useNames(): Map<number, string> {
  const objects = useStore((s) => s.scene.objects);
  return useMemo(() => {
    const top = new Map(objects.flatMap((o) => (o.template?.ids ?? []).map((id) => [id, o])));
    return new Map(
      objects.map((o) => {
        const robot = o.axis && top.get(o.id);
        return [o.id, robot && robot !== o ? `${robot.name} ${o.name}` : o.name];
      }),
    );
  }, [objects]);
}

function Line({ event, names, byId }: { event: SimEvent; names: Map<number, string>; byId: Map<number, Obj> }) {
  const [t, kind, a, b] = event;
  const [icon, text] = KINDS[kind] ?? ["list", () => kind];
  const [first, second] = [byId.get(a), byId.get(b)];
  const name = (id: number) => names.get(id) ?? `Objekt ${id}`;
  return (
    <li className={WARNINGS.has(kind) ? "warning" : kind}>
      <time>{t.toFixed(2)} s</time>
      <Icon name={icon} size={14} />
      <button type="button" className="text" disabled={!first} onClick={() => set({ selection: a })}>
        {text(name(a), name(b), first?.axis)}
      </button>
      {kind === "collision" && first && second && (
        <Button
          title="Diese beiden Teiletypen dürfen sich ab jetzt berühren. Rückgängig unter Kollisionsprüfung, wenn nichts ausgewählt ist."
          onClick={() => allow(partType(first), partType(second))}
        >
          Berührung erlauben
        </Button>
      )}
    </li>
  );
}

async function allow(a: string, b: string): Promise<void> {
  const pairs = get().scene.collision_ignore;
  if (!pairs.some((p) => p.includes(a) && p.includes(b))) {
    await run(api.patchScene({ collision_ignore: [...pairs, [a, b]] }));
  }
  toast(`${a} und ${b} dürfen sich jetzt berühren`);
}
