import type { Matrix4 } from "three";
import { create } from "zustand";
import { layoutWorlds } from "./math";
import { decode, Motion, type Playback } from "./motion";
import type { Obj, Pose, Recording, Scene, SimEvent, Status, Template } from "./types";

/** The next click on a surface in the view is for this. */
export interface Pick {
  use: "origin" | "axis" | "place";
  id: number;
}

export type Dialog =
  | { kind: "projects" }
  | { kind: "ads" }
  | { kind: "gallery" }
  | { kind: "template"; template: Template }
  | { kind: "import"; file: File };

export interface Toast {
  id: number;
  text: string;
  error: boolean;
}

export interface Store {
  connected: boolean;
  project: string | null | undefined; // undefined = not known yet
  scene: Scene;
  byId: Map<number, Obj>;
  /** Objects of closed kinematics, for example a delta robot, with the first object of each. */
  closed: Map<number, number>;
  canUndo: boolean;
  canRedo: boolean;
  status: Status;
  templates: Template[];
  events: SimEvent[]; // the newest first

  selection: number | null;
  tool: "move" | "rotate";
  space: "world" | "local";
  snap: number; // mm, 0 = off
  originMode: boolean; // the gizmo moves the reference frame instead of the object
  pick: Pick | null;
  dialog: Dialog | null;
  toasts: Toast[];

  draft: { id: number; pose: Pose } | null; // while it is dragged in the view
  jog: Map<number, number>; // axis positions while a slider is moved
  jogPoses: Map<number, Pose>; // where the parts of closed kinematics are for them
  jogProblem: string; // why the last position of the slider is not possible

  panel: "none" | "timeline" | "events";
  recording: Recording | null; // shown in the timeline
  film: Playback | null; // its motion
  playback: Playback | null; // the film while the view shows it instead of the layout or the live motion
  playTime: number; // seconds
  playing: boolean;
}

const EMPTY: Scene = {
  objects: [],
  collision: true,
  collision_ignore: [],
  ads: {
    enabled: false,
    ip: "",
    net_id: "",
    local_net_id: "",
    nc_port: 501,
    plc_port: 851,
    gvl: "GVL_Sim",
    cycle_ms: 10,
  },
  demo: "",
};

const NO_JOG = { jog: new Map<number, number>(), jogPoses: new Map<number, Pose>(), jogProblem: "" };

export const useStore = create<Store>(() => ({
  connected: false,
  project: undefined,
  scene: EMPTY,
  byId: new Map(),
  closed: new Map(),
  canUndo: false,
  canRedo: false,
  status: {
    live: false,
    recording: false,
    period: 0,
    work: 0,
    note: "",
    plc: false,
    cameras: {},
    camera_note: "",
    ads: { online: false, steps: [], duration: 0, lost: null, errors: {}, raw: {} },
  },
  templates: [],
  events: [],
  selection: null,
  tool: "move",
  space: "world",
  snap: 10,
  originMode: false,
  pick: null,
  dialog: null,
  toasts: [],
  draft: null,
  ...NO_JOG,
  panel: "none",
  recording: null,
  film: null,
  playback: null,
  playTime: 0,
  playing: false,
}));

export const { getState: get, setState: set } = useStore;

/** Motion from the backend; the view shows this or a playback. */
export const liveMotion = new Motion();
export const shownMotion = () => get().playback?.motion ?? liveMotion;
/** The view follows the motion data; otherwise it calculates the layout itself. */
export const isMoving = () => get().status.live || get().playback !== null;

let toastId = 0;

export function toast(text: string, error = false): void {
  const id = ++toastId;
  set((s) => ({ toasts: [...s.toasts.slice(-3), { id, text, error }] }));
  setTimeout(() => dismiss(id), error ? 9000 : 4000);
}

export const dismiss = (id: number) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));

/** Do something on the server and show the error if it fails. */
export async function run<T>(action: Promise<T>): Promise<T | undefined> {
  try {
    return await action;
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), true);
    set({ draft: null });
    endJog();
    return undefined;
  }
}

