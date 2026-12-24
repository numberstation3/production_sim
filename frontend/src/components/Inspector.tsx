import { Fragment, type ReactNode, useEffect, useState } from "react";
import { Matrix4, Vector3 } from "three";
import { originToBody } from "../actions";
import { api } from "../api";
import { useLoaded, useMoving, useSelected, useState3D } from "../hooks";
import { ERRORS, kindOf } from "../kinds";
import { layoutWorlds, matrixToPose, subtree, ZERO } from "../math";
import { ATTACHED, COLLISION, DETECT, EXISTS, MOUNT_OK, type State } from "../motion";
import { continued } from "../names";
import { endJog, get, jogAxis, layoutNow, run, send, set, shownMotion, useIsPart, useStore } from "../store";
import {
  type Axis,
  type AxisLink,
  type Mount,
  type Obj,
  type Params,
  partType,
  type Pose,
  type Template,
  unitOf,
  type Vec3,
  WORLD,
} from "../types";
import { loadAsset } from "../viewport/assets";
import { CameraSection, Preview } from "./CameraSection";
import { Button, Check, copyText, format, Menu, NumberField, Section, Segmented, Select, TextField } from "./fields";
import { Icon } from "./icons";
import { ParamForm } from "./ParamForm";
import { SketchView, TypeInfo, useSketch } from "./SketchView";

type Patch = (changes: object) => Promise<unknown>;

export function Inspector() {
  const o = useSelected();
  const moving = useMoving();
  const project = useStore((s) => s.project);
  if (!project) return <aside className="inspector" />;
  if (!o) return <SceneSettings />;
  const patch: Patch = (changes) => run(api.patch(o.id, changes));
  return (
    <aside className="inspector" key={o.id} aria-label="Eigenschaften">
      <Head o={o} patch={patch} moving={moving} />
      {moving ? (
        <LiveValues o={o} />
      ) : o.stock_of === null ? (
        <Properties o={o} patch={patch} />
      ) : (
        <StockPart o={o} />
      )}
    </aside>
  );
}

function Head({ o, patch, moving }: { o: Obj; patch: Patch; moving: boolean }) {
  const templates = useStore((s) => s.templates);
  const [icon, word] = kindOf(o, templates);
  const fixed = moving || o.stock_of !== null;
  return (
    <div className="head">
      <Icon name={icon} size={20} />
      {fixed ? <h2>{o.name}</h2> : <TextField value={o.name} onChange={(name) => patch({ name })} title="Name" />}
      <span className="number-badge" title="Nummer in der SPS: GVL_Sim.aObj[n]">
        Nr. {o.id}
      </span>
      <p className="hint">{word}</p>
      {!fixed && (
        <div className="buttons">
          <Button icon="copy" title="Duplizieren (Strg+D)" onClick={() => run(api.duplicate(o.id))} />
          <Button icon="trash" title="Löschen (Entf)" onClick={() => run(api.remove(o.id))} />
        </div>
      )}
    </div>
  );
}

function StockPart({ o }: { o: Obj }) {
  const magazine = useStore((s) => s.byId.get(o.stock_of ?? 0));
  return (
    <div className="content">
      <p className="hint">Dieses Teil gehört zum Magazin „{magazine?.name}“ und wird dort eingestellt.</p>
      <Button onClick={() => set({ selection: o.stock_of })}>Magazin auswählen</Button>
    </div>
  );
}

function Properties({ o, patch }: { o: Obj; patch: Patch }) {
  const mount: Mount = { to: "", pose: ZERO, tol_mm: 0.5, tol_deg: 1 };
  const isPart = useIsPart(o.id);
  const more: [string, () => void][] = [];
  if (!o.axis && !isPart) more.push(["Achse (dreht oder verschiebt das Objekt)", () => patch({ axis: { type: "rot" } })]);
  if (!o.magazine) more.push(["Magazin (Raster aus Teilen)", () => patch({ magazine: {} })]);
  if (!o.mount) more.push(["Montageprüfung (sitzt das Teil richtig?)", () => patch({ mount })]);
  if (!o.sensor) more.push(["Sensor", () => patch({ sensor: { type: "beam" } })]);
  if (!o.camera) more.push(["Kamera (Livebild für die Bildverarbeitung)", () => patch({ camera: {} })]);
  return (
    <>
      {isPart ? <DrivenSection o={o} /> : <PoseSection o={o} patch={patch} />}
      <JogSection o={o} />
      <LinkSection o={o} />
      {o.template && <TemplateSection o={o} />}
      {o.geometry && <GeometrySection o={o} patch={patch} />}
      {o.axis && <AxisSection o={o} axis={o.axis} patch={patch} isPart={isPart} />}
      {o.sensor && <SensorSection o={o} patch={patch} />}
      {o.camera && <CameraSection o={o} patch={patch} />}
      {o.magazine && <MagazineSection o={o} patch={patch} />}
      {o.mount && <MountSection o={o} mount={o.mount} patch={patch} />}
      <PlcSection o={o} patch={patch} />
      <div className="content">
        <Menu label="Funktion hinzufügen" icon="plus" items={more} />
      </div>
    </>
  );
}

// ------------------------------------------------------------------ pose

