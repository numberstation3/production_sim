import { Box3, Matrix4 } from "three";
import { api } from "./api";
import { kindOf } from "./kinds";
import { isInside, matrixToPose, poseFor, poseToMatrix, subtree, ZERO } from "./math";
import { Playback } from "./motion";
import { get, layoutNow, type Pick, run, set, toast } from "./store";
import { type Geometry, type Obj, type Params, type Pose, type Template, type Vec3, WORLD } from "./types";
import { loadAsset } from "./viewport/assets";
import type { Viewport } from "./viewport/Viewport";

let viewport: Viewport | null = null;
export const setViewport = (v: Viewport | null) => {
  viewport = v;
};
export const getViewport = () => viewport;

interface Place {
  parent: number;
  pose: Pose | null; // null = where the template puts it
  text?: string; // what the user should know about it
}

/** The parts of a magazine come and go, so the magazine itself carries what stands on them. */
const carrier = (id: number) => get().byId.get(id)?.stock_of ?? id;

/** A free place in the view for a new object. It belongs to what it stands on and moves with it.
 *  foot: the point of the object that stands there. */
export function freePlace(size: [number?, number?] = [], foot: Vec3 = [0, 0, 0]): Place & { pose: Pose } {
  const found = viewport?.freePlace(...size);
  if (!found) return { parent: WORLD, pose: ZERO };
  const world = new Matrix4().setPosition(found.at.x - foot[0], found.at.y - foot[1], found.at.z - foot[2]);
  const parent = carrier(found.on);
  const frame = layoutNow().get(parent);
  return { parent, pose: matrixToPose(frame ? frame.clone().invert().multiply(world) : world) };
}

interface Flange {
  robot: Obj;
  flange: number;
}

function flanges(): Flange[] {
  const { scene, templates } = get();
  return scene.objects.flatMap((robot) => {
    const use = robot.template;
    const flange = use?.ids.at(-1);
    return flange && templates.find((t) => t.kind === use?.kind)?.tc_type ? [{ robot, flange }] : [];
  });
}

/** Robot for a new gripper: the selected one or the only one without anything on its flange. */
function robotWithoutTool(): Flange | undefined {
  const { scene, selection } = get();
  const free = flanges().filter((f) => !scene.objects.some((o) => o.parent === f.flange));
  return free.find((f) => f.robot.template?.ids.includes(selection ?? WORLD)) ?? (free.length === 1 ? free[0] : undefined);
}

/** Robot that is selected, or one of its links or its tool. */
function selectedRobot(): Flange | undefined {
  const { scene, selection } = get();
  return selection === null ? undefined : flanges().find((f) => isInside(scene.objects, selection, f.robot.id));
}

const BESIDE = 70; // mm from the middle of the flange, there is room beside a gripper

/** The selected frame or flange, or the TCP of the selected gripper. */
export function selectedFrame(): { frame: Obj; ofGripper: boolean } | undefined {
  const { scene, selection, byId, templates } = get();
  const o = selection === null ? undefined : byId.get(selection);
  const gripper = o && scene.objects.find((g) => g.template?.kind === "gripper" && g.template.ids.includes(o.id));
  const frame = gripper ? byId.get(gripper.template?.ids.at(-1) ?? WORLD) : o;
  if (!frame) return undefined;
  const fits = kindOf(frame, templates)[0] === "frame" || flanges().some((f) => f.flange === frame.id);
  return fits ? { frame, ofGripper: gripper !== undefined } : undefined;
}

/** Place for a new camera: beside the selected one, at the selected robot, or above the selected object or
 *  a free place, looking down. */
function placeForCamera(distance: number): Place {
  const { selection, byId } = get();
  const other = selection === null ? undefined : byId.get(selection);
  if (other?.camera) {
    const beside = new Matrix4().makeTranslation(BESIDE, 0, 0);
    return { parent: other.parent, pose: matrixToPose(poseToMatrix(other.pose).multiply(beside)) };
  }
  const at = selectedRobot();
  if (at) {
    const text = `Die Kamera sitzt neben dem Flansch von „${at.robot.name}“ und fährt mit`;
    return { parent: at.flange, pose: { ...ZERO, x: BESIDE }, text };
  }
  const above = other && viewport?.topOf(other.id);
  if (!above) {
    const { parent, pose } = freePlace();
    const down = new Matrix4().makeTranslation(0, 0, distance).multiply(new Matrix4().makeRotationX(Math.PI));
    return { parent, pose: matrixToPose(poseToMatrix(pose).multiply(down)) };
  }
  // it stands on the same table, but does not move with an axis
  let root: Obj | undefined = other;
  while (root && root.parent !== WORLD) root = byId.get(root.parent);
  const parent = root && !root.axis ? root.id : WORLD;
  const world = new Matrix4().makeRotationX(Math.PI).setPosition(above.x, above.y, above.z + distance);
  return { parent, pose: matrixToPose((layoutNow().get(parent) ?? new Matrix4()).invert().multiply(world)) };
}

/** Put a camera where the user looks from. */
export async function cameraToView(o: Obj): Promise<void> {
  if (!viewport) return;
  const pose = poseFor(o, viewport.eye(), layoutNow().get(o.parent), o.axis?.value ?? 0);
  await run(api.patch(o.id, { pose }));
}

function placeFor(t: Template, params: Params): Place {
  if (t.kind === "camera") return placeForCamera(Number(params.distance));
  if (t.kind === "table") return { parent: WORLD, pose: null }; // its origin is its top, so it brings its own height
  const free = t.kind === "gripper" && robotWithoutTool();
  if (free) return { parent: free.flange, pose: ZERO, text: `Der Greifer sitzt am Flansch von „${free.robot.name}“` };
  const frame = (t.kind === "beam" || t.kind === "zone") && selectedFrame()?.frame;
  if (frame) return { parent: frame.id, pose: ZERO, text: `Der Sensor sitzt an „${frame.name}“ und bewegt sich mit` };
  return freePlace(t.sketch?.size);
}

export async function insertTemplate(t: Template, params: Params): Promise<void> {
  const { parent, pose, text } = placeFor(t, params);
  const id = await run(api.insertTemplate(t.kind, params, parent, pose));
  if (id !== undefined && text) toast(text);
  added(id);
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
    const parent = carrier(hit);
    const base = worlds.get(parent);
    if (!base) return;
    const pose = matrixToPose(base.clone().invert().multiply(frame));
    await run(api.patch(o.id, { parent, pose }));
  } else {
    await run(api.moveOrigin(o.id, matrixToPose(own.clone().invert().multiply(frame)), pick.use === "axis"));
  }
}

// ------------------------------------------------------------------ projects as files

/** Save a project as a file, the browser puts it where all downloads go. */
export async function saveProjectFile(name: string): Promise<void> {
  const file = await run(api.projectFile(name));
  if (!file) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = `${name}.zip`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000); // large files need a while
}

/** Open a project from a file and return its name; it never replaces another project. */
export async function loadProjectFile(file: File): Promise<string | undefined> {
  const name = await run(api.loadProject(file));
  if (name !== undefined) toast(`Aus der Datei ist das Projekt „${name}“ geworden`);
  return name;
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
