import { Matrix4, Vector3 } from "three";
import { expect, test } from "vitest";
import { ATTACHED, decode, EXISTS, Motion, Playback } from "./motion";

/** Frame as the backend packs it: one object is [id, x, flags]. */
function frame(time: number, key: boolean, ...objects: [number, number, number?][]): ArrayBuffer {
  const view = new DataView(new ArrayBuffer(16 + 48 * objects.length));
  view.setUint8(0, 1);
  view.setUint8(1, key ? 1 : 0);
  view.setUint16(2, objects.length, true);
  view.setFloat64(8, time, true);
  objects.forEach(([id, x, flags = EXISTS], k) => {
    const at = 16 + 48 * k;
    view.setUint16(at, id, true);
    view.setUint16(at + 2, flags, true);
    view.setUint16(at + 4, 7, true);
    view.setFloat32(at + 12, x, true);
    view.setFloat32(at + 12 + 24, 1, true); // w of the quaternion
    view.setFloat32(at + 40, 12.5, true);
    view.setFloat32(at + 44, 0.25, true);
  });
  return view.buffer;
}

const x = (motion: Motion, id: number, time: number) =>
  new Vector3().setFromMatrixPosition(motion.world(id, time, new Matrix4()) as Matrix4).x;

test("decode", () => {
  const f = decode(frame(3.5, true, [300, 42, EXISTS | ATTACHED]));
  expect([f.time, f.key]).toEqual([3.5, true]);
  expect(f.states[0]).toMatchObject({ id: 300, flags: 3, parent: 7, q: 12.5, dev: 0.25 });
  expect(f.states[0]?.pos.x).toBe(42);
  expect(f.states[0]?.quat.w).toBe(1);
});

test("motion is smooth between two frames", () => {
  const m = new Motion();
  m.apply(decode(frame(1.0, true, [1, 0])));
  m.apply(decode(frame(1.02, false, [1, 10])));
  expect(x(m, 1, 1.01)).toBeCloseTo(5);
  expect(x(m, 1, 9)).toBe(10);
});

test("an object that stood still starts at the previous frame", () => {
  const m = new Motion();
  m.apply(decode(frame(1.0, true, [1, 0], [2, 0])));
  m.apply(decode(frame(5.0, false, [2, 1])));
  m.apply(decode(frame(5.02, false, [1, 10])));
  expect(x(m, 1, 3)).toBe(0);
  expect(x(m, 1, 5.01)).toBeCloseTo(5);
});

test("a part that appears again does not fly to its new place", () => {
  const m = new Motion();
  m.apply(decode(frame(1.0, true, [1, 0, 0])));
  m.apply(decode(frame(1.02, false, [1, 500])));
  expect(x(m, 1, 1.01)).toBe(500);
});

test("key frame removes objects that are gone", () => {
  const m = new Motion();
  m.apply(decode(frame(1, true, [1, 0], [2, 0])));
  m.apply(decode(frame(2, true, [2, 0])));
  expect([...m.states.keys()]).toEqual([2]);
});

test("clock follows the fastest frame", () => {
  const m = new Motion();
  m.apply(decode(frame(10, true, [1, 0])), 100.03);
  m.apply(decode(frame(10.02, false, [1, 0])), 100.02);
  m.apply(decode(frame(10.04, false, [1, 0])), 100.09);
  expect(m.pictureTime(100.1)).toBeCloseTo(10.1 - 0.06);
});

test("playback shows any point in time", () => {
  const frames = [
    frame(20, true, [1, 0], [2, 0]),
    frame(20.5, false, [1, 5]),
    frame(21, true, [1, 10], [2, 0]),
    frame(21.5, false, [2, 7]),
    frame(22, true, [1, 20], [2, 7]),
  ];
  const parts = frames.flatMap((f) => [new Uint32Array([f.byteLength]), new Uint8Array(f)]);
  const size = parts.reduce((n, p) => n + p.byteLength, 0);
  const data = new Uint8Array(size);
  let at = 0;
  for (const p of parts) {
    data.set(new Uint8Array(p.buffer), at);
    at += p.byteLength;
  }
  const p = new Playback(data.buffer);
  const at_ = (time: number) => {
    p.seek(time);
    return [1, 2].map((id) => p.motion.states.get(id)?.pos.x);
  };
  expect(at_(0)).toEqual([0, 0]);
  expect(at_(0.6)).toEqual([5, 0]);
  expect(at_(1.6)).toEqual([10, 7]);
  expect(at_(0.7)).toEqual([5, 0]);
  expect(at_(99)).toEqual([20, 7]);
  expect(at_(1.2)).toEqual([10, 0]);
});
