import { expect, test } from "vitest";
import { outline } from "./outline";
import type { Sketch } from "./types";

const sketch: Sketch = {
  width: 360,
  height: 250,
  size: [100, 100],
  paths: [
    { look: "base", d: "M100.0 50.0L200.0 50.0" },
    { look: "arm", d: "M150.0 50.0L150.0 120.0L170.0 180.0" },
    { look: "measure", d: "M20.0 50.0L20.0 240.0" },
    { look: "x", d: "M150.0 50.0L300.0 50.0" },
  ],
  dots: [[150, 50]],
  texts: [{ look: "measure", text: "L1", x: 10, y: 100 }],
};

test("small picture shows only the kinematic and is cut to its size", () => {
  const { box, paths } = outline(sketch);
  expect(paths.map((p) => p.look)).toEqual(["base", "arm"]);
  expect(box).toBe("92 42 116 146");
});

test("small picture without lines keeps the size of the sketch", () => {
  expect(outline({ ...sketch, paths: [] }).box).toBe("0 0 360 250");
});
