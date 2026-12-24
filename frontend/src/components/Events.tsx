import { useState } from "react";
import { api } from "../api";
import { get, run, set, toast, useStore } from "../store";
import { type Obj, partType, type SimEvent } from "../types";
import { Button, Check } from "./fields";
import { Icon, type IconName } from "./icons";
import { Panel } from "./Panel";

type Name = (id: number) => string;

const KINDS: Record<string, [IconName, (a: number, b: number, name: Name) => string]> = {
  attach: ["link", (a, b, name) => `${name(a)} angehängt an ${name(b)}`],
  release: ["link", (a, b, name) => `${name(a)} gelöst von ${name(b)}`],
  detect: ["sensor", (a, b, name) => `${name(a)} erkennt ${name(b)}`],
  clear: ["sensor", (a, _b, name) => `${name(a)} ist wieder frei`],
  collision: ["warning", (a, b, name) => `Kollision: ${name(a)} und ${name(b)}`],
  unreachable: ["warning", (a, _b, name) => `${name(a)} kann den Achsen nicht folgen, die Stellung ist mit seinen Maßen nicht möglich`],
  remove: ["sink", (a, _b, name) => `${name(a)} aus der Szene genommen`],
  refill: ["magazine", (a, _b, name) => `${name(a)} nachgefüllt`],
  cycle: ["play", () => "Neuer Zyklus"],
  reset: ["reset", () => "Anlage zurückgesetzt"],
};

/** What has happened in the live mode, the newest first. */
export function Events() {
  const all = useStore((s) => s.events);
  const byId = useStore((s) => s.byId);
  const live = useStore((s) => s.status.live);
  const [only, setOnly] = useState(false);
  const events = only ? all.filter((e) => e[1] === "collision") : all;
  const name = (id: number) => byId.get(id)?.name ?? `Objekt ${id}`;
  return (
    <Panel
      title="Meldungen"
      head={
        <>
          <Check value={only} onChange={setOnly}>
            nur Kollisionen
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
          <Line key={`${e.join()} ${all.length - k}`} event={e} name={name} byId={byId} />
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

function Line({ event, name, byId }: { event: SimEvent; name: Name; byId: Map<number, Obj> }) {
  const [t, kind, a, b] = event;
  const [icon, text] = KINDS[kind] ?? ["list", () => kind];
  const [first, second] = [byId.get(a), byId.get(b)];
  return (
    <li className={kind}>
      <time>{t.toFixed(2)} s</time>
      <Icon name={icon} size={14} />
      <button type="button" className="text" disabled={!first} onClick={() => set({ selection: a })}>
        {text(a, b, name)}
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
