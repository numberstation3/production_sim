// Three.js objects for the objects of the scene, in the frame of the object

import {
  AxesHelper,
  BoxGeometry,
  BufferGeometry,
  CylinderGeometry,
  EdgesGeometry,
  Float32BufferAttribute,
  Group,
  LineBasicMaterial,
  LineSegments,
  type Material,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  type Object3D,
  SphereGeometry,
  Vector3,
} from "three";
import { field } from "../camera";
import { poseToMatrix } from "../math";
import type { Camera, Face, Geometry, Magazine, Obj, Sensor } from "../types";
import { facesOf, loadAsset, loadedAsset } from "./assets";

export type Look = "normal" | "selected" | "collision";

export const ACCENT = "#0f8a8f";
const DEFAULT = "#b9c1c9";
const CASE = "#3b4148"; // housing of a sensor or a camera

// ------------------------------------------------------------------ materials

const materials = new Map<string, Material>();

function cached<T extends Material>(key: string, make: () => T): T {
  let m = materials.get(key);
  if (!m) materials.set(key, (m = make()));
  return m as T;
}

const EMISSIVE = { normal: "#000000", selected: "#0b5c60", collision: "#c01818" };

const surface = (color: string | null, look: Look) =>
  cached(`surface ${color} ${look}`, () => {
    return new MeshStandardMaterial({
      color: look === "collision" ? "#ff8a80" : (color ?? "#ffffff"),
      vertexColors: color === null,
      roughness: 0.62,
      metalness: 0.08,
      emissive: EMISSIVE[look],
      emissiveIntensity: look === "collision" ? 0.55 : 0.4,
      polygonOffset: true, // lets the edges win
      polygonOffsetFactor: 1,
      polygonOffsetUnits: 1,
    });
  });

const edge = (look: Look) =>
  cached(`edge ${look}`, () => {
    const color = look === "selected" ? ACCENT : look === "collision" ? "#8f1010" : "#1c2733";
    return new LineBasicMaterial({ color, transparent: true, opacity: look === "normal" ? 0.42 : 1 });
  });

const HIDDEN = new MeshBasicMaterial({ visible: false }); // only for the mouse

const glow = (color: string, opacity: number) =>
  cached(`glow ${color} ${opacity}`, () => {
    return new MeshBasicMaterial({ color, transparent: opacity < 1, opacity, depthWrite: opacity === 1 });
  });

/** Show selection and collision. */
export function setLook(body: Object3D, look: Look): void {
  body.traverse((o) => {
    if (o.userData.color !== undefined) (o as Mesh).material = surface(o.userData.color, look);
    else if (o.userData.edge) (o as LineSegments).material = edge(look);
  });
}

/** Colour of a sensor. */
export function setDetect(body: Object3D, on: boolean): void {
  const color = on ? "#1fa34a" : "#e5484d";
  body.traverse((o) => {
    if (o.userData.light) (o as Mesh).material = glow(color, o.userData.light);
  });
}

// ------------------------------------------------------------------ bodies

/** The key changes when the body has to be built again. */
export const bodyKey = (o: Obj) =>
  JSON.stringify([
    o.geometry,
    o.sensor && [o.sensor.type, o.sensor.length, o.sensor.size, o.sensor.removes],
    o.camera && field(o.camera),
    o.magazine,
  ]);

/** Free the memory on the graphics card. The triangles of a file stay, all its copies share them. */
export function disposeBody(body: Object3D): void {
  body.traverse((o) => {
    if (o instanceof AxesHelper) o.dispose();
    else if (!o.userData.file) (o as Partial<Mesh>).geometry?.dispose();
  });
}

export function buildBody(o: Obj, changed: () => void): Object3D {
  const group = new Group();
  if (o.geometry) group.add(geometryBody(o.geometry, changed));
  if (o.sensor) group.add(sensorBody(o.sensor));
  if (o.camera) group.add(cameraBody(o.camera, o.geometry === null));
  if (o.magazine) group.add(magazineBody(o.magazine));
  if (!group.children.length) group.add(frameBody());
  return group;
}

function geometryBody(g: Geometry, changed: () => void): Object3D {
  const holder = new Group();
  holder.matrixAutoUpdate = false;
  poseToMatrix(g.offset, holder.matrix);
  if (g.type !== "mesh") {
    holder.add(g.type === "box" ? boxBody(g) : g.type === "rope" ? ropeBody(g) : cylinderBody(g));
    return holder;
  }
  const add = () => {
    const node = loadedAsset(g.asset)?.node(g.node);
    if (!node) return;
    node.traverse((o) => {
      o.userData.file = true;
      if ((o as Mesh).isMesh) {
        o.userData.color = g.color;
        o.castShadow = o.receiveShadow = true;
      } else if ((o as LineSegments).isLineSegments) {
        o.userData.edge = true;
        o.raycast = () => {};
      }
    });
    holder.add(node);
    holder.updateMatrixWorld(true);
  };
  if (loadedAsset(g.asset)) add();
  else {
    loadAsset(g.asset).then(
      () => {
        add();
        changed();
      },
      () => {}, // the object stays without a body
    );
  }
  return holder;
}

