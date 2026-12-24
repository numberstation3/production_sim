import type { Sketch } from "./types";

const BODY = ["base", "arm", "rod", "rope", "plate"];
const EDGE = 8; // room for the thickness of the lines

/** Only the kinematic itself without dimensions and names, for a small picture that is cut to its size. */
export function outline(sketch: Sketch): { box: string; paths: Sketch["paths"] } {
  const paths = sketch.paths.filter((p) => BODY.includes(p.look));
  const points = paths.flatMap((p) => p.d.slice(1).split("L").map((xy) => xy.split(" ").map(Number)));
  if (!points.length) return { box: `0 0 ${sketch.width} ${sketch.height}`, paths };
  const side = (k: number) => points.map((p) => p[k] as number);
  const [x, y] = [Math.min(...side(0)) - EDGE, Math.min(...side(1)) - EDGE];
  const [width, height] = [Math.max(...side(0)) + EDGE - x, Math.max(...side(1)) + EDGE - y];
  return { box: [x, y, width, height].map((v) => Number(v.toFixed(1))).join(" "), paths };
}
