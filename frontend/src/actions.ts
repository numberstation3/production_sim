import { Box3, type Matrix4 } from "three";
import { api } from "./api";
import { matrixToPose, poseToMatrix, subtree } from "./math";
import { Playback } from "./motion";
import { get, layoutNow, type Pick, run, set, toast } from "./store";
import type { Geometry, Obj, Params, Template } from "./types";
import { loadAsset } from "./viewport/assets";
import type { Viewport } from "./viewport/Viewport";

let viewport: Viewport | null = null;
export const setViewport = (v: Viewport | null) => {
  viewport = v;
};
export const getViewport = () => viewport;

export async function insertTemplate(t: Template, params: Params): Promise<void> {
  const pose = viewport?.insertPose(...(t.sketch?.size ?? [])) ?? null;
  // the origin of a table is its top, so it brings its own height
  added(await run(api.insertTemplate(t.kind, params, 0, t.kind === "table" ? null : pose)));
}

/** Select a new object and make sure that it is in the picture. */
export function added(id: number | undefined): void {
  if (id === undefined) return;
  set({ selection: id });
  viewport?.reveal(id);
}

export async function removeSelected(): Promise<void> {
  const { selection, scene, byId } = get();
  const o = selection === null ? undefined : byId.get(selection);
  if (!o) return;
  if (o.stock_of !== null) {
    toast("Die Teile eines Magazins werden im Magazin selbst eingestellt.");
    return;
  }
  const count = subtree(scene.objects, o.id).size;
  await run(api.remove(o.id));
  if (count > 1) toast(`„${o.name}“ und ${count - 1} zugehörige Objekte gelöscht (Strg+Z macht es rückgängig)`);
}

export async function duplicateSelected(): Promise<void> {
  const { selection, byId } = get();
  if (selection === null || byId.get(selection)?.stock_of !== null) return;
  const id = await run(api.duplicate(selection));
  if (id !== undefined) set({ selection: id });
}

/** The user has clicked on a surface; frame: its frame in the world. */
export async function surfacePicked(pick: Pick, frame: Matrix4, hit: number): Promise<void> {
  const { scene, byId } = get();
  const o = byId.get(pick.id);
  const worlds = layoutNow();
  const own = worlds.get(pick.id);
  if (!o || !own) return;
  if (pick.use === "place") {
    if (subtree(scene.objects, o.id).has(hit)) {
      toast("Bitte eine Fläche an einem anderen Objekt wählen", true);
      return;
    }
    const parent = worlds.get(hit);
    if (!parent) return;
    const pose = matrixToPose(parent.clone().invert().multiply(frame));
    await run(api.patch(o.id, { parent: hit, pose }));
  } else {
    await run(api.moveOrigin(o.id, matrixToPose(own.clone().invert().multiply(frame)), pick.use === "axis"));
  }
}

// ------------------------------------------------------------------ recordings

/** Load a recording into the timeline. */
export async function showRecording(name: string): Promise<void> {
  const loaded = await run(Promise.all([api.recording(name), api.recordingFrames(name)]));
  if (!loaded) return;
  const [recording, frames] = loaded;
  set({ recording, film: new Playback(frames), playback: null, playTime: 0, playing: false });
}

/** Show the recording in the view, time: seconds since its start. */
export function seek(time: number): void {
  const { film, recording } = get();
  if (!film || !recording) return;
  const t = Math.min(Math.max(time, 0), recording.duration);
  film.seek(t);
  set({ playback: film, playTime: t });
}

export function togglePlaying(): void {
  const { film, playing, playTime, recording } = get();
  if (!film || !recording) return;
  if (!playing) seek(playTime >= recording.duration ? 0 : playTime);
  set({ playing: !playing });
}

/** Back to the layout or to the live motion. */
export const endPlayback = () => set({ playback: null, playing: false });

// ------------------------------------------------------------------ origin

/** Origin of the object at a typical place of its body. */
export async function originToBody(o: Obj, geometry: Geometry, place: "file" | "bottom" | "center"): Promise<void> {
  const box = await bodyBox(geometry);
  if (!box) return;
  const [min, max] = box;
  const middle = (k: 0 | 1 | 2) => (min[k] + max[k]) / 2;
  const zero = { u: 0, v: 0, w: 0 };
  if (place === "file") {
    await run(api.moveOrigin(o.id, geometry.offset));
  } else {
    const z = place === "bottom" ? min[2] : middle(2);
    await run(api.moveOrigin(o.id, { x: middle(0), y: middle(1), z, ...zero }));
  }
}

type Corner = [number, number, number];

/** Box around the body in the frame of the object. */
async function bodyBox(g: Geometry): Promise<[Corner, Corner] | null> {
  const box = new Box3();
  if (g.type === "mesh") {
    const node = (await loadAsset(g.asset)).node(g.node);
    if (!node) return null;
    node.applyMatrix4(poseToMatrix(g.offset));
    node.updateMatrixWorld(true);
    box.setFromObject(node, true);
  } else {
    const [x, y, z] = g.size;
    const half = g.type === "box" ? [x / 2, y / 2] : [x / 2, x / 2];
    box.min.set(-(half[0] as number), -(half[1] as number), 0);
    box.max.set(half[0] as number, half[1] as number, z);
    box.applyMatrix4(poseToMatrix(g.offset));
  }
  return box.isEmpty() ? null : [box.min.toArray(), box.max.toArray()];
}