function solid(geometry: BufferGeometry, color: string | null, faces: Face[]): Object3D {
  const mesh = new Mesh(geometry);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.userData.color = color ?? DEFAULT;
  facesOf.set(geometry, faces);
  const lines = new LineSegments(new EdgesGeometry(geometry, 30));
  lines.userData.edge = true;
  lines.raycast = () => {};
  const group = new Group();
  group.add(mesh, lines);
  return group;
}

function boxBody(g: Geometry): Object3D {
  const [x, y, z] = g.size;
  const sides: [Face["d"], Face["p"]][] = [
    [[1, 0, 0], [x / 2, 0, z / 2]],
    [[-1, 0, 0], [-x / 2, 0, z / 2]],
    [[0, 1, 0], [0, y / 2, z / 2]],
    [[0, -1, 0], [0, -y / 2, z / 2]],
    [[0, 0, 1], [0, 0, z]],
    [[0, 0, -1], [0, 0, 0]],
  ];
  const faces = sides.map(([d, p], k): Face => ({ first: 2 * k, count: 2, kind: "plane", p, d, r: 0 }));
  return solid(new BoxGeometry(x, y, z).translate(0, 0, z / 2), g.color, faces);
}

const SEGMENTS = 48;

function cylinderBody(g: Geometry): Object3D {
  const [d, , h] = g.size;
  const geometry = new CylinderGeometry(d / 2, d / 2, h, SEGMENTS).rotateX(Math.PI / 2).translate(0, 0, h / 2);
  const side = 2 * SEGMENTS;
  return solid(geometry, g.color, [
    { first: 0, count: side, kind: "cylinder", p: [0, 0, h / 2], d: [0, 0, 1], r: d / 2 },
    { first: side, count: SEGMENTS, kind: "plane", p: [0, 0, h], d: [0, 0, 1], r: 0 },
    { first: side + SEGMENTS, count: SEGMENTS, kind: "plane", p: [0, 0, 0], d: [0, 0, -1], r: 0 },
  ]);
}

/** One millimetre long along Z, the view stretches it with stretchRope. */
function ropeBody(g: Geometry): Object3D {
  const r = g.size[0] / 2;
  const mesh = new Mesh(new CylinderGeometry(r, r, 1, 8).rotateX(Math.PI / 2).translate(0, 0, 0.5));
  mesh.castShadow = true;
  mesh.userData = { color: g.color ?? DEFAULT, rope: true };
  return mesh;
}

const Z = new Vector3(0, 0, 1);

/** Let a rope end at a point in the frame of its object. */
export function stretchRope(body: Object3D, end: Vector3): void {
  body.traverse((o) => {
    if (!o.userData.rope) return;
    const length = end.length();
    if (length > 1e-6) o.quaternion.setFromUnitVectors(Z, end.clone().divideScalar(length));
    o.scale.set(1, 1, Math.max(length, 1e-3));
    o.updateMatrixWorld(true);
  });
}

function sensorBody(s: Sensor): Object3D {
  const group = new Group();
  const light = (geometry: BufferGeometry, opacity: number) => {
    const mesh = new Mesh(geometry);
    mesh.userData.light = opacity;
    group.add(mesh);
  };
  if (s.type === "beam") {
    const beam = (r: number) => {
      return new CylinderGeometry(r, r, s.length, 8).rotateZ(-Math.PI / 2).translate(s.length / 2, 0, 0);
    };
    light(beam(0.9), 0.75);
    group.add(new Mesh(beam(8), HIDDEN));
    const housing = new Mesh(new BoxGeometry(16, 18, 30).translate(-8, 0, 0));
    housing.userData.color = CASE;
    group.add(housing);
    light(new SphereGeometry(3, 12, 8).translate(-8, 0, 15), 1);
    return group;
  }
  const geometry = new BoxGeometry(...s.size);
  const box = new Mesh(geometry);
  if (s.removes) box.material = glow("#7a68c4", 0.16);
  else box.userData.light = 0.14;
  const lines = new LineSegments(new EdgesGeometry(geometry));
  lines.userData.edge = true;
  lines.raycast = () => {};
  group.add(box, lines);
  return group;
}

