import { Matrix4, Vector3 } from "three";
import { describe, expect, test } from "vitest";
import { axisMatrix, frameOnSurface, layoutWorlds, matrixToPose, poseFor, poseToMatrix, subtree, ZERO } from "./math";
import type { Axis, Obj, Pose } from "./types";

const close = (a: Matrix4, b: Matrix4) =>
  a.elements.forEach((value, k) => expect(value).toBeCloseTo(b.elements[k] as number, 6));

const axis = (type: "rot" | "lin", value: number): Axis => ({
  type,
  dir: [0, 0, 1],
  scale: 1,
  offset: 0,
  min: null,
  max: null,
  at_min: "",
  at_max: "",
  speed: 0,
  value,
  link: null,
});

const obj = (id: number, parent: number, pose: Partial<Pose>, a: Axis | null = null) =>
  ({ id, name: `O${id}`, parent, pose: { ...ZERO, ...pose }, axis: a }) as Obj;

describe("pose", () => {
  test("rotation is Rz(U) * Ry(V) * Rx(W)", () => {
    const rad = Math.PI / 180;
    const expected = new Matrix4()
      .makeRotationZ(30 * rad)
      .multiply(new Matrix4().makeRotationY(40 * rad))
      .multiply(new Matrix4().makeRotationX(50 * rad))
      .setPosition(1, 2, 3);
    close(poseToMatrix({ x: 1, y: 2, z: 3, u: 30, v: 40, w: 50 }), expected);
  });

  test.each([
    { x: 1, y: -2, z: 3, u: 170, v: -80, w: -170 },
    { x: 0, y: 0, z: 0, u: 0, v: 90, w: 20 },
    { x: 0, y: 0, z: 0, u: 0, v: -90, w: -35 },
  ])("round trip %o", (pose) => {
    const back = matrixToPose(poseToMatrix(pose));
    for (const k of ["x", "y", "z", "u", "v", "w"] as const) expect(back[k]).toBeCloseTo(pose[k], 5);
  });
});

describe("layout", () => {
  const objects = [
    obj(3, 2, { x: 10 }),
    obj(1, 0, { x: 100 }, axis("lin", 5)),
    obj(2, 1, { y: 50 }, axis("rot", 90)),
  ];

  test("axes move everything behind them, in any order of the objects", () => {
    const m = layoutWorlds(objects).get(3) as Matrix4;
    expect(new Vector3().setFromMatrixPosition(m).toArray().map((v) => Math.round(v))).toEqual([100, 60, 5]);
  });

  test("pose for a wanted place, with an axis that is not at zero", () => {
    const worlds = layoutWorlds(objects);
    const place = poseToMatrix({ x: 7, y: 8, z: 9, u: 10, v: 20, w: 30 });
    const pose = poseFor(objects[2] as Obj, place, worlds.get(1), 90);
    close(layoutWorlds(objects, new Map([[2, pose]])).get(2) as Matrix4, place);
  });

  test("subtree", () => {
    expect([...subtree(objects, 1)].sort()).toEqual([1, 2, 3]);
    expect([...subtree(objects, 3)]).toEqual([3]);
  });
});

test("frame on a surface has Z along the normal and keeps X", () => {
  const m = frameOnSurface(new Vector3(1, 2, 3), new Vector3(0, -2, 0), new Matrix4());
  const [x, y, z] = [new Vector3(), new Vector3(), new Vector3()];
  m.extractBasis(x, y, z);
  expect(z.toArray().map((v) => v + 0)).toEqual([0, -1, 0]);
  expect(x.toArray().map((v) => v + 0)).toEqual([1, 0, 0]);
  expect(m.determinant()).toBeCloseTo(1);
  const parallel = frameOnSurface(new Vector3(), new Vector3(1, 0, 0), new Matrix4());
  expect(parallel.determinant()).toBeCloseTo(1);
});

test("rotation about an axis", () => {
  const p = new Vector3(1, 0, 0).applyMatrix4(axisMatrix(axis("rot", 90), 90));
  expect(p.y).toBeCloseTo(1);
});
