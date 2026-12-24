// The 3D view. React only creates it; it follows the store by itself.

import {
  AxesHelper,
  Box3,
  CanvasTexture,
  Color,
  DirectionalLight,
  Group,
  HemisphereLight,
  type Intersection,
  LineBasicMaterial,
  LineSegments,
  BufferGeometry,
  Matrix4,
  type Mesh,
  MOUSE,
  NeutralToneMapping,
  Object3D,
  OrthographicCamera,
  PCFShadowMap,
  PerspectiveCamera,
  PMREMGenerator,
  Raycaster,
  Scene as ThreeScene,
  Sphere,
  Sprite,
  SpriteMaterial,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { surfacePicked } from "../actions";
import { api } from "../api";
import { frameOnSurface, matrixToPose, poseFor, subtree } from "../math";
import { COLLISION, DETECT, EXISTS } from "../motion";
import { get, isDriven, isMoving, layoutNow, run, set, shownMotion, type Store, useStore } from "../store";
import { type Face, type Obj, WORLD } from "../types";
import { facesOf, keepAssets, loadedAsset } from "./assets";
import { bodyKey, buildBody, disposeBody, faceMesh, type Look, setDetect, setLook, stretchRope } from "./bodies";
import { createGround } from "./ground";

interface Item {
  obj: Obj;
  key: string;
  root: Group; // world pose of the object
  body: Object3D;
  look: Look;
  detect: boolean;
}

export type Side = "iso" | "top" | "front" | "right";

const SIDES: Record<Side, [number, number, number]> = {
  iso: [1, -1.25, 0.85],
  top: [0, -0.001, 1],
  front: [0, -1, 0],
  right: [1, 0, 0],
};

Object3D.DEFAULT_UP.set(0, 0, 1);

export class Viewport {
  private renderer = new WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  private scene = new ThreeScene();
  private camera = new PerspectiveCamera(35, 1, 10, 100_000);
  private orbit: OrbitControls;
  private gizmo: TransformControls;
  private handle = new Object3D(); // is moved by the gizmo
  private items = new Map<number, Item>();
  private bodies = new Group();
  private ground = createGround();
  private sun = new DirectionalLight("#ffffff", 2.1);
  private marker = new Group(); // frame and axis of the selected object
  private markerFrame = new AxesHelper(45);
  private markerAxis = new LineSegments(
    new BufferGeometry().setFromPoints([new Vector3(0, 0, -160), new Vector3(0, 0, 160)]),
    new LineBasicMaterial({ color: "#e07b00", depthTest: false }),
  );
  private pickedFace: Mesh | null = null;
  private corner = createCorner();
  private raycaster = new Raycaster();
  private pointer = { x: 0, y: 0, down: null as Vector2 | null, moved: false, dragged: false };
  private dirty = true;
  private stopped = false;
  private cleanup: (() => void)[] = [];
  private fitted: string | null = null; // project that was fitted into the view
  private adjust = true; // fit again when files are loaded, until the user moves the camera
  private added: number | null = null; // new object that has to be visible

  constructor(private container: HTMLElement) {
    const { renderer, scene, camera } = this;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = NeutralToneMapping;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = PCFShadowMap;
    renderer.autoClear = false;
    container.append(renderer.domElement);

    scene.background = new Color("#e9edf0");
    scene.environment = new PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.42;
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.normalBias = 2;
    scene.add(new HemisphereLight("#ffffff", "#c9d1d8", 0.9), this.sun, this.sun.target);
    scene.add(this.ground.object, this.bodies, this.handle, this.marker);
    (this.markerFrame.material as LineBasicMaterial).depthTest = false;
    this.markerFrame.renderOrder = this.markerAxis.renderOrder = 6;
    this.marker.add(this.markerFrame, this.markerAxis);

    camera.position.set(...SIDES.iso).multiplyScalar(2000);
    this.orbit = new OrbitControls(camera, renderer.domElement);
    this.orbit.zoomToCursor = true;
    this.orbit.dampingFactor = 0.18;
    this.orbit.enableDamping = true;
    this.orbit.minDistance = 20;
    this.orbit.maxDistance = 40_000;
    this.orbit.mouseButtons = { LEFT: MOUSE.ROTATE, MIDDLE: MOUSE.PAN, RIGHT: MOUSE.PAN };
    this.orbit.addEventListener("start", () => {
      this.adjust = false;
    });

    this.gizmo = new TransformControls(camera, renderer.domElement);
    this.gizmo.size = 0.85;
    scene.add(this.gizmo.getHelper());
    this.gizmo.addEventListener("dragging-changed", (e) => {
      this.orbit.enabled = !e.value;
      if (!e.value) this.drop();
    });
    this.gizmo.addEventListener("objectChange", () => this.drag());
    this.gizmo.addEventListener("change", () => {
      this.dirty = true;
    });

    const observer = new ResizeObserver(() => this.resize());
    observer.observe(container);
    this.cleanup.push(() => observer.disconnect());
    this.listen("pointerdown", (e) => {
      this.pointer.down = e.button === 0 ? new Vector2(e.clientX, e.clientY) : null;
      this.pointer.dragged = false;
    });
    this.listen("pointermove", (e) => {
      Object.assign(this.pointer, { x: e.clientX, y: e.clientY, moved: true });
    });
    this.listen("pointerup", (e) => {
      const { down, dragged } = this.pointer;
      this.pointer.down = null;
      if (down && !dragged && down.distanceTo(new Vector2(e.clientX, e.clientY)) < 4) this.click();
    });
    this.cleanup.push(useStore.subscribe((now, before) => this.follow(now, before)));
    this.follow(get(), null);
    requestAnimationFrame(this.frame);
  }

  dispose(): void {
    this.stopped = true;
    for (const f of this.cleanup) f();
    this.gizmo.dispose();
    this.orbit.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  private listen(type: "pointerdown" | "pointermove" | "pointerup", f: (e: PointerEvent) => void): void {
    this.renderer.domElement.addEventListener(type, f);
  }

  private resize(): void {
    const { clientWidth: w, clientHeight: h } = this.container;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  // ---------------------------------------------------------------- store

  private follow(now: Store, before: Store | null): void {
    const changed = (...keys: (keyof Store)[]) => !before || keys.some((k) => now[k] !== before[k]);
    if (changed("scene")) this.updateItems(now.scene.objects);
    if (changed("scene", "draft", "jog", "jogPoses", "status", "playback")) {
      if (!isMoving()) this.showLayout();
    }
    if (changed("scene", "selection", "status", "playback", "tool", "space", "snap", "originMode", "pick")) {
      this.updateSelection(now);
    }
    if (changed("pick") && !now.pick) this.showFace(null);
    if (changed("scene") && now.project && this.fitted !== now.project) {
      this.fitted = now.project;
      this.adjust = true;
      this.fit();
    }
    this.dirty = true;
  }

  private updateItems(objects: Obj[]): void {
    const present = new Set(objects.map((o) => o.id));
    for (const [id, item] of this.items) {
      if (!present.has(id)) {
        disposeBody(item.body);
        this.bodies.remove(item.root);
        this.items.delete(id);
      }
    }
    for (const obj of objects) {
      const key = bodyKey(obj);
      let item = this.items.get(obj.id);
      if (!item) {
        const root = new Group();
        root.matrixAutoUpdate = false;
        root.userData.id = obj.id;
        this.bodies.add(root);
        item = { obj, key: "", root, body: root, look: "normal", detect: false };
        this.items.set(obj.id, item);
      }
      item.obj = obj;
      if (item.key !== key) {
        const it = item;
        disposeBody(item.body);
        item.root.clear();
        item.body = buildBody(obj, () => {
          setLook(it.body, it.look); // the file is loaded now
          this.updateShadow();
          if (this.adjust) this.fit();
          this.dirty = true;
        });
        item.root.add(item.body);
        item.key = key;
        setLook(item.body, item.look);
        setDetect(item.body, item.detect);
      }
    }
    const shapes = objects.flatMap((o) => [o.geometry, o.magazine?.geometry]);
    keepAssets(new Set(shapes.flatMap((g) => g?.asset || [])));
  }

  /** Poses of the layout, with what is being dragged at the moment. */
  private showLayout(): void {
    const { scene, byId } = get();
    const worlds = layoutNow();
    const used = new Map<number, number>(); // places of the magazines
    for (const o of scene.objects) {
      const item = this.items.get(o.id) as Item;
      const k = o.stock_of ?? 0;
      const place = (used.get(k) ?? 0) + 1;
      used.set(k, place);
      const m = byId.get(k)?.magazine;
      const waiting = m && place > m.nx * m.ny * m.nz; // there is no place for it yet
      item.root.visible = o.visible && !waiting;
      const world = worlds.get(o.id);
      if (world) this.place(item, world);
      this.setState(item, false, false);
    }
    this.stretchRopes();
    this.updateShadow();
  }

  /** Poses of the live motion or of a recording. Returns true if something moved. */
  private showMotion(): boolean {
    const motion = shownMotion();
    const time = get().playback ? Number.POSITIVE_INFINITY : motion.pictureTime(performance.now() / 1000);
    let moved = false;
    for (const [id, item] of this.items) {
      const state = motion.states.get(id);
      const visible = item.obj.visible && state !== undefined && (state.flags & EXISTS) !== 0;
      moved ||= visible !== item.root.visible;
      item.root.visible = visible;
      if (!state || !visible) continue;
      const world = motion.world(id, time, this.matrix);
      if (world && !world.equals(item.root.matrix)) {
        this.place(item, world);
        moved = true;
      }
      if (this.setState(item, (state.flags & COLLISION) !== 0, (state.flags & DETECT) !== 0)) moved = true;
    }
    if (moved) this.stretchRopes();
    return moved;
  }

  /** Each rope reaches from its own origin to the origin of the object it belongs to. */
  private stretchRopes(): void {
    for (const { obj, root, body } of this.items.values()) {
      const parent = obj.geometry?.type === "rope" ? this.items.get(obj.parent) : undefined;
      if (!parent) continue;
      const end = new Vector3().setFromMatrixPosition(parent.root.matrix);
      stretchRope(body, end.applyMatrix4(this.matrix.copy(root.matrix).invert()));
    }
  }

  private matrix = new Matrix4();

  private place(item: Item, world: Matrix4): void {
    item.root.matrix.copy(world);
    item.root.updateMatrixWorld(true);
    if (item.obj.id === get().selection && !this.gizmo.dragging) this.moveHandle(world);
  }

  private setState(item: Item, collision: boolean, detect: boolean): boolean {
    const { selection } = get();
    const look = collision ? "collision" : item.obj.id === selection ? "selected" : "normal";
    const changed = look !== item.look || detect !== item.detect;
    if (look !== item.look) setLook(item.body, (item.look = look));
    if (detect !== item.detect) setDetect(item.body, (item.detect = detect));
    return changed;
  }

  // ---------------------------------------------------------------- selection and gizmo

  private updateSelection(s: Store): void {
    for (const item of this.items.values()) {
      this.setState(item, item.look === "collision" && isMoving(), item.detect);
    }
    this.gizmo.setMode(s.tool === "move" ? "translate" : "rotate");
    this.gizmo.setSpace(s.space);
    this.gizmo.setTranslationSnap(s.snap || null);
    this.gizmo.setRotationSnap(s.snap ? Math.PI / 36 : null);

    const item = s.selection === null ? undefined : this.items.get(s.selection);
    const movable = item && !isMoving() && !s.pick && item.obj.stock_of === null && !isDriven(item.obj.id);
    if (movable) this.gizmo.attach(this.handle);
    else this.gizmo.detach();
    this.marker.visible = item !== undefined;
    if (!item) return;
    this.moveHandle(item.root.matrix);
    this.markerFrame.visible = !movable || s.originMode;
    const { axis } = item.obj;
    this.markerAxis.visible = axis !== null;
    if (axis) this.markerAxis.quaternion.setFromUnitVectors(new Vector3(0, 0, 1), new Vector3(...axis.dir));
  }

  private moveHandle(world: Matrix4): void {
    world.decompose(this.handle.position, this.handle.quaternion, this.handle.scale);
    this.marker.position.copy(this.handle.position);
    this.marker.quaternion.copy(this.handle.quaternion);
    this.handle.updateMatrixWorld(true);
  }

  private drag(): void {
    const { selection, byId, originMode, jog } = get();
    const o = selection === null ? undefined : byId.get(selection);
    if (!o || !this.gizmo.dragging) return;
    this.pointer.dragged = true;
    this.handle.updateMatrixWorld(true);
    if (originMode) {
      this.marker.position.copy(this.handle.position);
      this.marker.quaternion.copy(this.handle.quaternion);
      return;
    }
    const parent = this.items.get(o.parent)?.root.matrix;
    const q = jog.get(o.id) ?? o.axis?.value ?? 0;
    set({ draft: { id: o.id, pose: poseFor(o, this.handle.matrixWorld, parent, q) } });
  }

  private drop(): void {
    const { selection, originMode, draft } = get();
    if (selection === null) return;
    if (originMode) {
      const item = this.items.get(selection);
      if (!item) return;
      const frame = matrixToPose(item.root.matrix.clone().invert().multiply(this.handle.matrixWorld));
      if (Object.values(frame).some((c) => Math.abs(c) > 1e-6)) run(api.moveOrigin(selection, frame));
    } else if (draft) {
      run(api.patch(draft.id, { pose: draft.pose }));
    }
  }

  // ---------------------------------------------------------------- mouse

  private hit(solid = false): { id: number; hit: Intersection } | null {
    const r = this.renderer.domElement.getBoundingClientRect();
    const { x, y } = this.pointer;
    const at = new Vector2(((x - r.left) / r.width) * 2 - 1, 1 - ((y - r.top) / r.height) * 2);
    this.raycaster.setFromCamera(at, this.camera);
    return this.cast(solid);
  }

  private cast(solid: boolean): { id: number; hit: Intersection } | null {
    const visible = this.bodies.children.filter((o) => o.visible);
    for (const hit of this.raycaster.intersectObjects(visible, true)) {
      if (solid && !facesOf.has((hit.object as Mesh).geometry)) continue;
      let o: Object3D | null = hit.object;
      while (o && o.userData.id === undefined) o = o.parent;
      if (o) return { id: o.userData.id, hit };
    }
    return null;
  }

  private click(): void {
    const { pick } = get();
    if (pick) {
      const face = this.faceUnderPointer();
      if (face) {
        const own = this.items.get(pick.id)?.root.matrix ?? new Matrix4();
        set({ pick: null });
        surfacePicked(pick, frameOnSurface(face.point, face.direction, own), face.id);
      }
      return;
    }
    const found = this.hit();
    const [id, inside] = found ? this.selectable(found.id) : [null, false];
    // the handles cover much of a small object: a click there may reach a part of it, but nothing else
    if (this.gizmo.axis && !isMoving() && !inside) return;
    set({ selection: id });
  }

  /** The first click takes the whole robot or magazine, the next one inside it the part of it. */
  private selectable(id: number): [id: number, inside: boolean] {
    const { scene, selection, byId } = get();
    const o = byId.get(id);
    const owner = scene.objects.find((t) => t.template?.ids.includes(id));
    const group = isMoving() ? id : (o?.stock_of ?? owner?.id ?? id);
    const selected = selection === null ? undefined : byId.get(selection);
    const inside = selection === group || owner?.template?.ids.includes(selection ?? 0) || selected?.stock_of === group;
    return [inside ? id : group, inside];
  }

  private faceUnderPointer(): { id: number; mesh: Mesh; face: Face; point: Vector3; direction: Vector3 } | null {
    const found = this.hit(true);
    if (!found) return null;
    const { object, faceIndex, point: clicked } = found.hit;
    const mesh = object as Mesh;
    const triangle = faceIndex ?? 0;
    const face = facesOf.get(mesh.geometry)?.find((f) => triangle >= f.first && triangle < f.first + f.count);
    if (!face) return null;
    const point = new Vector3(...face.p).applyMatrix4(mesh.matrixWorld);
    const direction = new Vector3(...face.d).transformDirection(mesh.matrixWorld);
    if (face.kind === "cylinder") {
      // the end of the cylinder that is closer to the viewer, Z points out of it
      if (direction.dot(this.camera.position.clone().sub(clicked)) < 0) direction.negate();
      const corners = mesh.geometry.getAttribute("position");
      const index = mesh.geometry.getIndex();
      let far = Number.NEGATIVE_INFINITY;
      const v = new Vector3();
      for (let k = 3 * face.first; k < 3 * (face.first + face.count); k++) {
        v.fromBufferAttribute(corners, index ? index.getX(k) : k).applyMatrix4(mesh.matrixWorld);
        far = Math.max(far, v.sub(point).dot(direction));
      }
      point.addScaledVector(direction, far);
    }
    return { id: found.id, mesh, face, point, direction };
  }

  private showFace(target: { mesh: Mesh; face: Face } | null): void {
    if (this.pickedFace) {
      this.scene.remove(this.pickedFace);
      this.pickedFace.geometry.dispose();
    }
    this.pickedFace = target ? faceMesh(target.mesh, target.face) : null;
    if (this.pickedFace) this.scene.add(this.pickedFace);
    this.dirty = true;
  }

  // ---------------------------------------------------------------- camera

  private bounds(ids?: Iterable<number>): Box3 {
    const box = new Box3();
    for (const id of ids ?? this.items.keys()) {
      const item = this.items.get(id);
      if (item?.root.visible) box.union(new Box3().setFromObject(item.root));
    }
    return box;
  }

  /** Show everything or the selected object. */
  fit(ids?: Iterable<number>): void {
    const box = this.bounds(ids);
    if (box.isEmpty()) box.set(new Vector3(-500, -500, 0), new Vector3(500, 500, 500));
    const sphere = box.getBoundingSphere(new Sphere());
    const half = Math.min(this.camera.fov, this.camera.fov * this.camera.aspect) / 2;
    const distance = Math.max(sphere.radius, 30) / Math.sin((half * Math.PI) / 180);
    const direction = this.camera.position.clone().sub(this.orbit.target).normalize();
    this.orbit.target.copy(sphere.center);
    this.camera.position.copy(sphere.center).addScaledVector(direction, distance);
    this.dirty = true;
  }

  /** Where the user looks from, as the frame of a camera: Z is the viewing direction, Y points down. */
  eye(): Matrix4 {
    this.camera.updateMatrixWorld();
    return this.camera.matrixWorld.clone().multiply(new Matrix4().makeRotationX(Math.PI));
  }

  look(side: Side): void {
    const distance = this.camera.position.distanceTo(this.orbit.target);
    const direction = new Vector3(...SIDES[side]).normalize();
    this.camera.position.copy(this.orbit.target).addScaledVector(direction, distance);
    this.dirty = true;
  }

  /** Place for a new object with this size: a free one, as close as possible to the middle of the view.
   *  on: the object it stands on. */
  freePlace(sizeX = 160, sizeY = 160): { at: Vector3; on: number } {
    const [x0, y0] = [Math.round(this.orbit.target.x / 10) * 10, Math.round(this.orbit.target.y / 10) * 10];
    const step = Math.max(50, Math.round(Math.max(sizeX, sizeY) / 20) * 10);
    const places: [number, number][] = [];
    for (let i = -6; i <= 6; i++) for (let k = -6; k <= 6; k++) places.push([i * step, k * step]);
    places.sort((a, b) => Math.hypot(...a) - Math.hypot(...b));
    const corners = [-1, 1].flatMap((i) => [-1, 1].map((k) => [(i * sizeX) / 2, (k * sizeY) / 2]));
    const bodies = [...this.items.values()]
      .filter((i) => (i.obj.geometry || i.obj.magazine) && !i.obj.camera && i.root.visible)
      .map((i) => this.bounds([i.obj.id]));
    let second: { at: Vector3; on: number } | null = null; // flat, but inside something like a frame or a housing
    for (const [dx, dy] of places) {
      const place = this.surfaceAt(x0 + dx, y0 + dy);
      const { x, y, z } = place.at;
      const flat = corners.every(([cx, cy]) => {
        return Math.abs(this.surfaceAt(x + (cx as number), y + (cy as number)).at.z - z) < 0.5;
      });
      if (!flat) continue;
      const room = new Box3(
        new Vector3(x - sizeX / 2, y - sizeY / 2, z + 0.5),
        new Vector3(x + sizeX / 2, y + sizeY / 2, 1e6),
      );
      if (!bodies.some((b) => b.intersectsBox(room))) return place;
      second ??= place;
    }
    return second ?? this.surfaceAt(x0, y0);
  }

  /** Middle of the upper side of an object. */
  topOf(id: number): Vector3 | null {
    const box = this.bounds([id]);
    return box.isEmpty() ? null : box.getCenter(new Vector3()).setZ(box.max.z);
  }

  /** Show everything if this new object is not completely in the picture. */
  reveal(id: number): void {
    this.added = id;
  }

  private checkAdded(): void {
    const o = this.added === null ? undefined : this.items.get(this.added)?.obj;
    if (!o) return; // the scene with the new object is still on its way
    const parts = [...subtree(get().scene.objects, o.id)];
    const files = parts.map((id) => this.items.get(id)?.obj.geometry?.asset);
    if (!files.every((f) => !f || loadedAsset(f))) return;
    this.added = null;
    const { min, max } = this.bounds(parts);
    this.camera.updateMatrixWorld();
    const inside = [min.x, max.x].every((x) =>
      [min.y, max.y].every((y) =>
        [min.z, max.z].every((z) => {
          const p = new Vector3(x, y, z).project(this.camera);
          return Math.abs(p.x) < 1 && Math.abs(p.y) < 1 && p.z < 1;
        }),
      ),
    );
    if (!inside) this.fit();
  }

  /** Upper side of what stands there, or the floor. */
  private surfaceAt(x: number, y: number): { at: Vector3; on: number } {
    this.raycaster.set(new Vector3(x, y, 50_000), new Vector3(0, 0, -1));
    const found = this.cast(true);
    const z = Math.round((found?.hit.point.z ?? 0) * 1000) / 1000;
    return { at: new Vector3(x, y, z), on: found?.id ?? WORLD };
  }

  private updateShadow(): void {
    const box = this.bounds();
    if (box.isEmpty()) return;
    const { center, radius } = box.getBoundingSphere(new Sphere());
    this.sun.target.position.copy(center);
    this.sun.position.copy(center).add(new Vector3(0.45, -0.7, 1.5).multiplyScalar(radius * 1.5));
    const c = this.sun.shadow.camera;
    c.left = c.bottom = -radius;
    c.right = c.top = radius;
    c.near = 1;
    c.far = radius * 5;
    c.updateProjectionMatrix();
  }

  // ---------------------------------------------------------------- drawing

  private frame = (): void => {
    if (this.stopped) return;
    requestAnimationFrame(this.frame);
    if (isMoving() && this.showMotion()) this.dirty = true;
    if (this.added !== null) this.checkAdded();
    if (this.pointer.moved) {
      this.pointer.moved = false;
      if (get().pick) this.showFace(this.faceUnderPointer());
    }
    if (this.orbit.update()) this.dirty = true;
    if (!this.dirty) return;
    this.dirty = false;
    const distance = this.camera.position.distanceTo(this.orbit.target);
    this.camera.near = Math.max(distance / 200, 2);
    this.camera.far = distance * 10 + 50_000;
    this.camera.updateProjectionMatrix();
    this.ground.setCenter(this.orbit.target.x, this.orbit.target.y, Math.max(distance * 3, 1500));
    this.renderer.clear();
    this.renderer.render(this.scene, this.camera);
    this.corner.render(this.renderer, this.camera);
  };
}

/** Small coordinate cross in the corner. */
function createCorner(): { render: (r: WebGLRenderer, view: PerspectiveCamera) => void } {
  const scene = new ThreeScene();
  const camera = new OrthographicCamera(-1.5, 1.5, 1.5, -1.5, 0.1, 10);
  const colors = { X: "#d13b3f", Y: "#23913f", Z: "#2f6fd6" };
  const points: Vector3[] = [];
  const shades: number[] = [];
  (Object.entries(colors) as [string, string][]).forEach(([name, color], k) => {
    const end = new Vector3().setComponent(k, 1);
    points.push(new Vector3(), end);
    const c = new Color(color);
    shades.push(c.r, c.g, c.b, c.r, c.g, c.b);
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 64;
    const g = canvas.getContext("2d") as CanvasRenderingContext2D;
    g.fillStyle = color;
    g.font = "600 44px system-ui, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(name, 32, 34);
    const label = new Sprite(new SpriteMaterial({ map: new CanvasTexture(canvas), depthTest: false }));
    label.position.copy(end).multiplyScalar(1.24);
    label.scale.setScalar(0.52);
    scene.add(label);
  });
  const lines = new BufferGeometry().setFromPoints(points);
  lines.setAttribute("color", new BufferGeometry().setFromPoints(chunks(shades)).getAttribute("position"));
  scene.add(new LineSegments(lines, new LineBasicMaterial({ vertexColors: true, linewidth: 2 })));
  return {
    render(renderer, view) {
      view.getWorldDirection(camera.position).multiplyScalar(-4);
      camera.up.copy(view.up);
      camera.quaternion.copy(view.quaternion);
      const size = renderer.getSize(new Vector2());
      renderer.setViewport(8, 8, 84, 84);
      renderer.clearDepth();
      renderer.render(scene, camera);
      renderer.setViewport(0, 0, size.x, size.y);
    },
  };
}

function chunks(values: number[]): Vector3[] {
  const result: Vector3[] = [];
  for (let k = 0; k < values.length; k += 3) result.push(new Vector3().fromArray(values, k));
  return result;
}
