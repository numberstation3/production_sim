import type { Params, Template, TemplateParam } from "../types";
import { Check, NumberField } from "./fields";

export const defaults = (t: Template): Params => Object.fromEntries(t.params.map((p) => [p.name, p.default]));

interface Props {
  template: Template;
  values: Params;
  onChange: (values: Params) => void;
}

/** Input fields for the dimensions of a template, made from its description. */
export function ParamForm({ template, values, onChange }: Props) {
  const fields = (params: TemplateParam[]) => (
    <div className="params">
      {params.map((p) => (
        <Param key={p.name} p={p} value={values[p.name] ?? p.default} onChange={(v) => onChange({ ...values, [p.name]: v })} />
      ))}
    </div>
  );
  if (!template.tc_type) return fields(template.params);
  return (
    <>
      <h3>Maße wie in TwinCAT</h3>
      {fields(template.params.filter((p) => !p.extra))}
      <h3>Nur im Simulator</h3>
      {fields(template.params.filter((p) => p.extra))}
    </>
  );
}

function Param({ p, value, onChange }: { p: TemplateParam; value: number | boolean; onChange: (v: number | boolean) => void }) {
  if (typeof value === "boolean") {
    return (
      <Check value={value} onChange={onChange} title={p.hint}>
        {p.title}
        {p.hint && <small>{p.hint}</small>}
      </Check>
    );
  }
  // many names in TwinCAT already contain the letter from the sketch
  const step = p.step ?? (p.type === "integer" ? 1 : 0);
  const symbol = p.symbol && !p.title.split(" ").includes(p.symbol) && <b>{p.symbol} </b>;
  return (
    <div className="param">
      <NumberField
        label={
          <>
            {symbol}
            {p.title}
          </>
        }
        unit={p.unit}
        value={value}
        title={p.hint}
        min={p.min ?? undefined}
        max={p.max ?? undefined}
        step={p.step ?? undefined}
        onChange={(v) => onChange(step ? Math.round(v / step) * step : v)}
      />
      {p.hint && <small>{p.hint}</small>}
    </div>
  );
}
