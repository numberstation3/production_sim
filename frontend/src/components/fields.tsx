import { type ReactNode, useId, useRef, useState } from "react";
import { calculate } from "../calculate";
import { toast } from "../store";
import { Icon, type IconName } from "./icons";

export const format = (value: number, digits = 3) => {
  const text = value.toFixed(digits).replace(/\.?0+$/, "");
  return text === "-0" ? "0" : text;
};

export function copyText(text: string): void {
  navigator.clipboard.writeText(text).then(
    () => toast(`Kopiert: ${text}`),
    () => toast(text), // no access to the clipboard, at least show it
  );
}

interface NumberProps {
  value: number | null;
  onChange: (value: number) => void;
  onClear?: () => void; // the field may be empty
  label?: ReactNode;
  unit?: string;
  title?: string;
  min?: number;
  max?: number;
  step?: number;
  digits?: number;
  placeholder?: string;
}

/** Number with a unit. Takes small calculations like 120+35/2; arrow keys change the value. */
export function NumberField(p: NumberProps) {
  const [text, setText] = useState<string | null>(null);
  const id = useId();
  const shown = text ?? (p.value === null ? "" : format(p.value, p.digits));
  const limit = (v: number) => Math.min(Math.max(v, p.min ?? Number.NEGATIVE_INFINITY), p.max ?? Number.POSITIVE_INFINITY);
  const commit = () => {
    if (text === null) return;
    setText(null);
    if (!text.trim()) p.onClear?.();
    else {
      const v = calculate(text);
      if (v !== null && limit(v) !== p.value) p.onChange(limit(v));
    }
  };
  return (
    <div className="field" title={p.title}>
      {p.label !== undefined && <label htmlFor={id}>{p.label}</label>}
      <div className="number">
        <input
          id={id}
          value={shown}
          inputMode="decimal"
          placeholder={p.placeholder}
          className={text !== null && text.trim() && calculate(text) === null ? "invalid" : ""}
          onChange={(e) => setText(e.target.value)}
          onFocus={(e) => e.target.select()}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            else if (e.key === "Escape") setText(null);
            else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
              e.preventDefault();
              const size = (p.step ?? 1) * (e.shiftKey ? 10 : e.altKey ? 0.1 : 1);
              const from = (text === null ? p.value : calculate(text)) ?? 0;
              setText(null);
              p.onChange(limit(Number((from + (e.key === "ArrowUp" ? size : -size)).toFixed(6))));
            }
          }}
        />
        {p.unit && <span className="unit">{p.unit}</span>}
      </div>
    </div>
  );
}

interface TextProps {
  value: string;
  onChange: (value: string) => void;
  label?: ReactNode;
  placeholder?: string;
  options?: string[]; // suggestions
  title?: string;
}

export function TextField(p: TextProps) {
  const [text, setText] = useState<string | null>(null);
  const id = useId();
  const commit = (value = text) => {
    setText(null);
    if (value !== null && value.trim() !== p.value) p.onChange(value.trim());
  };
  return (
    <div className="field" title={p.title}>
      {p.label !== undefined && <label htmlFor={id}>{p.label}</label>}
      <input
        id={id}
        value={text ?? p.value}
        placeholder={p.placeholder}
        list={p.options ? `${id}-list` : undefined}
        spellCheck={false}
        onChange={(e) => {
          setText(e.target.value);
          if (p.options?.includes(e.target.value)) commit(e.target.value); // taken from the list
        }}
        onBlur={() => commit()}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit();
          else if (e.key === "Escape") setText(null);
        }}
      />
      {p.options && (
        <datalist id={`${id}-list`}>
          {p.options.map((o) => (
            <option key={o} value={o} />
          ))}
        </datalist>
      )}
    </div>
  );
}

interface SelectProps<T extends string | number> {
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
  label?: ReactNode;
  title?: string;
}

