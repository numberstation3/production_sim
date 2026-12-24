/**
 * Names for a row of axes: the number in the first one is counted up.
 * With several numbers the one counts that leads to known names, else the last one.
 * Empty if there is no number.
 */
export function continued(first: string, count: number, known: string[] = []): string[] {
  const rows = [...first.matchAll(/\d+/g)].reverse().map(({ 0: number, index }) =>
    Array.from({ length: count }, (_, k) => {
      const next = String(Number(number) + k).padStart(number.length, "0");
      return first.slice(0, index) + next + first.slice(index + number.length);
    }),
  );
  return rows.find((names) => names.every((n) => known.includes(n))) ?? rows[0] ?? [];
}
