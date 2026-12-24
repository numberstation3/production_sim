import { useEffect, useMemo, useState } from "react";
import { endPlayback, seek, showRecording, togglePlaying } from "../actions";
import { api } from "../api";
import { get, run, set, useStore } from "../store";
import { cyclesOf, moved, type Range, seconds } from "../timeline";
import type { Recording, RecordingInfo } from "../types";
import { Button, Segmented } from "./fields";
import { Gantt, KIND_TEXT } from "./Gantt";
import { Panel } from "./Panel";
import { SpanTable } from "./SpanTable";

/** Recordings with cycle time, diagram and playback in the view. */
export function Timeline() {
  const recording = useStore((s) => s.recording);
  const project = useStore((s) => s.project);
  const running = useStore((s) => s.status.recording);
  const live = useStore((s) => s.status.live);
  const [list, setList] = useState<RecordingInfo[]>([]);

  const load = async () => {
    const all = (await run(api.recordings())) ?? [];
    setList(all);
    if (all.some((r) => r.name === get().recording?.name)) return;
    endPlayback();
    if (all[0]) await showRecording(all[0].name);
    else set({ recording: null, film: null });
  };
  // biome-ignore lint: a recording that has just been stopped is new in the list
  useEffect(() => {
    load();
  }, [project, running]);

  return (
    <Panel
      title="Taktzeit"
      head={
        <>
          {list.length > 0 && (
            <select
              aria-label="Aufzeichnung"
              value={recording?.name ?? ""}
              onChange={(e) => {
                showRecording(e.target.value);
              }}
            >
              {list.map((r) => (
                <option key={r.name} value={r.name}>
                  {dateText(r.name)} ({r.duration.toFixed(0)} s)
                </option>
              ))}
            </select>
          )}
          {recording && (
            <Button
              look="quiet"
              icon="trash"
              title="Aufzeichnung löschen"
              onClick={async () => {
                await run(api.removeRecording(recording.name));
                await load();
              }}
            />
          )}
          {recording ? <Tiles r={recording} /> : <span className="space" />}
        </>
      }
    >
      {recording ? (
        <Content key={recording.name} r={recording} />
      ) : (
        <p className="empty">
          {running
            ? "Die Aufnahme läuft. Nach dem Beenden steht sie hier."
            : `Noch keine Aufzeichnung. ${live ? "Oben" : "In den Live-Betrieb wechseln und dort"} „Aufnehmen“ drücken.`}
        </p>
      )}
    </Panel>
  );
}

const dateText = (name: string) => {
  const [date = "", time = ""] = name.split("_");
  return `${date.split("-").reverse().join(".")} ${time.replaceAll("-", ":")}`;
};

function Tiles({ r }: { r: Recording }) {
  const times = cyclesOf(r.cycles).map(([a, b]) => b - a);
  const tiles: [string, string][] = times.length
    ? [
        ["Taktzeit im Mittel", seconds(times.reduce((sum, t) => sum + t, 0) / times.length)],
        ["kürzeste", seconds(Math.min(...times))],
        ["längste", seconds(Math.max(...times))],
        ["Zyklen", String(times.length)],
      ]
    : [["Dauer", seconds(r.duration)]];
  tiles.push(["Kollisionen", String(r.collisions.length)]);
  return (
    <div className="tiles">
      {tiles.map(([label, value]) => (
        <div key={label} className="tile">
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
      {!times.length && (
        <p className="hint">
          {r.cycles.length
            ? "Die Aufzeichnung enthält nur einen Zyklusanfang. Für die Taktzeit länger aufnehmen."
            : "Für die Taktzeit setzt das SPS-Programm am Anfang jedes Zyklus GVL_Sim.stCtrl.bCycle."}
        </p>
      )}
    </div>
  );
}

function Content({ r }: { r: Recording }) {
  const [range, setRange] = useState<Range>([0, r.duration]);
  const [table, setTable] = useState(false);
  const cycles = useMemo(() => cyclesOf(r.cycles), [r]);
  const chosen = [[0, r.duration] as Range, ...cycles].findIndex(([a, b]) => a === range[0] && b === range[1]);
  const kinds = [...new Set(r.rows.map((row) => row.kind))];
  useFollow(range, setRange, r.duration);
  if (!r.rows.length) {
    return <p className="empty">In dieser Aufzeichnung hat sich nichts bewegt.</p>;
  }
  return (
    <>
      <div className="controls">
        <PlayControls />
        <select
          aria-label="Zeitraum"
          title="Zeitraum für Diagramm und Tabelle. Strg + Mausrad im Diagramm vergrößert stufenlos."
          value={chosen}
          onChange={(e) => {
            const k = Number(e.target.value);
            setRange(k === 0 ? [0, r.duration] : (cycles[k - 1] as Range));
          }}
        >
          <option value={0}>Ganze Aufzeichnung</option>
          {cycles.map(([a, b], k) => (
            <option key={a} value={k + 1}>
              Zyklus {k + 1}: {seconds(b - a)}
            </option>
          ))}
          {chosen < 0 && (
            <option value={-1}>
              Ausschnitt {range[0].toFixed(1)} bis {seconds(range[1])}
            </option>
          )}
        </select>
        <Segmented
          value={table ? "table" : "chart"}
          onChange={(v) => setTable(v === "table")}
          options={[
            ["chart", "Diagramm"],
            ["table", "Tabelle"],
          ]}
        />
        {!table && (
          <ul className="legend" aria-label="Legende">
            {kinds.map((kind) => (
              <li key={kind}>
                <i className={`swatch ${kind}`} />
                {KIND_TEXT[kind]}
              </li>
            ))}
          </ul>
        )}
      </div>
      {table ? <SpanTable r={r} range={range} /> : <Gantt r={r} range={range} onRange={setRange} />}
    </>
  );
}

/** Move the diagram on while the playback runs out of it. */
function useFollow(range: Range, setRange: (r: Range) => void, duration: number): void {
  const left = useStore((s) => s.playing && (s.playTime > range[1] || s.playTime < range[0]) && s.playTime < duration);
  useEffect(() => {
    if (left) setRange(moved(range, get().playTime - range[0], duration));
  }, [left, range, setRange, duration]);
}

const SPEEDS = [0.25, 0.5, 1, 2, 5];

function PlayControls() {
  const playing = useStore((s) => s.playing);
  const time = useStore((s) => s.playTime);
  const [speed, setSpeed] = useState(1);
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let request = requestAnimationFrame(function tick(now) {
      const next = get().playTime + ((now - last) / 1000) * speed;
      last = now;
      seek(next);
      if (next >= (get().recording?.duration ?? 0)) set({ playing: false });
      else request = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(request);
  }, [playing, speed]);
  return (
    <div className="play">
      <Button
        icon={playing ? "pause" : "play"}
        look="primary"
        title={playing ? "Anhalten (Leertaste)" : "In der 3D-Ansicht abspielen (Leertaste)"}
        onClick={togglePlaying}
      />
      <output>{seconds(time)}</output>
      <select aria-label="Geschwindigkeit" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
        {SPEEDS.map((s) => (
          <option key={s} value={s}>
            {s}×
          </option>
        ))}
      </select>
    </div>
  );
}
