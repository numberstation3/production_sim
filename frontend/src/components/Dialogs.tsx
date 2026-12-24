import { type ReactNode, useEffect, useRef, useState } from "react";
import { added, freePlace, insertTemplate } from "../actions";
import { api, type ImportResult } from "../api";
import { useLoaded } from "../hooks";
import { templateIcon } from "../kinds";
import { ZERO } from "../math";
import { run, set, toast, useStore } from "../store";
import { type AdsConfig, type Step, type Template, type Vec3, WORLD } from "../types";
import { Button, Check, NumberField, Segmented, TextField } from "./fields";
import { Icon, type IconName } from "./icons";
import { defaults, ParamForm } from "./ParamForm";
import { SketchView, Thumbnail, TypeInfo, useSketch } from "./SketchView";

const close = () => set({ dialog: null });

export function Dialogs() {
  const dialog = useStore((s) => s.dialog);
  switch (dialog?.kind) {
    case "projects":
      return <Projects />;
    case "ads":
      return <Ads />;
    case "gallery":
      return <Gallery />;
    case "template":
      return <Insert template={dialog.template} />;
    case "import":
      return <Import file={dialog.file} />;
    default:
      return null;
  }
}

function Modal(p: { title: string; icon?: IconName; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  return (
    <dialog ref={ref} className={p.wide ? "wide" : ""} onClose={close} aria-label={p.title}>
      <header>
        {p.icon && <Icon name={p.icon} size={18} />}
        <h2>{p.title}</h2>
        <Button look="quiet" icon="close" title="Schließen (Esc)" onClick={close} />
      </header>
      <div className="body">{p.children}</div>
      {p.footer && <footer>{p.footer}</footer>}
    </dialog>
  );
}

// ------------------------------------------------------------------ projects

const DEMOS = [
  { kind: "montage", name: "Demo-Zelle", text: "Roboter und Linearachse bauen ein kleines Gerät zusammen." },
  {
    kind: "umsetzen",
    name: "Links nach rechts",
    text: "Ein Roboter setzt sechs Teile um. Zwei Kameras sehen zu, eine fest und eine am Greifer.",
  },
];

function Projects() {
  const current = useStore((s) => s.project);
  const { projects, folder } = useLoaded(api.projects, { projects: [], folder: "" }, [current]);
  const [name, setName] = useState("");
  const [copyOf, setCopyOf] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  /** All of these open a project, the dialog closes when it worked. what: the example, it takes longer. */
  const open = async (action: Promise<unknown>, what = "") => {
    setBusy(what);
    if ((await run(action)) !== undefined) close();
    setBusy(null);
  };
  const submit = () => {
    if (name.trim()) open(copyOf ? api.copyProject(copyOf, name) : api.createProject(name));
  };

  return (
    <Modal title="Projekte" icon="folder">
      <fieldset disabled={busy !== null}>
        {projects.length > 0 && (
          <ul className="projects">
            {projects.map((p) => (
              <li key={p} className={p === current ? "current" : ""}>
                <button type="button" className="text" onClick={() => (p === current ? close() : open(api.openProject(p)))}>
                  <Icon name="folder" />
                  {p}
                  {p === current && <span className="muted">geöffnet</span>}
                </button>
                <Button
                  look="quiet"
                  icon="copy"
                  title={`Kopie von „${p}“ anlegen`}
                  onClick={() => {
                    setCopyOf(p);
                    setName(`${p} Kopie`);
                  }}
                />
              </li>
            ))}
          </ul>
        )}
        <form
          className="line"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <div className="field">
            <label htmlFor="project-name">{copyOf ? `Kopie von „${copyOf}“` : "Neues Projekt"}</label>
            <input
              id="project-name"
              key={copyOf} // take the focus when a copy is wanted
              autoFocus={copyOf !== null}
              value={name}
              placeholder="Name"
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <Button look="primary" disabled={!name.trim()} onClick={submit}>
            {copyOf ? "Kopieren" : "Anlegen"}
          </Button>
          {copyOf && (
            <Button
              onClick={() => {
                setCopyOf(null);
                setName("");
              }}
            >
              Abbrechen
            </Button>
          )}
        </form>
        <div className="offers">
          <h3>Beispiele</h3>
          <p className="hint">Eine nachgebildete Steuerung fährt den Ablauf, TwinCAT ist dafür nicht nötig.</p>
          {DEMOS.map(({ kind, name, text }) => (
            <div className="offer" key={kind}>
              <div>
                <strong>{name}</strong>
                <p className="hint">{text}</p>
              </div>
              <Button
                icon="play"
                look={projects.length ? undefined : "primary"}
                title={`Beispiel „${name}“ öffnen und starten`}
                onClick={() => open(api.openDemo(kind), kind)}
              >
                {busy === kind ? "Wird geladen …" : "Starten"}
              </Button>
            </div>
          ))}
        </div>
      </fieldset>
      {folder && <p className="hint">Änderungen werden sofort gespeichert, in {folder}</p>}
    </Modal>
  );
}

// ------------------------------------------------------------------ TwinCAT

function Ads() {
  const { ads, demo } = useStore((s) => s.scene);
  const { live, ads: status, period, work } = useStore((s) => s.status);
  const change = (changes: Partial<AdsConfig>) => run(api.patchScene({ ads: changes }));
  return (
    <Modal
      title="Verbindung zu TwinCAT"
      icon="link"
      wide
      footer={
        <Button icon="reset" disabled={!ads.enabled} onClick={() => run(api.reconnect())}>
          Neu verbinden
        </Button>
      }
    >
      <div className="columns">
        <fieldset disabled={live}>
          {live && <p className="hint">Im Live-Betrieb sind die Einstellungen gesperrt.</p>}
          {demo && (
            <p className="reading">
              Demo-Projekt: Unter 127.0.0.1 antwortet eine nachgebildete Steuerung. Für den Betrieb mit TwinCAT hier die
              Adresse des TwinCAT-Rechners eintragen.
            </p>
          )}
          <Check value={ads.enabled} onChange={(enabled) => change({ enabled })}>
            <strong>Mit TwinCAT verbinden</strong>
          </Check>
          <TextField
            label="IP-Adresse des TwinCAT-Rechners"
            value={ads.ip}
            placeholder="z. B. 192.168.164.128"
            onChange={(ip) => change({ ip })}
          />
          <TextField
            label="AmsNetId der Laufzeit"
            value={ads.net_id}
            placeholder="z. B. 199.4.42.250.1.1"
            title="Steht in TwinCAT unter System > Routes, bei der Usermode-Runtime in deren Fenster"
            onChange={(net_id) => change({ net_id })}
          />
          <TextField
            label="Eigene AmsNetId (muss zur Route in TwinCAT passen)"
            value={ads.local_net_id}
            placeholder="eigene IP-Adresse + .1.1"
            onChange={(local_net_id) => change({ local_net_id })}
          />
          <div className="grid3">
            <NumberField label="Port der NC" value={ads.nc_port} min={1} max={65535} onChange={(nc_port) => change({ nc_port })} />
            <NumberField label="Port der SPS" value={ads.plc_port} min={1} max={65535} onChange={(plc_port) => change({ plc_port })} />
            <NumberField label="Zykluszeit" unit="ms" value={ads.cycle_ms} min={5} max={1000} onChange={(cycle_ms) => change({ cycle_ms })} />
          </div>
          <TextField label="Globale Variablenliste in der SPS" value={ads.gvl} onChange={(gvl) => change({ gvl })} />
        </fieldset>
        <div>
          <ol className="steps">
            {ads.enabled && status.steps.map((s) => <Diagnosis key={s.title} step={s} />)}
            {!ads.enabled && <li className="hint">Ausgeschaltet. Die Achsen lassen sich von Hand bewegen.</li>}
          </ol>
          {ads.enabled && status.lost && (
            <p className="hint">
              Letzte Unterbrechung um {new Date(status.lost.time * 1000).toLocaleTimeString("de-DE")}: {status.lost.text}
            </p>
          )}
          {status.online && (
            <p className="hint">
              Datenaustausch {status.duration.toFixed(1)} ms, Simulation {work.toFixed(1)} ms, alle {period.toFixed(1)} ms
            </p>
          )}
        </div>
      </div>
    </Modal>
  );
}

const STEP_ICONS: Record<Step["state"], IconName> = { ok: "check", info: "list", error: "warning", wait: "pause" };

function Diagnosis({ step }: { step: Step }) {
  return (
    <li className={step.state}>
      <Icon name={STEP_ICONS[step.state]} />
      <div>
        <strong>{step.title}</strong>
        <p>{step.text}</p>
        {step.hint && <p className="hint">{step.hint}</p>}
      </div>
    </li>
  );
}

// ------------------------------------------------------------------ template

/** All kinematics of TwinCAT with their pictures. */
function Gallery() {
  const templates = useStore((s) => s.templates);
  const known = templates.filter((t) => t.tc_type);
  const groups = [...new Set(known.map((t) => t.group))];
  return (
    <Modal title="Roboter und Kinematiken" icon="robot" wide>
      <p className="hint">
        Alle Typen der TwinCAT Kinematic Transformation. Maße, Nullstellung und Drehrichtungen sind wie dort, die
        Achsstellungen kommen aus der NC.
      </p>
      {groups.map((g) => (
        <section key={g} className="cards">
          <h3>{g}</h3>
          {known
            .filter((t) => t.group === g)
            .map((t) => (
              <button key={t.kind} type="button" title={t.hint} onClick={() => set({ dialog: { kind: "template", template: t } })}>
                {t.sketch && <Thumbnail sketch={t.sketch} />}
                <strong>{t.title}</strong>
                <small>{t.tc_type}</small>
                <small>{t.tc_function}</small>
              </button>
            ))}
        </section>
      ))}
    </Modal>
  );
}

function Insert({ template }: { template: Template }) {
  const [values, setValues] = useState(() => defaults(template));
  const [sketch, problem] = useSketch(template, values);
  const insert = () => {
    insertTemplate(template, values);
    close();
  };
  const hint = <p className="hint">{template.hint}</p>;
  const form = <ParamForm template={template} values={values} onChange={setValues} />;
  return (
    <Modal
      title={template.title}
      icon={templateIcon(template.kind)}
      wide={template.tc_type !== ""}
      footer={
        <>
          {template.tc_type && <Button onClick={() => set({ dialog: { kind: "gallery" } })}>Andere Kinematik wählen</Button>}
          <span className="space" />
          <Button look="primary" disabled={problem !== ""} onClick={insert}>
            Einfügen
          </Button>
        </>
      }
    >
      {template.tc_type ? (
        <div className="columns">
          <div>
            {hint}
            {sketch && <SketchView sketch={sketch} title={template.title} />}
            {problem && <p className="reading bad">{problem}</p>}
            <TypeInfo template={template} />
          </div>
          <div>{form}</div>
        </div>
      ) : (
        <>
          {hint}
          {form}
        </>
      )}
    </Modal>
  );
}

// ------------------------------------------------------------------ import

const UNITS: [string, number][] = [
  ["mm", 1],
  ["cm", 10],
  ["m", 1000],
  ["Zoll", 25.4],
];

function Import({ file }: { file: File }) {
  const stl = /\.stl$/i.test(file.name);
  const [scale, setScale] = useState(1);
  const [split, setSplit] = useState<"one" | "parts">("one");
  const [place, setPlace] = useState<"view" | "file">("view");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    let valid = true;
    setResult(null);
    setProblem("");
    api.importFile(file, scale).then(
      (r) => valid && setResult(r),
      (e: Error) => valid && setProblem(e.message),
    );
    return () => {
      valid = false;
    };
  }, [file, scale]);

  const insert = async () => {
    if (!result) return;
    const { min, max } = result;
    // the middle of the lower side comes to the place in the view
    const middle: Vec3 = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, min[2]];
    const free = place === "view" ? freePlace([max[0] - min[0], max[1] - min[1]], middle) : { parent: WORLD, pose: ZERO };
    close();
    const id = await run(api.insertAsset(result.asset, split, free.parent, free.pose));
    if (id === undefined) return;
    added(id);
    if (result.triangles > 400_000) {
      toast(`${file.name} ist sehr fein (${result.triangles.toLocaleString("de-DE")} Dreiecke), das kann die Ansicht bremsen`);
    }
  };

  const size = result && result.max.map((c, k) => c - (result.min[k] as number));
  return (
    <Modal
      title={file.name}
      icon="file"
      footer={
        <Button look="primary" disabled={!result} onClick={insert}>
          Einfügen
        </Button>
      }
    >
      {problem ? (
        <p className="reading bad">{problem}</p>
      ) : (
        <p className="reading">
          {size
            ? `${size.map((c) => c.toFixed(1)).join(" × ")} mm, ${result.triangles.toLocaleString("de-DE")} Dreiecke`
            : "Die Datei wird eingelesen, bei großen Baugruppen dauert das etwas …"}
        </p>
      )}
      {stl ? (
        <Segmented
          label="Einheit der Datei (steht nicht in STL-Dateien)"
          value={String(scale)}
          options={UNITS.map(([name, factor]) => [String(factor), name])}
          onChange={(v) => setScale(Number(v))}
        />
      ) : (
        <Segmented
          label="Baugruppe einfügen als"
          value={split}
          options={[
            ["one", "ein Objekt", "Lässt sich später noch zerlegen"],
            ["parts", "Einzelteile", "Ein eigenes Objekt für jedes Teil"],
          ]}
          onChange={setSplit}
        />
      )}
      <Segmented
        label="Lage"
        value={place}
        options={[
          ["view", "in der Bildmitte", "Auf dem, was dort steht, und daran befestigt"],
          ["file", "Koordinaten der Datei", "Nullpunkt der Datei im Nullpunkt der Welt"],
        ]}
        onChange={setPlace}
      />
    </Modal>
  );
}
