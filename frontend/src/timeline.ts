// Calculations for the cycle time diagram, all times in seconds since the start of the recording

import type { Span } from "./types";

export type Range = [number, number];

const STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1800, 3600];

/** Round times for the axis, about one for every 80 pixels. */
export function ticks([from, to]: Range, width: number): number[] {
  if (width <= 0) return [];
  const rough = ((to - from) * 80) / width;
  const step = STEPS.find((s) => s >= rough) ?? 3600;
  const result: number[] = [];
  for (let k = Math.ceil(from / step - 1e-9); k * step <= to + 1e-9; k++) result.push(Number((k * step).toFixed(2)));
  return result;
}

/** Complete cycles: from one start signal to the next one. */
export function cyclesOf(starts: number[]): Range[] {
  return starts.slice(1).map((end, k) => [starts[k] as number, end]);
}

export const inRange = (spans: Span[], [from, to]: Range): Span[] => spans.filter(([a, b]) => b >= from && a <= to);

/** Total time of the spans inside the range. */
export function timeIn(spans: Span[], [from, to]: Range): number {
  return spans.reduce((sum, [a, b]) => sum + Math.max(Math.min(b, to) - Math.max(a, from), 0), 0);
}

/** Zoom around a point in time; the range stays inside the recording. */
export function zoomed([from, to]: Range, factor: number, center: number, duration: number): Range {
  const size = Math.min(Math.max((to - from) * factor, 0.1), duration);
  const start = center - ((center - from) / (to - from)) * size;
  return moved([start, start + size], 0, duration);
}

export function moved([from, to]: Range, by: number, duration: number): Range {
  const size = to - from;
  const start = Math.min(Math.max(from + by, 0), Math.max(duration - size, 0));
  return [start, start + size];
}

/** Events that would overlap in the diagram become one mark. */
export function clusters<T>(events: T[], position: (e: T) => number, distance: number): { x: number; events: T[] }[] {
  const result: { x: number; events: T[] }[] = [];
  for (const e of events) {
    const x = position(e);
    const last = result.at(-1);
    if (last && x - last.x < distance) last.events.push(e);
    else result.push({ x, events: [e] });
  }
  return result;
}

export const seconds = (t: number) => `${t.toFixed(2)} s`;
export const percent = (part: number) => `${Math.round(part * 100)} %`;
