import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { seek } from "../actions";
import { useWidth } from "../hooks";
import { useStore } from "../store";
import { clusters, cyclesOf, inRange, moved, percent, type Range, seconds, ticks, timeIn, zoomed } from "../timeline";
import { type Recording, type Row, type Span, WORLD } from "../types";
import { Icon } from "./icons";

export const KIND_TEXT = { axis: "Achse bewegt sich", sensor: "Sensor belegt", part: "Teil angehängt" };

export const nameIn = (r: Recording, id: number) => (id === WORLD ? "Welt" : (r.names[id] ?? `Objekt ${id}`));

/** What a row does during one of its spans. */
export function spanText(r: Recording, row: Row, other = 0): string {
  if (row.kind === "axis") return "bewegt sich";
  return row.kind === "sensor" ? `belegt durch ${nameIn(r, other)}` : `hängt an ${nameIn(r, other)}`;
}

const ROW = 22; // height of a row, as in the style sheet

interface Tip {
  x: number;
  y: number;
  value: string;
  lines: string[];
}

interface Props {
  r: Recording;
  range: Range;
  onRange: (range: Range) => void;
}

/** When does what move, where does each part hang? One row for each object. */
export function Gantt({ r, range, onRange }: Props) {
  const [plot, width] = useWidth<HTMLDivElement>();
  const chart = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set());
  const [tip, setTip] = useState<Tip | null>(null);
  const [from, to] = range;
  const x = useCallback((t: number) => ((t - from) / (to - from)) * width, [from, to, width]);
  const cycles = useMemo(() => cyclesOf(r.cycles), [r]);
  const groups = useMemo(() => new Set(r.rows.map((row) => row.group)), [r]);
  const rows = r.rows.filter((row) => row.group === undefined || open.has(row.group));
  const lines = rows.length + (r.collisions.length ? 1 : 0);

  const toggle = useCallback((id: number) => {
    setOpen((before) => {
      const after = new Set(before);
      if (!after.delete(id)) after.add(id);
      return after;
    });
  }, []);

  /** Time under the pointer. */
  const timeAt = (clientX: number) => {
    const box = plot.current?.getBoundingClientRect();
    return box ? from + ((clientX - box.left) / box.width) * (to - from) : from;
  };

  // React listens passively to the wheel, but the page must not zoom here
  useEffect(() => {
    const element = chart.current;
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        onRange(zoomed([from, to], e.deltaY > 0 ? 1.25 : 0.8, timeAt(e.clientX), r.duration));
      } else if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        e.preventDefault();
        onRange(moved([from, to], (((e.deltaX || e.deltaY) * (to - from)) / width) * 1.5, r.duration));
      }
    };
    element?.addEventListener("wheel", wheel, { passive: false });
    return () => element?.removeEventListener("wheel", wheel);
  });

  const scrub = {
    onPointerDown: (e: React.PointerEvent) => {
      if (e.button !== 0) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      seek(timeAt(e.clientX));
    },
    onPointerMove: (e: React.PointerEvent) => {
      if (e.currentTarget.hasPointerCapture(e.pointerId)) seek(timeAt(e.clientX));
    },
  };

  /** Text for a mark, at the mouse or below the mark with the keyboard focus. */
  const showTip = (target: EventTarget, mouse?: { clientX: number; clientY: number }) => {
    const mark = (target as HTMLElement).closest<HTMLElement>("[data-tip]");
    if (!mark) return setTip(null);
    const [value = "", ...lines] = (mark.dataset.tip as string).split("\n");
    const box = mark.getBoundingClientRect();
    setTip({ x: mouse?.clientX ?? box.left, y: mouse?.clientY ?? box.bottom, value, lines });
  };

  return (
    <div
      className="gantt"
      ref={chart}
      role="group"
      tabIndex={0}
      aria-label="Zeitdiagramm. Pfeiltasten wechseln zwischen den Balken, die Eingabetaste springt im Film dorthin."
      onPointerOver={(e) => showTip(e.target, e)}
      onPointerLeave={() => setTip(null)}
      onFocus={(e) => e.target.matches(":focus-visible") && showTip(e.target)}
      onBlur={() => setTip(null)}
      onKeyDown={walk}
      onScroll={() => setTip(null)}
    >
      <div className="gantt-row gantt-head">
        <span className="gantt-name">Sekunden</span>
        <div className="gantt-plot" ref={plot} {...scrub}>
          {ticks(range, width).map((t) => (
            <span key={t} className="tick" style={{ left: x(t) }}>
              {t}
            </span>
          ))}
          {inRange(cycles, range).map(([a, b]) => {
            const left = Math.max(x(a), 0);
            const text = `Zyklus ${cycles.findIndex((c) => c[0] === a) + 1}: ${seconds(b - a)}`;
            if (Math.min(x(b), width) - left < textWidth(text) + 12) return null;
            return (
              <span key={a} className="cycle" style={{ left }}>
                {text}
              </span>
            );
          })}
        </div>
        <span className="gantt-share" title="Anteil am gezeigten Zeitraum">
          aktiv
        </span>
      </div>

      <div className="gantt-lines" aria-hidden="true" style={{ "--rows": `${lines * ROW}px` } as React.CSSProperties}>
        {ticks(range, width).map((t) => (
          <i key={t} style={{ left: x(t) }} />
        ))}
        {r.cycles
          .filter((t) => t >= from && t <= to)
          .map((t) => (
            <i key={`c${t}`} className="start" style={{ left: x(t) }} />
          ))}
      </div>
      <div className="gantt-lines front" aria-hidden="true" style={{ "--rows": `${lines * ROW}px` } as React.CSSProperties}>
        <Cursor range={range} width={width} />
      </div>

      {r.collisions.length > 0 && (
        <div className="gantt-row">
          <span className="gantt-name">Kollisionen</span>
          <div className="gantt-plot" {...scrub}>
            {clusters(
              r.collisions.filter(([t]) => t >= from && t <= to),
              ([t]) => x(t),
              16,
            ).map((c) => {
              const lines = c.events.slice(0, 6).map(([t, a, b]) => `${seconds(t)}: ${nameIn(r, a)} und ${nameIn(r, b)}`);
              if (c.events.length > 6) lines.push(`und ${c.events.length - 6} weitere`);
              const title = c.events.length === 1 ? "Kollision" : `${c.events.length} Kollisionen`;
              return (
                <Mark key={c.x} className="crash" left={c.x} begin={c.events[0]?.[0] ?? 0} tip={[title, ...lines]}>
                  <Icon name="warning" size={14} />
                </Mark>
              );
            })}
          </div>
          <span className="gantt-share" />
        </div>
      )}
      {rows.map((row) => (
        <GanttRow
          key={`${row.kind} ${row.id} ${row.group ?? ""}`}
          r={r}
          row={row}
          range={range}
          x={x}
          width={width}
          scrub={scrub}
          open={groups.has(row.id) && row.group === undefined && row.kind === "axis" ? open.has(row.id) : null}
          onToggle={toggle}
        />
      ))}
      {tip && (
        <div
          className="tip"
          role="tooltip"
          style={{ left: Math.min(tip.x + 12, window.innerWidth - 300), bottom: window.innerHeight - tip.y + 14 }}
        >
          <strong>{tip.value}</strong>
          {tip.lines.map((line) => (
            <span key={line}>{line}</span>
          ))}
        </div>
      )}
    </div>
  );
}