const POSITION = ["x", "y", "z"] as const;
const ANGLES = [
  ["u", "U", "Drehung um Z"],
  ["v", "V", "Drehung um Y"],
  ["w", "W", "Drehung um X"],
] as const;

function PoseFields({ pose, onChange }: { pose: Pose; onChange: (changes: Partial<Pose>) => void }) {
  return (
    <div className="grid3">
      {POSITION.map((k) => (
        <NumberField key={k} label={k.toUpperCase()} unit="mm" value={pose[k]} onChange={(v) => onChange({ [k]: v })} />
      ))}
      {ANGLES.map(([k, label, title]) => (
        <NumberField key={k} label={label} title={title} unit="°" value={pose[k]} onChange={(v) => onChange({ [k]: v })} />
      ))}
    </div>
  );
}

/** Choices for a reference to another object. */
function useObjects(world: string, except?: Set<number>): [number, string][] {
  const objects = useStore((s) => s.scene.objects);
  const list = objects.filter((o) => o.stock_of === null && !except?.has(o.id));
  return [[WORLD, world], ...list.map((o): [number, string] => [o.id, `${o.name} (${o.id})`])];
}

function PoseSection({ o, patch }: { o: Obj; patch: Patch }) {
  const pose = useStore((s) => (s.draft?.id === o.id ? s.draft.pose : o.pose));
  const objects = useStore((s) => s.scene.objects);
  const parents = useObjects("Welt", subtree(objects, o.id));
  return (
    <Section title="Lage">
      <Select
        label="befestigt an"
        value={o.parent}
        options={parents}
        title="Das Objekt bewegt sich mit diesem mit. Beim Wechsel bleibt es an seinem Platz."
        onChange={(parent) => run(api.patch(o.id, { parent }, true))}
      />
      <PoseFields pose={pose} onChange={(changes) => patch({ pose: changes })} />
      <div className="buttons">
        <Button icon="cube" title="Nullpunkt auf eine Fläche eines anderen Objekts setzen und dort befestigen" onClick={() => set({ pick: { use: "place", id: o.id } })}>
          Auf Fläche setzen
        </Button>
        {(pose.u !== 0 || pose.v !== 0 || pose.w !== 0) && (
          <Button onClick={() => patch({ pose: { u: 0, v: 0, w: 0 } })}>Drehung auf 0</Button>
        )}
      </div>
    </Section>
  );
}

/** Instead of the pose for a part of a closed kinematic, for example a rod of a delta robot. */
function DrivenSection({ o }: { o: Obj }) {
  const top = useStore((s) => s.byId.get(s.closed.get(o.id) ?? 0));
  if (!top) return null;
  return (
    <Section title="Lage">
      <p className="hint">
        Gehört zu „{top.name}“. Lage und Befestigung folgen aus den Achsen und Maßen der ganzen Kinematik.
      </p>
      <Button onClick={() => set({ selection: top.id })}>Ganze Kinematik auswählen</Button>
    </Section>
  );
}

// ------------------------------------------------------------------ template

const useTemplate = (o: Obj): Template | undefined =>
  useStore((s) => s.templates.find((t) => t.kind === o.template?.kind));

function TemplateSection({ o }: { o: Obj }) {
  const template = useTemplate(o);
  if (!template || !o.template) return null;
  return (
    <Section title="Maße" closed>
      <TemplateForm id={o.id} template={template} params={o.template.params} />
    </Section>
  );
}

function TemplateForm({ id, template, params }: { id: number; template: Template; params: Params }) {
  const [values, setValues] = useState(params);
  useEffect(() => setValues(params), [params]);
  const [sketch, problem] = useSketch(template, values);
  const changed = JSON.stringify(values) !== JSON.stringify(params);
  return (
    <>
      {sketch && <SketchView sketch={sketch} title={template.title} />}
      {template.tc_type && <TypeInfo template={template} />}
      <ParamForm template={template} values={values} onChange={setValues} />
      {problem && <p className="reading bad">{problem}</p>}
      {changed && (
        <div className="buttons">
          <Button look="primary" disabled={problem !== ""} onClick={() => run(api.changeTemplate(id, values))}>
            Maße übernehmen
          </Button>
          <Button onClick={() => setValues(params)}>Verwerfen</Button>
        </div>
      )}
    </>
  );
}

// ------------------------------------------------------------------ geometry

