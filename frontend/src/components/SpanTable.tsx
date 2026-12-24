import { type ReactNode, useState } from "react";
import { cyclesOf, inRange, percent, type Range, timeIn } from "../timeline";
import type { Recording } from "../types";
import { nameIn, spanText } from "./Gantt";
import { Icon } from "./icons";

const LIMIT = 300; // lines below one object

/** The numbers of the diagram as a table. */
export function SpanTable({ r, range }: { r: Recording; range: Range }) {
  const total = range[1] - range[0];
  const cycles = cyclesOf(r.cycles);
  const collisions = r.collisions.filter(([t]) => t >= range[0] && t <= range[1]);
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th>Objekt</th>
            <th>Zustand</th>
            <th className="num">Beginn in s</th>
            <th className="num">Ende in s</th>
            <th className="num">Dauer in s</th>
            <th className="num">Anteil</th>
          </tr>
        </thead>
        {cycles.length > 0 && (
          <Group name="Zyklen" text={`${cycles.length} vollständig`} start>
            {cycles.map(([a, b], k) => (
              <Line key={a} text={`Zyklus ${k + 1}`} begin={a} end={b} />
            ))}
          </Group>
        )}
        {collisions.length > 0 && (
          <Group name="Kollisionen" text={`${collisions.length} ×`}>
            {collisions.slice(0, LIMIT).map(([t, a, b]) => (
              <Line key={`${t} ${a} ${b}`} text={`${nameIn(r, a)} und ${nameIn(r, b)}`} begin={t} />
            ))}
          </Group>
        )}
        {r.rows.map((row) => {
          const spans = inRange(row.spans, range);
          const time = timeIn(spans, range);
          const what = { axis: "bewegt sich", sensor: "belegt", part: "angehängt" }[row.kind];
          const name = nameIn(r, row.id);
          return (
            <Group
              key={`${row.kind} ${row.id} ${row.group ?? ""}`}
              name={row.group === undefined ? name : `${nameIn(r, row.group)} ${name}`}
              text={`${spans.length} × ${what}`}
              time={time}
              share={time / total}
            >
              {spans.slice(0, LIMIT).map(([a, b, other]) => (
                <Line key={a} text={spanText(r, row, other)} begin={a} end={b} />
              ))}
            </Group>
          );
        })}
      </table>
    </div>
  );
}

function Group(p: { name: string; text: string; time?: number; share?: number; start?: boolean; children: ReactNode[] }) {
  const [open, setOpen] = useState(p.start ?? false);
  return (
    <tbody>
      <tr className="group">
        <th scope="rowgroup">
          <button type="button" className={`twist ${open ? "open" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}>
            <Icon name="chevron" size={11} />
            {p.name}
          </button>
        </th>
        <td>{p.text}</td>
        <td />
        <td />
        <td className="num">{p.time?.toFixed(2)}</td>
        <td className="num">{p.share !== undefined && percent(p.share)}</td>
      </tr>
      {open && p.children}
      {open && p.children.length === LIMIT && (
        <tr>
          <td />
          <td colSpan={5}>Nur die ersten {LIMIT} Zeilen. Oben einen kürzeren Zeitraum wählen, um den Rest zu sehen.</td>
        </tr>
      )}
    </tbody>
  );
}

function Line(p: { text: string; begin: number; end?: number }) {
  return (
    <tr>
      <td />
      <td>{p.text}</td>
      <td className="num">{p.begin.toFixed(2)}</td>
      <td className="num">{p.end?.toFixed(2)}</td>
      <td className="num">{p.end !== undefined && (p.end - p.begin).toFixed(2)}</td>
      <td />
    </tr>
  );
}
