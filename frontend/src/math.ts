import { Matrix4, Vector3 } from "three";
import { type Axis, type Obj, type Pose, WORLD } from "./types";

const RAD = Math.PI / 180;

export const ZERO: Pose = { x: 0, y: 0, z: 0, u: 0, v: 0, w: 0 };

/** R = Rz(U) * Ry(V) * Rx(W), the convention of TwinCAT and of the backend (frames.py). */
export function poseToMatrix(p: Pose, m = new Matrix4()): Matrix4 {
  const [cu, su] = [Math.cos(p.u * RAD), Math.sin(p.u * RAD)];
  const [cv, sv] = [Math.cos(p.v * RAD), Math.sin(p.v * RAD)];
  const [cw, sw] = [Math.cos(p.w * RAD), Math.sin(p.w * RAD)];
  // prettier-ignore
  return m.set(
    cu * cv, cu * sv * sw - su * cw, cu * sv * cw + su * sw, p.x,
    su * cv, su * sv * sw + cu * cw, su * sv * cw - cu * sw, p.y,
    -sv, cv * sw, cv * cw, p.z,
    0, 0, 0, 1,
  );
}

export function matrixToPose(matrix: Matrix4): Pose {
  const e = matrix.elements; // columns
  const at = (row: number, column: number) => e[column * 4 + row] as number;
  const cv = Math.hypot(at(0, 0), at(1, 0));
  const pole = cv < 1e-9; // U and W turn about the same axis, so U = 0
  const u = pole ? 0 : Math.atan2(at(1, 0), at(0, 0));
  const v = Math.atan2(-at(2, 0), cv);
  const w = pole ? Math.atan2(-at(1, 2), at(1, 1)) : Math.atan2(at(2, 1), at(2, 2));
  return {
    x: round(at(0, 3)),
    y: round(at(1, 3)),
    z: round(at(2, 3)),
    u: round(u / RAD),
    v: round(v / RAD),
    w: round(w / RAD),
  };
}

export const round = (value: number, digits = 6) => Number(value.toFixed(digits)) + 0;

export function axisMatrix(axis: Axis, q: number, m = new Matrix4()): Matrix4 {
  const [x, y, z] = axis.dir;
  return axis.type === "rot"
    ? m.makeRotationAxis(new Vector3(x, y, z), q * RAD)
    : m.makeTranslation(x * q, y * q, z * q);
}

/** World poses of the layout. The overrides are used while something is dragged. */
export function layoutWorlds(
  objects: Obj[],
  poses?: Map<number, Pose>,
  values?: Map<number, number>,
): Map<number, Matrix4> {
  const byId = new Map(objects.map((o) => [o.id, o]));
  const worlds = new Map<number, Matrix4>();
  const world = (o: Obj): Matrix4 => {
    let m = worlds.get(o.id);
    if (!m) {
      m = poseToMatrix(poses?.get(o.id) ?? o.pose);
      if (o.axis) m.multiply(axisMatrix(o.axis, values?.get(o.id) ?? o.axis.value));
      const parent = byId.get(o.parent);
      if (parent) m.premultiply(world(parent));
      worlds.set(o.id, m);
    }
    return m;
  };
  for (const o of objects) world(o);
  return worlds;
}

/** Pose that puts the frame of an object at a place in the world, axis at its present position. */
export function poseFor(o: Obj, world: Matrix4, parent: Matrix4 | undefined, q: number): Pose {
  const m = parent ? parent.clone().invert().multiply(world) : world.clone();
  if (o.axis) m.multiply(axisMatrix(o.axis, q).invert());
  return matrixToPose(m);
}

/** Frame with Z along a direction. X stays as close as possible to the X of another frame. */
export function frameOnSurface(point: Vector3, direction: Vector3, like: Matrix4): Matrix4 {
  const [x, y, z] = [new Vector3(), new Vector3(), direction.clone().normalize()];
  like.extractBasis(x, y, new Vector3());
  if (Math.abs(x.dot(z)) > 0.99) x.copy(y);
  x.addScaledVector(z, -x.dot(z)).normalize();
  y.crossVectors(z, x);
  return new Matrix4().makeBasis(x, y, z).setPosition(point);
}

/** The object and everything below it in the layout. */
export function subtree(objects: Obj[], top: number): Set<number> {
  const result = new Set([top]);
  let size = 0;
  while (size !== result.size) {
    size = result.size;
    for (const o of objects) if (result.has(o.parent)) result.add(o.id);
  }
  return result;
}

export function isInside(objects: Obj[], id: number, top: number): boolean {
  const byId = new Map(objects.map((o) => [o.id, o]));
  for (let i = id; i !== WORLD; i = byId.get(i)?.parent ?? WORLD) if (i === top) return true;
  return false;
}
