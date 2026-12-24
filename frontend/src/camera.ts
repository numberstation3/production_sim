// Conversions between the data sheet of a camera and its camera matrix

import { round } from "./math";
import type { Camera } from "./types";

export const LARGEST_RTSP = 2040; // px, larger pictures need a receiver that knows an extension

const DEG = 180 / Math.PI;
const BLOCK = 8; // px, sizes are multiples of it

/** Focal length in mm. */
export const focal = (c: Camera) => (c.fx * c.pixel) / 1000;

const scaled = (c: Camera, factor: number) => ({ fx: round(c.fx * factor, 3), fy: round(c.fy * factor, 3) });

/** Another lens. */
export const withFocal = (c: Camera, mm: number): Partial<Camera> => scaled(c, mm / focal(c));

/** Another sensor behind the same lens. */
export const withPixel = (c: Camera, pixel: number): Partial<Camera> => ({ pixel, ...scaled(c, c.pixel / pixel) });

/** Another size of the picture, the principal point keeps its distance from the middle. */
export function withSize(c: Camera, side: "width" | "height", size: number): Partial<Camera> {
  const px = Math.round(size / BLOCK) * BLOCK;
  const shift = (px - c[side]) / 2;
  return side === "width" ? { width: px, cx: c.cx + shift } : { height: px, cy: c.cy + shift };
}

/** Borders of the picture at a distance in mm, without the distortion. */
export function field(c: Camera, distance = c.distance): { x: [number, number]; y: [number, number] } {
  const at = (pixel: number, middle: number, f: number) => ((pixel - middle) / f) * distance;
  return {
    x: [at(-0.5, c.cx, c.fx), at(c.width - 0.5, c.cx, c.fx)],
    y: [at(-0.5, c.cy, c.fy), at(c.height - 0.5, c.cy, c.fy)],
  };
}

/** What it sees at the working distance: size and one pixel in mm, horizontal angle in degrees. */
export function view(c: Camera): { width: number; height: number; pixel: number; angle: number } {
  const { x, y } = field(c);
  const angle = (Math.atan2(x[1], c.distance) - Math.atan2(x[0], c.distance)) * DEG;
  return { width: x[1] - x[0], height: y[1] - y[0], pixel: c.distance / c.fx, angle };
}

/** Where the camera can be reached: on the same computer as this page. */
export const address = (c: Camera, scheme: "http" | "rtsp") => `${scheme}://${location.hostname}:${c.port}/`;
