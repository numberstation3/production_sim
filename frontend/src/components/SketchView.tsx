import { useEffect, useState } from "react";
import { api } from "../api";
import { outline } from "../outline";
import type { Params, Sketch, Template } from "../types";
import { defaults } from "./ParamForm";

/** Line drawing with dimensions, axes and machine coordinates. */
export function SketchView({ sketch, title }: { sketch: Sketch; title: string }) {
  const { width, height, paths, dots, texts } = sketch;
  return (
    <svg className="sketch" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Skizze: ${title}`}>
      {paths.map((p, k) => (
        <path key={`${k} ${p.look}`} className={p.look} d={p.d} />
      ))}
      {dots.map(([x, y], k) => (
        <circle key={`${k} dot`} cx={x} cy={y} r={3} />
      ))}
      {texts.map((t, k) => (
        <text key={`${k} ${t.text}`} className={t.look} x={t.x} y={t.y}>
          {t.text}
        </text>
      ))}
    </svg>
  );
}

/** Small picture for the gallery. */
export function Thumbnail({ sketch }: { sketch: Sketch }) {
  const { box, paths } = outline(sketch);
  return (
    <svg className="sketch small" viewBox={box} aria-hidden="true">
      {paths.map((p, k) => (
        <path key={`${k} ${p.look}`} className={p.look} d={p.d} />
      ))}
    </svg>
  );
}

const isDefault = (t: Template, values: Params) =>
  Object.entries(defaults(t)).every(([name, value]) => (values[name] ?? value) === value);

/** Drawing for these dimensions, or the reason why they do not fit together. */
export function useSketch(template: Template, values: Params): [sketch: Sketch | null, problem: string] {
  const [shown, setShown] = useState<[Sketch | null, string]>([isDefault(template, values) ? template.sketch : null, ""]);
  const key = JSON.stringify(values);
  // biome-ignore lint: the key stands for the values
  useEffect(() => {
    if (!template.sketch) return;
    let valid = true;
    const timer = setTimeout(() => {
      api.sketch(template.kind, values).then(
        (sketch) => valid && setShown([sketch, ""]),
        (e: Error) => valid && setShown(([last]) => [last, e.message]),
      );
    }, 120);
    return () => {
      valid = false;
      clearTimeout(timer);
    };
  }, [template, key]);
  return shown;
}

/** What the kinematic is called in TwinCAT and what its manual leaves open. */
export function TypeInfo({ template }: { template: Template }) {
  return (
    <>
      <dl className="values">
        <div>
          <dt>in TwinCAT</dt>
          <dd>{template.tc_type}</dd>
        </div>
        <div>
          <dt>Produkt</dt>
          <dd>{template.tc_function}</dd>
        </div>
      </dl>
      {template.note && (
        <p className="reading">
          <strong>Annahme, bitte mit TwinCAT vergleichen:</strong> {template.note}
        </p>
      )}
    </>
  );
}