/** What a camera sees up to its working distance. Without a body of its own it gets a housing behind the origin. */
function cameraBody(c: Camera, housing: boolean): Object3D {
  const group = new Group();
  const add = (geometry: BufferGeometry, color: string) => {
    const mesh = new Mesh(geometry);
    mesh.castShadow = true;
    mesh.userData.color = color;
    group.add(mesh);
  };
  if (housing) {
    add(new BoxGeometry(29, 29, 42).translate(0, 0, -51), CASE);
    add(new CylinderGeometry(14, 14, 30, 32).rotateX(Math.PI / 2).translate(0, 0, -15), "#1d2126");
    add(new BoxGeometry(9, 2, 26).translate(0, -15.5, -51), ACCENT); // on its upper side, Y points down
  }
  const { x, y } = field(c);
  const z = c.distance;
  const corners = [x[0], y[0], x[1], y[0], x[1], y[1], x[0], y[1]] as number[];
  const points: number[] = [];
  const line = (...ends: number[]) => points.push(...ends);
  for (let k = 0; k < 8; k += 2) {
    const [a, b] = [corners[k] as number, corners[k + 1] as number];
    line(0, 0, 0, a, b, z);
    line(a, b, z, corners[(k + 2) % 8] as number, corners[(k + 3) % 8] as number, z);
  }
  // a small roof over the upper side of the picture
  const [middle, size] = [(x[0] + x[1]) / 2, (x[1] - x[0]) * 0.06];
  const [low, high] = [y[0] - 0.4 * size, y[0] - 1.5 * size];
  line(middle - size, low, z, middle, high, z);
  line(middle, high, z, middle + size, low, z);
  line(middle + size, low, z, middle - size, low, z);
  const geometry = new BufferGeometry().setAttribute("position", new Float32BufferAttribute(points, 3));
  const lines = new LineSegments(geometry);
  lines.userData.edge = true;
  lines.raycast = () => {};
  group.add(lines);
  return group;
}

/** Outlines of the places. */
function magazineBody(m: Magazine): Object3D {
  const [a, b] = [Math.abs(m.dx || 40) * 0.42, Math.abs(m.dy || 40) * 0.42];
  const points: number[] = [];
  const corners = [-a, -b, a, -b, a, b, -a, b];
  for (let k = 0; k < m.nx * m.ny * m.nz; k++) {
    const x = (k % m.nx) * m.dx;
    const y = (Math.floor(k / m.nx) % m.ny) * m.dy;
    const z = Math.floor(k / (m.nx * m.ny)) * m.dz;
    for (let c = 0; c < 4; c++) {
      for (const n of [c, (c + 1) % 4]) {
        points.push(x + (corners[2 * n] as number), y + (corners[2 * n + 1] as number), z);
      }
    }
  }
  const geometry = new BufferGeometry().setAttribute("position", new Float32BufferAttribute(points, 3));
  const lines = new LineSegments(geometry, cached("places", () => new LineBasicMaterial({ color: ACCENT })));
  lines.raycast = () => {};
  const [x, y] = [(m.nx - 1) * m.dx, (m.ny - 1) * m.dy];
  const area = new BoxGeometry(Math.abs(x) + 2 * a, Math.abs(y) + 2 * b, 2).translate(x / 2, y / 2, 0);
  const group = new Group();
  group.add(lines, new Mesh(area, HIDDEN));
  return group;
}

/** An object without a body is shown as its frame. */
function frameBody(): Object3D {
  const axes = new AxesHelper(35);
  axes.raycast = () => {};
  const group = new Group();
  group.add(axes, new Mesh(new SphereGeometry(9, 8, 6), HIDDEN));
  return group;
}

/** Triangles of a surface, slightly in front of it. */
export function faceMesh(mesh: Mesh, face: Face): Mesh {
  const position = mesh.geometry.getAttribute("position");
  const index = mesh.geometry.getIndex();
  const points: number[] = [];
  for (let k = 3 * face.first; k < 3 * (face.first + face.count); k++) {
    const i = index ? index.getX(k) : k;
    points.push(position.getX(i), position.getY(i), position.getZ(i));
  }
  const geometry = new BufferGeometry().setAttribute("position", new Float32BufferAttribute(points, 3));
  const material = cached("picked face", () => {
    return new MeshBasicMaterial({ color: "#ffb020", transparent: true, opacity: 0.75, side: 2, depthTest: false });
  });
  const result = new Mesh(geometry, material);
  result.matrixAutoUpdate = false;
  result.matrix = new Matrix4().copy(mesh.matrixWorld);
  result.renderOrder = 5;
  return result;
}
