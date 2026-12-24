// Motion data of the backend, see frame() in backend/prodsim/engine.py

import { type Matrix4, Quaternion, Vector3 } from "three";

const HEAD = 16;
const RECORD = 48;

export const EXISTS = 1;
export const ATTACHED = 2;
export const DETECT = 4;
export const COLLISION = 8;
export const MOUNT_OK = 16;

export interface State {
  id: number;
  flags: number;
  parent: number;
  error: number;
  found: number;
  count: number;
  q: number;
  dev: number;
  pos: Vector3;
  quat: Quaternion;
}

export interface Frame {
  time: number;
  key: boolean; // contains all objects
  states: State[];
}

export function decode(buffer: ArrayBuffer, offset = 0): Frame {
  const view = new DataView(buffer, offset);
  const count = view.getUint16(2, true);
  const states: State[] = [];
  for (let k = 0; k < count; k++) {
    const at = HEAD + k * RECORD;
    const u16 = (n: number) => view.getUint16(at + 2 * n, true);
    const f32 = (n: number) => view.getFloat32(at + 12 + 4 * n, true);
    states.push({
      id: u16(0),
      flags: u16(1),
      parent: u16(2),
      error: u16(3),
      found: u16(4),
      count: u16(5),
      pos: new Vector3(f32(0), f32(1), f32(2)),
      quat: new Quaternion(f32(3), f32(4), f32(5), f32(6)),
      q: f32(7),
      dev: f32(8),
    });
  }
  return { time: view.getFloat64(8, true), key: view.getUint8(1) !== 0, states };
}

interface Sample {
  time: number;
  pos: Vector3;
  quat: Quaternion;
}

const ONE = new Vector3(1, 1, 1);
const DELAY = 0.06; // the picture is that much behind, so there is always a next sample

/** Present state of all objects, with smooth motion between the frames. */
export class Motion {
  states = new Map<number, State>();
  time = 0;
  version = 0;
  private samples = new Map<number, Sample[]>();
  private lag: [number, number][] = []; // arrival and time difference of the last frames
  private lastFrame = 0;

  clear(): void {
    this.states.clear();
    this.samples.clear();
    this.lag = [];
    this.version++;
  }

  apply(frame: Frame, now?: number): void {
    if (frame.key) {
      const present = new Set(frame.states.map((s) => s.id));
      for (const id of this.states.keys()) {
        if (!present.has(id)) {
          this.states.delete(id);
          this.samples.delete(id);
        }
      }
    }
    for (const s of frame.states) {
      const before = this.states.get(s.id);
      this.states.set(s.id, s);
      const sample = { time: frame.time, pos: s.pos, quat: s.quat };
      const list = this.samples.get(s.id);
      const last = list?.at(-1);
      // a part that appears somewhere else does not fly there
      const jump = !before || (s.flags & ~before.flags & EXISTS) !== 0;
      if (!list || !last || jump || frame.time <= last.time) {
        this.samples.set(s.id, [sample]);
        continue;
      }
      // it did not move since its last sample, so it starts from there just now
      if (this.lastFrame > last.time) list.push({ ...last, time: this.lastFrame });
      list.push(sample);
      if (list.length > 8) list.splice(0, list.length - 8);
    }
    this.time = this.lastFrame = frame.time;
    this.version++;
    if (now !== undefined) {
      this.lag.push([now, frame.time - now]);
      while (this.lag.length > 1 && now - (this.lag[0] as [number, number])[0] > 3) this.lag.shift();
    }
  }

  /** Time of the picture for a time of the browser, both in seconds. */
  pictureTime(now: number): number {
    // the frame with the shortest way through the network gives the offset of the clocks
    const offset = Math.max(...this.lag.map(([, difference]) => difference));
    return this.lag.length ? now + offset - DELAY : this.time;
  }

  world(id: number, time: number, out: Matrix4): Matrix4 | null {
    const list = this.samples.get(id);
    const last = list?.at(-1);
    if (!list || !last) return null;
    if (time >= last.time || list.length === 1) return out.compose(last.pos, last.quat, ONE);
    let k = list.length - 1;
    while (k > 0 && (list[k] as Sample).time > time) k--;
    const a = list[k] as Sample;
    const b = list[k + 1] as Sample;
    const f = Math.min(Math.max((time - a.time) / (b.time - a.time), 0), 1);
    return out.compose(a.pos.clone().lerp(b.pos, f), a.quat.clone().slerp(b.quat, f), ONE);
  }
}

/** Frames of a recording, for showing any point in time. */
export class Playback {
  readonly motion = new Motion();
  readonly start: number;
  private offsets: number[] = [];
  private times: number[] = [];
  private keys: boolean[] = [];
  private shown = -1; // last frame that was applied

  constructor(private data: ArrayBuffer) {
    const view = new DataView(data);
    for (let at = 0; at + 4 <= data.byteLength; ) {
      const size = view.getUint32(at, true);
      if (at + 4 + size > data.byteLength) break;
      this.offsets.push(at + 4);
      this.keys.push(view.getUint8(at + 5) !== 0);
      this.times.push(view.getFloat64(at + 12, true));
      at += 4 + size;
    }
    this.start = this.times[0] ?? 0;
  }

  /** time: seconds since the start of the recording */
  seek(time: number): void {
    const t = this.start + time + 1e-6;
    let target = lastIndex(this.times, t);
    if (target < 0) target = 0;
    let from = this.shown + 1;
    let key = target;
    while (key > 0 && !this.keys[key]) key--;
    if (target < this.shown || key > from) from = key;
    for (let k = from; k <= target && k < this.offsets.length; k++) {
      this.motion.apply(decode(this.data, this.offsets[k]));
    }
    this.shown = target;
  }
}

/** Index of the last value that is not larger, -1 if there is none. */
function lastIndex(values: number[], limit: number): number {
  let [low, high] = [0, values.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((values[middle] as number) <= limit) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}
