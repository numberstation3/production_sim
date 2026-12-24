import { expect, test } from "vitest";
import { field, focal, view, withFocal, withPixel, withSize } from "./camera";
import type { Camera } from "./types";

const camera: Camera = {
  width: 1440,
  height: 1080,
  pixel: 3.45,
  fx: 2318.841,
  fy: 2318.841,
  cx: 719.5,
  cy: 539.5,
  distortion: [0, 0, 0, 0, 0],
  mono: false,
  fps: 20,
  exposure: 1,
  light: 0,
  noise: 0,
  distance: 500,
  port: 8101,
};

test("focal length from the data sheet and back", () => {
  expect(focal(camera)).toBeCloseTo(8, 4);
  const other = { ...camera, ...withFocal(camera, 16) };
  expect(other.fx).toBeCloseTo(16000 / 3.45, 1);
  expect(focal({ ...other, ...withPixel(other, 2.4) })).toBeCloseTo(16, 4);
  // pixels that are not square stay like that
  const flat = { ...camera, fy: 2300 };
  expect((withFocal(flat, 16).fy as number) / (withFocal(flat, 16).fx as number)).toBeCloseTo(2300 / 2318.841, 6);
});

test("the principal point stays in the middle", () => {
  expect(withSize(camera, "width", 2450)).toEqual({ width: 2448, cx: 1223.5 });
  expect(withSize({ ...camera, cy: 529.5 }, "height", 2048)).toEqual({ height: 2048, cy: 1013.5 });
});

test("what the camera sees", () => {
  const seen = view(camera);
  expect(seen.width).toBeCloseTo((1440 * 3.45 * 500) / 8000, 2);
  expect(seen.height).toBeCloseTo((1080 * 3.45 * 500) / 8000, 2);
  expect(seen.pixel).toBeCloseTo(0.2156, 4);
  expect(seen.angle).toBeCloseTo(34.5, 2);
  const { x, y } = field({ ...camera, cx: 0 }, 1000);
  expect(x[0]).toBeCloseTo(-0.2156, 4);
  expect(y[0]).toBeCloseTo(-y[1], 6);
});