export function Select<T extends string | number>(p: SelectProps<T>) {
  const id = useId();
  return (
    <div className="field" title={p.title}>
      {p.label !== undefined && <label htmlFor={id}>{p.label}</label>}
      <select
        id={id}
        value={p.value}
        onChange={(e) => {
          const option = p.options[e.target.selectedIndex];
          if (option) p.onChange(option[0]);
        }}
      >
        {p.options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}

interface CheckProps {
  value: boolean;
  onChange: (value: boolean) => void;
  children: ReactNode;
  title?: string;
}

export function Check(p: CheckProps) {
  return (
    <label className="check" title={p.title}>
      <input type="checkbox" checked={p.value} onChange={(e) => p.onChange(e.target.checked)} />
      <span>{p.children}</span>
    </label>
  );
}

interface SegmentedProps<T extends string> {
  value: T | null;
  options: [T, ReactNode, string?][]; // value, text, tooltip
  onChange: (value: T) => void;
  label?: string;
}

export function Segmented<T extends string>(p: SegmentedProps<T>) {
  return (
    <div className="field">
      {p.label && <span className="label">{p.label}</span>}
      <div className="segmented" role="group" aria-label={p.label}>
        {p.options.map(([value, text, title]) => (
          <button
            key={value}
            type="button"
            title={title}
            aria-pressed={value === p.value}
            onClick={() => p.onChange(value)}
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

interface ButtonProps {
  onClick: () => void;
  children?: ReactNode;
  icon?: IconName;
  title?: string;
  look?: "primary" | "danger" | "quiet";
  disabled?: boolean;
  pressed?: boolean;
}

export function Button(p: ButtonProps) {
  return (
    <button
      type="button"
      className={`button ${p.look ?? ""} ${p.children ? "" : "square"}`}
      onClick={p.onClick}
      title={p.title}
      aria-label={p.children ? undefined : p.title}
      disabled={p.disabled}
      aria-pressed={p.pressed}
    >
      {p.icon && <Icon name={p.icon} />}
      {p.children}
    </button>
  );
}

/** Button that asks for a file. */
export function FileButton({
  accept,
  onFile,
  ...look
}: Omit<ButtonProps, "onClick"> & { accept: string; onFile: (file: File) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button {...look} onClick={() => ref.current?.click()} />
      <input
        ref={ref}
        type="file"
        accept={accept}
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same file can be chosen again
          if (file) onFile(file);
        }}
      />
    </>
  );
}

interface SectionProps {
  title: string;
  children: ReactNode;
  onRemove?: () => void;
  hint?: string;
  closed?: boolean; // at first
}

/** Part of the inspector that can be closed; the state is kept by title. */
const isOpen = new Map<string, boolean>();

export function Section(p: SectionProps) {
  const [open, setOpen] = useState(isOpen.get(p.title) ?? !p.closed);
  return (
    <section className={`section ${open ? "open" : ""}`}>
      <header>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => {
            isOpen.set(p.title, !open);
            setOpen(!open);
          }}
        >
          <Icon name="chevron" size={12} />
          {p.title}
        </button>
        {p.onRemove && <Button look="quiet" icon="close" title={`${p.title} entfernen`} onClick={p.onRemove} />}
      </header>
      {open && (
        <div className="content">
          {p.hint && <p className="hint">{p.hint}</p>}
          {p.children}
        </div>
      )}
    </section>
  );
}

/** Button with a list of choices. */
export function Menu(p: { label: ReactNode; icon?: IconName; items: [string, () => void][]; title?: string }) {
  const ref = useRef<HTMLDetailsElement>(null);
  return (
    <details
      className="menu"
      ref={ref}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
      }}
    >
      <summary className="button" title={p.title}>
        {p.icon && <Icon name={p.icon} />}
        {p.label}
      </summary>
      <div className="items">
        {p.items.map(([text, action]) => (
          <button
            key={text}
            type="button"
            onClick={() => {
              if (ref.current) ref.current.open = false;
              action();
            }}
          >
            {text}
          </button>
        ))}
      </div>
    </details>
  );
}