// ------------------------------------------------------------------ axes moved by hand in the layout

let asked = 0; // number of the last question to the server
let valid = 1; // answers to older questions come too late

/** Move an axis without storing it. Only the server knows where the rods of a closed kinematic go. */
export function jogAxis(id: number, q: number): void {
  const { jog, closed } = get();
  const values = new Map(jog).set(id, q);
  if (closed.has(id)) send({ type: "jog", n: ++asked, values: Object.fromEntries(values) });
  else set({ jog: values });
}

export function endJog(): void {
  valid = asked + 1;
  set(NO_JOG);
}

/** World poses of the layout with everything that is moved by hand at the moment. */
export function layoutNow(): Map<number, Matrix4> {
  const { scene, draft, jog, jogPoses } = get();
  const poses = draft ? new Map(jogPoses).set(draft.id, draft.pose) : jogPoses;
  return layoutWorlds(scene.objects, poses, jog);
}

const isPart = (closed: Map<number, number>, id: number) => (closed.get(id) ?? id) !== id;
/** The object belongs to a closed kinematic, only its axes can move it. */
export const useIsPart = (id: number) => useStore((s) => isPart(s.closed, id));
export const isDriven = (id: number) => isPart(get().closed, id);

// ------------------------------------------------------------------ WebSocket

let socket: WebSocket | null = null;

export function connect(): void {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => {
    socket = ws;
    liveMotion.clear();
    set({ connected: true });
  };
  ws.onclose = () => {
    socket = null;
    set({ connected: false });
    setTimeout(connect, 1000);
  };
  ws.onmessage = (message: MessageEvent<ArrayBuffer | string>) => {
    if (typeof message.data === "string") receive(JSON.parse(message.data));
    else liveMotion.apply(decode(message.data), performance.now() / 1000);
  };
}

const NEW_PROJECT: Partial<Store> = {
  selection: null,
  recording: null,
  film: null,
  playback: null,
  playing: false,
  events: [],
  pick: null,
  originMode: false,
};

type Numbered<T> = Record<string, T>; // by the number of an object

type Message =
  | {
      type: "scene";
      project: string | null;
      scene: Scene | null;
      closed?: Numbered<number>;
      undo?: boolean;
      redo?: boolean;
    }
  | ({ type: "status" } & Status)
  | { type: "events"; events: SimEvent[] }
  | { type: "jog"; n: number; values: Numbered<number>; poses?: Numbered<Pose>; error?: string };

const byNumber = <T,>(values: Numbered<T> = {}) => new Map(Object.entries(values).map(([k, v]) => [Number(k), v]));

function receive(m: Message): void {
  if (m.type === "scene") {
    const scene = m.scene ?? EMPTY;
    const byId = new Map(scene.objects.map((o) => [o.id, o]));
    endJog();
    set((s) => ({
      project: m.project,
      scene,
      byId,
      closed: byNumber(m.closed),
      canUndo: m.undo ?? false,
      canRedo: m.redo ?? false,
      selection: s.selection !== null && byId.has(s.selection) ? s.selection : null,
      draft: null,
      ...(m.project !== s.project && NEW_PROJECT),
    }));
  } else if (m.type === "status") {
    const { type: _, ...status } = m;
    const starts = status.live && !get().status.live;
    set({ status, ...(starts && { playback: null, playing: false, pick: null, originMode: false, events: [] }) });
  } else if (m.type === "jog") {
    if (m.n < valid) return;
    if (m.error) set({ jogProblem: m.error }); // everything stays at the last possible position
    else set({ jog: byNumber(m.values), jogPoses: byNumber(m.poses), jogProblem: "" });
  } else {
    set((s) => ({ events: [...m.events.toReversed(), ...s.events].slice(0, 300) }));
  }
}

type Command =
  | { type: "axis"; id: number; q: number }
  | { type: "attach"; id: number; to: number | null }
  | { type: "jog"; n: number; values: Numbered<number> };

export function send(message: Command): void {
  socket?.send(JSON.stringify(message));
}
