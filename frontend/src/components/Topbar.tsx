import { showRecording } from "../actions";
import { api } from "../api";
import { WARNINGS } from "../kinds";
import { run, set, useStore } from "../store";
import { Button, Segmented } from "./fields";
import { Icon } from "./icons";

export function Topbar() {
  const project = useStore((s) => s.project);
  const connected = useStore((s) => s.connected);
  const canUndo = useStore((s) => s.canUndo);
  const canRedo = useStore((s) => s.canRedo);
  const panel = useStore((s) => s.panel);
  const warnings = useStore((s) => s.events.filter((e) => WARNINGS.has(e[1])).length);
  const { live, recording } = useStore((s) => s.status);

  return (
    <header className="topbar">
      <Button
        icon="folder"
        title="Projekte: öffnen, anlegen, als Datei speichern und laden"
        onClick={() => set({ dialog: { kind: "projects" } })}
      >
        {project ?? "Kein Projekt"}
      </Button>
      {project && (
        <>
          {connected && (
            <span className="saved" title="Jede Änderung wird sofort im Projekt gespeichert">
              <Icon name="check" size={13} />
              gespeichert
            </span>
          )}
          <Button icon="undo" title="Rückgängig (Strg+Z)" disabled={!canUndo || live} onClick={() => run(api.undo())} />
          <Button icon="redo" title="Wiederholen (Strg+Y)" disabled={!canRedo || live} onClick={() => run(api.redo())} />
          <span className="space" />
          <Segmented
            value={live ? "live" : "edit"}
            onChange={(value) => run(api.setLive(value === "live"))}
            options={[
              ["edit", "Bearbeiten", "Anlage aufbauen und einstellen"],
              ["live", "Live", "Achsen und Befehle kommen aus TwinCAT"],
            ]}
          />
          {live && (
            <>
              <Button icon="reset" title="Alle Teile zurück an ihren Anfang" onClick={() => run(api.reset())}>
                Zurücksetzen
              </Button>
              <Button
                icon={recording ? "stop" : "record"}
                look={recording ? "danger" : undefined}
                title="Bewegung und Taktzeit aufzeichnen"
                onClick={async () => {
                  const name = await run(api.record(!recording));
                  if (!name) return;
                  set({ panel: "timeline" });
                  showRecording(name);
                }}
              >
                {recording ? "Aufnahme beenden" : "Aufnehmen"}
              </Button>
            </>
          )}
          <span className="space" />
          <Button
            icon="chart"
            title="Aufzeichnungen und Taktzeit"
            pressed={panel === "timeline"}
            onClick={() => set({ panel: panel === "timeline" ? "none" : "timeline" })}
          >
            Taktzeit
          </Button>
          <Button
            icon="list"
            title="Was in der Anlage passiert, auch Kollisionen und andere Warnungen"
            pressed={panel === "events"}
            onClick={() => set({ panel: panel === "events" ? "none" : "events" })}
          >
            Meldungen
            {warnings > 0 && <b className="badge">{warnings}</b>}
          </Button>
          <AdsChip />
        </>
      )}
    </header>
  );
}

function AdsChip() {
  const { ads, period, live } = useStore((s) => s.status);
  const enabled = useStore((s) => s.scene.ads.enabled);
  const demo = useStore((s) => s.scene.demo !== "" && s.scene.ads.ip === "127.0.0.1");
  const problem = ads.steps.find((s) => s.state === "error");
  const look = !enabled ? "off" : !ads.online ? "bad" : problem ? "warn" : "ok";
  const name = demo ? "Demo-Steuerung" : "TwinCAT";
  const text = !enabled ? "TwinCAT aus" : ads.online ? name : `${name} getrennt`;
  return (
    <button
      type="button"
      className={`chip ${look}`}
      title={problem ? `${problem.title}: ${problem.text}` : "Verbindung zu TwinCAT einstellen"}
      onClick={() => set({ dialog: { kind: "ads" } })}
    >
      <i className="dot" />
      {text}
      {ads.online && live && <span className="muted">{period.toFixed(0)} ms</span>}
      {problem && <Icon name="warning" size={13} />}
    </button>
  );
}