interface RowProps {
  r: Recording;
  row: Row;
  range: Range;
  x: (t: number) => number;
  width: number;
  scrub: object;
  open: boolean | null; // null: there is nothing to open
  onToggle: (id: number) => void;
}

const GanttRow = memo(
  function GanttRow({ r, row, range, x, width, scrub, open, onToggle }: RowProps) {
    const name = nameIn(r, row.id);
    return (
      <div className="gantt-row">
        <span className={`gantt-name ${row.group === undefined ? "" : "member"}`} title={name}>
          {open !== null && (
            <button
              type="button"
              className={`twist ${open ? "open" : ""}`}
              aria-label={open ? "Achsen zuklappen" : "Einzelne Achsen zeigen"}
              onClick={() => onToggle(row.id)}
            >
              <Icon name="chevron" size={11} />
            </button>
          )}
          {name}
        </span>
        <div className="gantt-plot" {...scrub}>
          {inRange(row.spans, range).map((span) => (
            <Bar key={span[0]} r={r} row={row} span={span} x={x} width={width} name={name} />
          ))}
        </div>
        <span className="gantt-share">{percent(timeIn(row.spans, range) / (range[1] - range[0]))}</span>
      </div>
    );
  },
  // the handlers for scrubbing are new objects each time, but they depend only on range and width
  (a, b) => a.r === b.r && a.row === b.row && a.x === b.x && a.open === b.open,
);