function GeometrySection({ o, patch }: { o: Obj; patch: Patch }) {
  const g = o.geometry as NonNullable<Obj["geometry"]>;
  const closed = useStore((s) => s.closed.has(o.id)); // its origins are given by the dimensions
  const assembly = useLoaded(
    async () => g.type === "mesh" && (await loadAsset(g.asset)).isAssembly(g.node),
    false,
    [g.asset, g.node],
  );
  const size = (k: number, value: number) => {
    const next = [...g.size] as Vec3;
    next[k] = value;
    if (g.type === "cylinder" && k === 0) next[1] = value;
    return patch({ geometry: { size: next } });
  };
  return (
    <Section title="Körper">
      {g.type === "box" && (
        <div className="grid3">
          {["Länge X", "Breite Y", "Höhe Z"].map((label, k) => (
            <NumberField key={label} label={label} unit="mm" min={0.1} value={g.size[k] as number} onChange={(v) => size(k, v)} />
          ))}
        </div>
      )}
      {g.type === "cylinder" && (
        <div className="grid3">
          <NumberField label="Durchmesser" unit="mm" min={0.1} value={g.size[0]} onChange={(v) => size(0, v)} />
          <NumberField label="Höhe" unit="mm" min={0.1} value={g.size[2]} onChange={(v) => size(2, v)} />
        </div>
      )}
      {g.type === "rope" && (
        <NumberField label="Durchmesser" unit="mm" min={0.1} value={g.size[0]} onChange={(v) => size(0, v)} />
      )}
      <div className="field">
        <span className="label">Farbe</span>
        <div className="buttons">
          <ColorInput value={g.color ?? "#b9c1c9"} onChange={(color) => patch({ geometry: { color } })} />
          {g.color && <Button onClick={() => patch({ geometry: { color: null } })}>{g.type === "mesh" ? "Farben der Datei" : "Standard"}</Button>}
        </div>
      </div>
      {!o.magazine && !closed && (
        <div className="field">
          <span className="label" title="Der Körper bleibt stehen, nur sein Bezugspunkt wandert">
            Nullpunkt
          </span>
          <div className="buttons">
            <Button title="Mitte einer Ebene oder Mittelachse einer Bohrung" onClick={() => set({ pick: { use: "origin", id: o.id } })}>
              auf Fläche
            </Button>
            <Button onClick={() => originToBody(o, g, "bottom")}>unten mittig</Button>
            <Button onClick={() => originToBody(o, g, "center")}>mittig</Button>
            {g.type === "mesh" && <Button onClick={() => originToBody(o, g, "file")}>wie Datei</Button>}
          </div>
        </div>
      )}
      {g.type !== "rope" && (
        <Check value={o.collide} onChange={(collide) => patch({ collide })}>
          bei der Kollisionsprüfung beachten
        </Check>
      )}
      {assembly && (
        <Button onClick={() => run(api.split(o.id))} title="Aus jedem Teil der Baugruppe ein eigenes Objekt machen">
          In Einzelteile zerlegen
        </Button>
      )}
    </Section>
  );
}