function Bar(p: { r: Recording; row: Row; span: Span; x: (t: number) => number; width: number; name: string }) {
  const [begin, end, other] = p.span;
  const left = Math.max(p.x(begin), 0);
  const size = Math.max(Math.min(p.x(end), p.width) - left - 2, 2); // two pixels of air to the next one
  const label = p.row.kind === "axis" ? "" : nameIn(p.r, other ?? WORLD);
  return (
    <Mark
      className={`bar ${p.row.kind}`}
      left={left}
      width={size}
      begin={begin}
      tip={[seconds(end - begin), `${p.name} ${spanText(p.r, p.row, other)}`, `${begin.toFixed(2)} bis ${seconds(end)}`]}
    >
      {label && textWidth(label) + 14 < size && label}
    </Mark>
  );
}

function Mark(p: {
  className: string;
  left: number;
  width?: number;
  begin: number;
  tip: string[];
  children?: React.ReactNode;
}) {
  return (
    <button
      type="button"
      tabIndex={-1}
      className={p.className}
      style={{ left: p.left, width: p.width }}
      data-tip={p.tip.join("\n")}
      aria-label={p.tip.join(", ")}
      onClick={(e) => e.detail === 0 && seek(p.begin)} // by the keyboard, the mouse goes to its own position
    >
      {p.children}
    </button>
  );
}

function Cursor({ range: [from, to], width }: { range: Range; width: number }) {
  const time = useStore((s) => s.playTime);
  if (time < from || time > to) return null;
  return <b style={{ left: ((time - from) / (to - from)) * width }} />;
}

/** Arrow keys go from bar to bar. */
function walk(e: React.KeyboardEvent<HTMLElement>): void {
  const mark = (e.target as HTMLElement).closest(".gantt [data-tip]");
  let next: Element | null | undefined = null;
  if (e.key === "ArrowRight") next = mark?.nextElementSibling;
  else if (e.key === "ArrowLeft") next = mark?.previousElementSibling;
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const rows = [...e.currentTarget.querySelectorAll(".gantt-row")].filter((r) => r.querySelector("[data-tip]"));
    const at = mark ? rows.indexOf(mark.closest(".gantt-row") as Element) : -1;
    next = rows[at + (e.key === "ArrowDown" ? 1 : -1)]?.querySelector("[data-tip]");
  } else return;
  if (next instanceof HTMLElement) {
    e.preventDefault();
    next.focus();
    next.scrollIntoView({ block: "nearest" });
  }
}

const widths = new Map<string, number>();
let pen: CanvasRenderingContext2D | null = null;

function textWidth(text: string): number {
  let w = widths.get(text);
  if (w === undefined) {
    pen ??= document.createElement("canvas").getContext("2d");
    if (!pen) return Number.POSITIVE_INFINITY;
    pen.font = "11px system-ui, sans-serif";
    w = pen.measureText(text).width;
    widths.set(text, w);
  }
  return w;
}