function ColorInput({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const [color, setColor] = useState(value);
  useEffect(() => setColor(value), [value]);
  return (
    <input
      type="color"
      aria-label="Farbe"
      value={color}
      onChange={(e) => setColor(e.target.value)}
      onBlur={() => color !== value && onChange(color)}
    />
  );
}

// ------------------------------------------------------------------ axes

/** Range of the slider; without limits a usual one. */
function range(axis: Axis): [number, number] {
  const wide = axis.type === "rot" ? 180 : 500;
  return [axis.min ?? -wide, axis.max ?? wide];
}

function AxisSlider({ o, axis, label }: { o: Obj; axis: Axis; label?: string }) {
  const live = useMoving();
  const state = useState3D(o.id);
  const jog = useStore((s) => s.jog.get(o.id));
  const problem = useStore((s) => s.jogProblem);
  const [wanted, setWanted] = useState<number | null>(null); // while the slider is moved in the layout
  const linked = useStore((s) => s.status.ads.raw[o.id] !== undefined) && live;
  const value = live ? (state?.q ?? 0) : (wanted ?? jog ?? axis.value);
  const [min, max] = range(axis);
  const move = (q: number) => {
    if (live) send({ type: "axis", id: o.id, q });
    else {
      setWanted(q);
      jogAxis(o.id, q);
    }
  };
  const store = (q: number) => {
    if (live) send({ type: "axis", id: o.id, q });
    else if (q !== axis.value) run(api.patch(o.id, { axis: { value: q } }));
    else endJog();
  };
  const release = () => {
    if (wanted === null) return;
    setWanted(null);
    const { jogProblem, jog: reached } = get();
    store(jogProblem ? (reached.get(o.id) ?? axis.value) : wanted); // a closed kinematic stays where it still fits
  };
  return (
    <div className="slider">
      {label && <span className="label">{label}</span>}
      <input
        type="range"
        aria-label={`Stellung ${o.name}`}
        min={min}
        max={max}
        step={axis.type === "rot" ? 0.5 : (max - min) / 500 || 1}
        value={value}
        disabled={linked}
        onChange={(e) => move(Number(e.target.value))}
        onPointerUp={release}
        onKeyUp={release}
        onBlur={release}
      />
      {linked ? (
        <output>
          {format(value, 2)} {unitOf(axis)}
        </output>
      ) : (
        <NumberField value={value} digits={2} unit={unitOf(axis)} onChange={store} />
      )}
      {wanted !== null && problem && <p className="reading bad">{problem}</p>}
    </div>
  );
}

const useTemplateAxes = (o: Obj): Obj[] => {
  const byId = useStore((s) => s.byId);
  return (o.template?.ids ?? []).flatMap((id) => {
    const a = byId.get(id);
    return a?.axis && a.id !== o.id ? [a] : [];
  });
};

/** All axes of a robot at one place. */
function JogSection({ o }: { o: Obj }) {
  const axes = useTemplateAxes(o);
  const ids = useFlangeIds(o);
  useStore((s) => s.jog); // the flange follows the sliders
  useStore((s) => s.jogPoses);
  if (!axes.length) return null;
  const values = axes.map((a) => format(a.axis?.value ?? 0));
  const flange = ids && flangeInMcs(ids, layoutNow());
  return (
    <Section title="Achsen von Hand bewegen">
      <div className="axis-list">
        {axes.map((a) => a.axis && <AxisSlider key={a.id} o={a} axis={a.axis} label={a.name} />)}
      </div>
      {flange && <FlangeValues pose={flange} />}
      <div className="buttons">
        <Button
          icon="copy"
          title="Achswerte als Feld für das SPS-Programm in die Zwischenablage"
          onClick={() => copyText(`[${values.join(", ")}]`)}
        >
          Achswerte kopieren
        </Button>
        {flange && (
          <Button icon="copy" title="Lage des Flansches als ST_SimPose in die Zwischenablage" onClick={() => copyText(poseText(flange))}>
            Flanschlage kopieren
          </Button>
        )}
      </div>
    </Section>
  );
}

/** Numbers of the machine coordinates and of the flange, if TwinCAT has a transformation for this kinematic. */
function useFlangeIds(o: Obj): [mcs: number, flange: number] | null {
  const isKinematic = useTemplate(o)?.tc_type;
  const [mcs, flange] = [o.template?.ids[1], o.template?.ids.at(-1)];
  return isKinematic && mcs && flange ? [mcs, flange] : null;
}

/** The same values as the transformation of TwinCAT calculates for these axes. */
function flangeInMcs([mcs, flange]: [number, number], worlds: Map<number, Matrix4>): Pose | null {
  const [a, b] = [worlds.get(mcs), worlds.get(flange)];
  return a && b ? matrixToPose(a.clone().invert().multiply(b)) : null;
}

function FlangeValues({ pose: p }: { pose: Pose }) {
  return (
    <dl className="values" title="Lage des Flansches im Maschinenkoordinatensystem (MCS), zum Vergleich mit der Transformation in TwinCAT">
      <div>
        <dt>Flansch im MCS</dt>
        <dd>{triple(p.x, p.y, p.z)}</dd>
      </div>
      <div>
        <dt>U / V / W</dt>
        <dd>{triple(p.u, p.v, p.w)}</dd>
      </div>
    </dl>
  );
}

const triple = (...values: number[]) => values.map((c) => format(c, 2)).join(" / ");

function poseText(p: Pose): string {
  const fields = [...POSITION, ...ANGLES.map(([k]) => k)];
  return `(${fields.map((k) => `f${k.toUpperCase()} := ${format(p[k])}`).join(", ")})`; // ST_SimPose
}

/** Names that TwinCAT offers for a link. */
function useLinkNames(source: AxisLink["source"] | "none"): string[] {
  const online = useStore((s) => s.status.ads.online);
  return useLoaded(
    async () => {
      if (!online) return [];
      if (source === "nc") return (await api.axes()).map((a) => a.name);
      if (source === "plc") return (await api.symbols()).map((s) => s.name);
      return [];
    },
    [] as string[],
    [source, online],
  );
}

/** Names of the BOOL variables in the PLC. */
function useBools(): string[] {
  const online = useStore((s) => s.status.ads.online);
  return useLoaded(
    async () => (online ? await api.symbols() : []).filter((s) => s.type === "BOOL").map((s) => s.name),
    [] as string[],
    [online],
  );
}

interface EndProps {
  axis: Axis;
  labels: [min: string, max: string];
  examples: [min: string, max: string];
  onChange: (changes: Partial<Axis>) => void;
}

/** Variables that tell the PLC when the axis is at one of its ends, like limit switches. */
function EndFields({ axis, labels, examples, onChange }: EndProps) {
  const bools = useBools();
  return (["min", "max"] as const).map((end, k) => {
    const key = `at_${end}` as const;
    if (axis[end] === null && !axis[key]) return null; // there is no such end
    return (
      <TextField
        key={end}
        label={labels[k]}
        value={axis[key]}
        placeholder={`z. B. ${examples[k]}`}
        options={bools}
        title={`BOOL in der SPS, wie von einem Endschalter: TRUE ab 0,5 ${unitOf(axis)} vor diesem Ende`}
        onChange={(name) => onChange({ [key]: name })}
      />
    );
  });
}

const linkName = (a: Obj) => a.axis?.link?.name ?? "";

/** Where all axes of a robot get their positions from, at one place. */
function LinkSection({ o }: { o: Obj }) {
  const axes = useTemplateAxes(o);
  const { raw, errors } = useStore((s) => s.status.ads);
  const isGripper = o.template?.kind === "gripper";
  const [chosen, setChosen] = useState<AxisLink["source"]>(isGripper ? "plc" : "nc");
  const source = axes.find((a) => a.axis?.link)?.axis?.link?.source ?? chosen;
  const known = useLinkNames(source);
  const [first] = axes;
  if (!first) return null;
  const together = isGripper && axes.every((a) => linkName(a) === linkName(first));
  const rows: [string, Obj[]][] = together ? [["Finger", axes]] : axes.map((a) => [a.name, [a]]);
  const next = continued(linkName(first), axes.length, known);
  const patchLinks = (names: (string | undefined)[], of = axes) =>
    run(api.patchAll(Object.fromEntries(of.map((a, k) => [a.id, { axis: { link: names[k] ? { source, name: names[k] } : null } }]))));
  return (
    <Section title="Verknüpfung mit TwinCAT">
      <Segmented
        value={source}
        options={[
          ["nc", "NC-Achsen"],
          ["plc", "SPS-Variablen"],
        ]}
        onChange={(s) => {
          setChosen(s);
          if (s !== source && axes.some((a) => a.axis?.link)) patchLinks([]);
        }}
      />
      <div className="axis-list">
        {rows.map(([label, of]) => {
          const id = of[0]?.id ?? 0;
          const value = raw[id];
          return (
            <Fragment key={id}>
              <TextField
                label={label}
                value={linkName(of[0] ?? first)}
                placeholder={source === "nc" ? "Name der NC-Achse" : "z. B. MAIN.bGreiferZu"}
                options={known}
                onChange={(name) => patchLinks(of.map(() => name), of)}
              />
              <output title="Wert aus TwinCAT">{value !== undefined && format(value, 2)}</output>
              {errors[id] && <p className="reading bad">{errors[id]}</p>}
            </Fragment>
          );
        })}
      </div>
      {rows.length > 1 && next.length > 0 && axes.some((a, k) => linkName(a) !== next[k]) && (
        <Button title={next.slice(1).join(", ")} onClick={() => patchLinks(next)}>
          Übrige Achsen fortzählen
        </Button>
      )}
      {together && first.axis && (
        <EndFields
          axis={first.axis}
          labels={["Endlage offen in BOOL schreiben", "Endlage geschlossen in BOOL schreiben"]}
          examples={["GVL_IO.bGreiferIstOffen", "GVL_IO.bGreiferIstZu"]}
          onChange={(axis) => run(api.patch(first.id, { axis }))}
        />
      )}
      <p className="hint">Drehrichtung, Faktor und Versatz stehen in den Eigenschaften der einzelnen Achse.</p>
    </Section>
  );
}

const DIRECTIONS: [string, Vec3][] = [
  ["X", [1, 0, 0]],
  ["Y", [0, 1, 0]],
  ["Z", [0, 0, 1]],
];

function AxisSection({ o, axis, patch, isPart }: { o: Obj; axis: Axis; patch: Patch; isPart: boolean }) {
  const raw = useStore((s) => s.status.ads.raw[o.id]);
  const error = useStore((s) => s.status.ads.errors[o.id]);
  const source = axis.link?.source ?? "none";
  const names = useLinkNames(source);
  const [ends, setEnds] = useState(axis.at_min !== "" || axis.at_max !== ""); // whether they are shown
  const change = (changes: object) => patch({ axis: changes });
  const unit = unitOf(axis);
  const direction = DIRECTIONS.find(([, d]) => d.every((c, k) => Math.abs(c - (axis.dir[k] as number)) < 1e-6));
  return (
    <Section title="Achse" onRemove={isPart ? undefined : () => patch({ axis: null })}>
      {!isPart && (
        <>
          <Segmented
            value={axis.type}
            onChange={(type) => change({ type })}
            options={[
              ["rot", "Drehachse"],
              ["lin", "Linearachse"],
            ]}
          />
          <Segmented
            label="Richtung im Objekt"
            value={direction?.[0] ?? null}
            onChange={(name) => change({ dir: DIRECTIONS.find(([n]) => n === name)?.[1] })}
            options={DIRECTIONS.map(([n]) => [n, n])}
          />
          {!direction && <p className="hint">Richtung: {axis.dir.map((c) => format(c)).join(" / ")}</p>}
          <div className="buttons">
            <Button title="Nullpunkt und Richtung von einer Bohrung oder Welle übernehmen" onClick={() => set({ pick: { use: "axis", id: o.id } })}>
              aus Zylinderfläche
            </Button>
            <Button onClick={() => change({ dir: axis.dir.map((c) => -c + 0) })}>umkehren</Button>
          </div>
        </>
      )}
      <AxisSlider o={o} axis={axis} label="Stellung" />
      <Select
        label="Position kommt aus"
        value={source}
        options={[
          ["none", "Handbetrieb"],
          ["nc", "NC-Achse"],
          ["plc", "SPS-Variable"],
        ]}
        onChange={(s) => change({ link: s === "none" ? null : { source: s, name: "", actual: true } })}
      />
      {axis.link && (
        <>
          <TextField
            label={source === "nc" ? "Name der NC-Achse" : "Variable (Zahl oder BOOL)"}
            value={axis.link.name}
            placeholder={source === "nc" ? "z. B. Roboter A1" : "z. B. MAIN.bGreiferZu"}
            options={names}
            onChange={(name) => change({ link: { name } })}
          />
          {source === "nc" && (
            <Check value={axis.link.actual} onChange={(actual) => change({ link: { actual } })}>
              Istposition (sonst Sollposition)
            </Check>
          )}
          <div className="grid3">
            <NumberField label="Faktor" value={axis.scale} digits={6} step={0.1} title="Position = Faktor × Wert + Versatz" onChange={(scale) => change({ scale })} />
            <NumberField label="Versatz" unit={unit} value={axis.offset} onChange={(offset) => change({ offset })} />
            {source === "plc" && (
              <NumberField
                label="Tempo"
                unit={`${unit}/s`}
                min={0}
                value={axis.speed || null}
                placeholder="sofort"
                title="Für Zylinder an einem BOOL: so schnell fährt die Achse zum neuen Wert"
                onChange={(speed) => change({ speed })}
                onClear={() => change({ speed: 0 })}
              />
            )}
          </div>
          <p className={`reading ${error ? "bad" : ""}`}>
            {error ?? (raw === undefined ? "Noch kein Wert aus TwinCAT" : `Wert aus TwinCAT: ${format(raw)}`)}
          </p>
        </>
      )}
      <div className="grid3">
        <NumberField label="Minimum" unit={unit} value={axis.min} placeholder="keins" onChange={(min) => change({ min })} onClear={() => change({ min: null })} />
        <NumberField label="Maximum" unit={unit} value={axis.max} placeholder="keins" onChange={(max) => change({ max })} onClear={() => change({ max: null })} />
      </div>
      {(axis.min !== null || axis.max !== null || ends) && (
        <details open={ends} onToggle={(e) => setEnds(e.currentTarget.open)}>
          <summary>Endlagen an die SPS melden</summary>
          {ends && (
            <EndFields
              axis={axis}
              labels={["Endlage Minimum in BOOL schreiben", "Endlage Maximum in BOOL schreiben"]}
              examples={["GVL_IO.bEndlageMin", "GVL_IO.bEndlageMax"]}
              onChange={change}
            />
          )}
          {!axis.link && error && <p className="reading bad">{error}</p>}
        </details>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ sensor

/** Names of all part types: everything with a body that is no device. */
function usePartTypes(): string[] {
  const objects = useStore((s) => s.scene.objects);
  const parts = objects.filter((o) => o.geometry && !o.template && !o.axis && !o.magazine);
  return [...new Set(parts.map(partType))].sort();
}

function SensorSection({ o, patch }: { o: Obj; patch: Patch }) {
  const s = o.sensor as NonNullable<Obj["sensor"]>;
  const error = useStore((st) => st.status.ads.errors[o.id]);
  const types = usePartTypes();
  const bools = useBools();
  const change = (changes: object) => patch({ sensor: changes });
  return (
    <Section title="Sensor" onRemove={() => patch({ sensor: null })}>
      <Segmented
        value={s.type}
        onChange={(type) => change({ type })}
        options={[
          ["beam", "Strahl"],
          ["zone", "Bereich"],
        ]}
      />
      {s.type === "beam" ? (
        <NumberField label="Reichweite entlang X" unit="mm" min={1} value={s.length} onChange={(length) => change({ length })} />
      ) : (
        <div className="grid3">
          {["X", "Y", "Z"].map((label, k) => (
            <NumberField
              key={label}
              label={label}
              unit="mm"
              min={1}
              value={s.size[k] as number}
              onChange={(v) => change({ size: s.size.map((c, n) => (n === k ? v : c)) })}
            />
          ))}
        </div>
      )}
      <TypeList
        label="reagiert auf"
        all={s.removes ? "alle Teile aus Magazinen" : "alles"}
        value={s.types}
        types={types}
        onChange={(t) => change({ types: t })}
      />
      <Check
        value={s.removes}
        onChange={(removes) => change({ removes })}
        title="Das ganze Produkt verschwindet, seine Teile sind wieder frei für die Magazine. Andere Objekte, zum Beispiel ein Werkstückträger, bleiben stehen, solange ihr Typ nicht ausgewählt ist."
      >
        Teilesenke: erkannte Teile aus der Szene nehmen
      </Check>
      <TextField
        label="Zusätzlich in BOOL schreiben"
        value={s.symbol}
        placeholder="z. B. GVL_IO.bLichtschranke"
        options={bools}
        title="Ohne Eintrag steht der Zustand nur in GVL_Sim.aObj[n].bDetect"
        onChange={(symbol) => change({ symbol })}
      />
      {error && <p className="reading bad">{error}</p>}
      {s.symbol && (
        <Check value={s.invert} onChange={(invert) => change({ invert })}>
          invertiert (TRUE, solange frei)
        </Check>
      )}
    </Section>
  );
}

function TypeList(p: { label: string; all: string; value: string[]; types: string[]; onChange: (v: string[]) => void }) {
  const free = p.types.filter((t) => !p.value.includes(t));
  return (
    <div className="field">
      <span className="label">{p.label}</span>
      <div className="tags">
        {p.value.length === 0 && <span className="muted">{p.all}</span>}
        {p.value.map((t) => (
          <span className="tag" key={t}>
            {t}
            <Button look="quiet" icon="close" title={`${t} entfernen`} onClick={() => p.onChange(p.value.filter((x) => x !== t))} />
          </span>
        ))}
        {free.length > 0 && <Menu label="" icon="plus" title="Teil hinzufügen" items={free.map((t) => [t, () => p.onChange([...p.value, t])])} />}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ magazine

function MagazineSection({ o, patch }: { o: Obj; patch: Patch }) {
  const m = o.magazine as NonNullable<Obj["magazine"]>;
  const objects = useStore((s) => s.scene.objects);
  const change = (changes: object) => patch({ magazine: changes });
  const patterns = objects.filter((x) => x.geometry && x.stock_of === null && !x.template && !x.axis && x.id !== o.id);
  const places = m.nx * m.ny * m.nz;
  const count = (k: "nx" | "ny" | "nz", label: string) => (
    <NumberField label={label} value={m[k]} min={1} max={100} onChange={(v) => change({ [k]: Math.round(v) })} />
  );
  const distance = (k: "dx" | "dy" | "dz", label: string) => (
    <NumberField label={label} unit="mm" value={m[k]} onChange={(v) => change({ [k]: v })} />
  );
  return (
    <Section title="Magazin" onRemove={() => patch({ magazine: null })} hint="Der erste Platz liegt im Nullpunkt des Objekts.">
      <div className="grid3">
        {count("nx", "Anzahl X")}
        {count("ny", "Anzahl Y")}
        {count("nz", "Lagen Z")}
        {distance("dx", "Abstand X")}
        {distance("dy", "Abstand Y")}
        {distance("dz", "Abstand Z")}
      </div>
      <Select
        label={m.geometry ? `Teil: ${m.part_type}` : "Teil"}
        value={WORLD}
        title="Aussehen, Teiletyp und Montageprüfung werden von diesem Objekt kopiert"
        options={[[WORLD, m.geometry ? "von anderem Objekt übernehmen …" : "von Objekt übernehmen …"], ...patterns.map((x): [number, string] => [x.id, `${x.name} (${x.id})`])]}
        onChange={(id) => {
          const x = objects.find((y) => y.id === id);
          if (x) change({ geometry: x.geometry, part_type: partType(x), mount: x.mount, pool: Math.max(m.pool, places) });
        }}
      />
      {m.geometry && (
        <>
          <NumberField
            label="Teile insgesamt"
            value={m.pool}
            min={1}
            max={500}
            title="So viele nummerierte Teile gibt es. Verbrauchte Teile kommen erst zurück, wenn eine Senke oder die SPS sie aus der Szene nimmt."
            onChange={(v) => change({ pool: Math.round(v) })}
          />
          {m.pool < places && <p className="hint">Es gibt weniger Teile als Plätze ({places}).</p>}
          <details>
            <summary>Lage des Teils auf seinem Platz</summary>
            <PoseFields pose={m.part_pose} onChange={(changes) => change({ part_pose: changes })} />
          </details>
          <Check value={m.auto} onChange={(auto) => change({ auto })}>
            automatisch nachfüllen, wenn es leer ist
          </Check>
          {m.auto && <NumberField label="Wartezeit" unit="s" min={0} step={0.1} value={m.delay} onChange={(delay) => change({ delay })} />}
        </>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ mount

function MountSection({ o, mount, patch }: { o: Obj; mount: Mount; patch: Patch }) {
  const objects = useStore((s) => s.scene.objects);
  const types = usePartTypes().filter((t) => t !== partType(o));
  const change = (changes: object) => patch({ mount: changes });
  const target = objects.find((x) => partType(x) === mount.to && x.id !== o.id);
  return (
    <Section title="Montageprüfung" onRemove={() => patch({ mount: null })} hint="Prüft, ob das Teil im fertigen Produkt richtig sitzt.">
      <Select
        label="gehört an"
        value={mount.to}
        options={[["", "bitte wählen …"], ...types.map((t): [string, string] => [t, t])]}
        onChange={(to) => change({ to })}
      />
      {mount.to && (
        <>
          <PoseFields pose={mount.pose} onChange={(changes) => change({ pose: changes })} />
          <Button
            disabled={!target}
            title="Die Teile zuerst so zusammenstellen, wie sie im Produkt sitzen"
            onClick={() => {
              const worlds = layoutWorlds(objects);
              const [a, b] = [target && worlds.get(target.id), worlds.get(o.id)];
              if (a && b) change({ pose: matrixToPose(a.clone().invert().multiply(b)) });
            }}
          >
            Jetzige Lage als Soll übernehmen
          </Button>
          <div className="grid3">
            <NumberField label="Toleranz" unit="mm" min={0.001} step={0.1} value={mount.tol_mm} onChange={(tol_mm) => change({ tol_mm })} />
            <NumberField label="Toleranz" unit="°" min={0.001} step={0.1} value={mount.tol_deg} onChange={(tol_deg) => change({ tol_deg })} />
          </div>
        </>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------ PLC

function PlcSection({ o, patch }: { o: Obj; patch: Patch }) {
  const references = useObjects("Welt", new Set([o.id]));
  return (
    <Section title="In der SPS">
      <p className="reading">GVL_Sim.aObj[{o.id}]</p>
      <Select
        label="Lage (stPose) bezogen auf"
        value={o.ref}
        options={references}
        title="Zum Beispiel das MCS des Roboters: dann stehen die Koordinaten direkt so da, wie die Transformation sie braucht"
        onChange={(ref) => patch({ ref })}
      />
      <TextField
        label="Teiletyp"
        value={o.ptype}
        placeholder={o.name}
        title="Gleiche Teile haben denselben Typ. Sensoren und Montageprüfung arbeiten damit."
        onChange={(ptype) => patch({ ptype })}
      />
    </Section>
  );
}

// ------------------------------------------------------------------ live mode

const matrixOf = (s: State) => new Matrix4().compose(s.pos, s.quat, new Vector3(1, 1, 1));

/** The same pose as in stPose in the PLC. */
function poseTo(reference: number, s: State): Pose {
  const r = shownMotion().states.get(reference);
  return matrixToPose(r ? matrixOf(r).invert().multiply(matrixOf(s)) : matrixOf(s));
}

/** Pose of the flange of a robot at the moment, null for other objects. */
function flangeNow(ids: [number, number] | null): Pose | null {
  const states = shownMotion().states;
  const worlds = new Map((ids ?? []).flatMap((id): [number, Matrix4][] => {
    const s = states.get(id);
    return s ? [[id, matrixOf(s)]] : [];
  }));
  return ids && flangeInMcs(ids, worlds);
}

function LiveValues({ o }: { o: Obj }) {
  const s = useState3D(o.id);
  const byId = useStore((st) => st.byId);
  const live = useStore((st) => st.status.live && !st.playback); // a recording cannot be changed
  const hasPlc = useStore((st) => st.status.plc);
  const targets = useObjects("nichts (loslassen)", new Set([o.id]));
  const axes = useTemplateAxes(o);
  const flange = flangeNow(useFlangeIds(o));
  if (!s) return null;
  const name = (id: number) => (id === WORLD ? "Welt" : `${byId.get(id)?.name ?? "?"} (${id})`);
  const has = (flag: number) => (s.flags & flag) !== 0;
  const p = poseTo(o.ref, s);
  const lines: [string, ReactNode][] = [
    ["X / Y / Z", triple(p.x, p.y, p.z)],
    ["U / V / W", triple(p.u, p.v, p.w)],
  ];
  if (o.ref !== WORLD) lines.push(["bezogen auf", name(o.ref)]);
  if (!has(EXISTS)) lines.push(["Zustand", "nicht in der Szene"]);
  lines.push([has(ATTACHED) ? "AttachedTo" : "steht auf", name(s.parent)]);
  if (s.error) lines.push(["Fehler", <b className="bad">{ERRORS[s.error] ?? s.error}</b>]);
  if (o.sensor) lines.push(["erkennt", has(DETECT) ? name(s.found) : "nichts"]);
  if (o.magazine) lines.push(["nächstes Teil", s.found ? name(s.found) : "leer"], ["Teile übrig", s.count]);
  else if (s.count) lines.push(["Teile daran", s.count]);
  if (o.mount && has(ATTACHED)) {
    const text = `${format(s.dev, 3)} mm Abweichung`;
    lines.push(["Montage", <b className={has(MOUNT_OK) ? "good" : "bad"}>{has(MOUNT_OK) ? `in Ordnung, ${text}` : text}</b>]);
  }
  if (has(COLLISION)) lines.push(["Kollision", <b className="bad">ja</b>]);
  return (
    <div className="content">
      {o.camera && live && <Preview o={o} />}
      <dl className="values">
        {lines.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {live && o.axis && <AxisSlider o={o} axis={o.axis} label="Stellung" />}
      {live && (
        <div className="axis-list">
          {axes.map((a) => a.axis && <AxisSlider key={a.id} o={a} axis={a.axis} label={a.name} />)}
        </div>
      )}
      {flange && <FlangeValues pose={flange} />}
      {live && !hasPlc && !o.sensor && !o.magazine && (
        <Select
          label="Von Hand anhängen an"
          title="Zum Ausprobieren ohne SPS"
          value={has(ATTACHED) ? s.parent : WORLD}
          options={targets}
          onChange={(to) => send({ type: "attach", id: o.id, to: to || null })}
        />
      )}
    </div>
  );
}

// ------------------------------------------------------------------ project

function SceneSettings() {
  const scene = useStore((s) => s.scene);
  const moving = useMoving();
  const patch = (changes: object) => run(api.patchScene(changes));
  return (
    <aside className="inspector" aria-label="Eigenschaften">
      <p className="hint content">
        {moving ? "Ein Objekt anklicken, um seine Werte zu sehen." : "Ein Objekt anklicken, um es zu bearbeiten."}
      </p>
      {!moving && (
        <>
          <Section title="Kollisionsprüfung">
            <Check value={scene.collision} onChange={(collision) => patch({ collision })}>
              im Live-Betrieb prüfen
            </Check>
            {scene.collision_ignore.map(([a, b], k) => (
              <span className="tag" key={`${a} ${b}`}>
                {a} und {b} dürfen sich berühren
                <Button
                  look="quiet"
                  icon="close"
                  title="Ausnahme entfernen"
                  onClick={() => patch({ collision_ignore: scene.collision_ignore.filter((_, n) => n !== k) })}
                />
              </span>
            ))}
          </Section>
          <Section title="SPS-Programm">
            <p className="hint">Die Nummern aller Objekte als Aufzählung für das TwinCAT-Projekt, zum Beispiel E_SimObj.Roboter.</p>
            <a className="button" href="/api/plc/E_SimObj.TcDUT" download>
              <Icon name="download" />
              E_SimObj.TcDUT
            </a>
          </Section>
        </>
      )}
    </aside>
  );
}
