// The data model of the backend, see backend/prodsim/model.py

export interface Pose {
  x: number;
  y: number;
  z: number;
  u: number;
  v: number;
  w: number;
}

export type Vec3 = [number, number, number];

export interface Geometry {
  type: "mesh" | "box" | "cylinder" | "rope"; // rope: line to the origin of the parent
  asset: string;
  node: number;
  size: Vec3;
  color: string | null;
  offset: Pose;
}

export interface AxisLink {
  source: "nc" | "plc";
  name: string;
  actual: boolean;
}

export interface Axis {
  type: "rot" | "lin";
  dir: Vec3;
  scale: number;
  offset: number;
  min: number | null;
  max: number | null;
  at_min: string; // BOOL symbols in the PLC, TRUE at this end
  at_max: string;
  speed: number;
  value: number;
  link: AxisLink | null;
}

export const unitOf = (axis: Axis) => (axis.type === "rot" ? "°" : "mm");

export interface Sensor {
  type: "beam" | "zone";
  length: number;
  size: Vec3;
  types: string[];
  removes: boolean;
  symbol: string;
  invert: boolean;
}

/** Z of the object is the viewing direction, in the picture X points to the right and Y down. */
export interface Camera {
  width: number; // px
  height: number;
  pixel: number; // size of a pixel in µm
  fx: number; // px
  fy: number;
  cx: number;
  cy: number;
  distortion: [number, number, number, number, number]; // k1, k2, p1, p2, k3
  mono: boolean;
  fps: number;
  exposure: number;
  light: number;
  noise: number;
  distance: number; // working distance in mm
  port: number;
}

export interface Mount {
  to: string;
  pose: Pose;
  tol_mm: number;
  tol_deg: number;
}

export interface Magazine {
  nx: number;
  ny: number;
  nz: number;
  dx: number;
  dy: number;
  dz: number;
  pool: number;
  auto: boolean;
  delay: number;
  part_type: string;
  geometry: Geometry | null;
  mount: Mount | null;
  part_pose: Pose;
}

export type Params = Record<string, number | boolean>;

export interface Obj {
  id: number;
  name: string;
  parent: number;
  pose: Pose;
  ptype: string;
  ref: number;
  stock_of: number | null;
  visible: boolean;
  collide: boolean;
  geometry: Geometry | null;
  axis: Axis | null;
  sensor: Sensor | null;
  camera: Camera | null;
  magazine: Magazine | null;
  mount: Mount | null;
  template: { kind: string; params: Params; ids: number[]; asset: string } | null;
}

export interface AdsConfig {
  enabled: boolean;
  ip: string;
  net_id: string;
  local_net_id: string;
  nc_port: number;
  plc_port: number;
  gvl: string;
  cycle_ms: number;
}

export interface Scene {
  objects: Obj[];
  collision: boolean;
  collision_ignore: [string, string][];
  ads: AdsConfig;
  demo: string; // kind of the demo project, its stand-in answers at 127.0.0.1
}

export interface Step {
  title: string;
  state: "wait" | "ok" | "info" | "error";
  text: string;
  hint: string;
}

export interface Status {
  live: boolean;
  recording: boolean;
  period: number; // ms
  work: number; // ms
  note: string; // from the stand-in of a demo project
  plc: boolean; // the PLC gives the commands, so nothing can be attached by hand
  cameras: Record<string, { fps: number; error: string }>; // by object
  camera_note: string; // if the process of the cameras does not run
  ads: {
    online: boolean;
    steps: Step[];
    duration: number; // ms
    lost: { time: number; text: string } | null; // last interruption, time in seconds since 1970
    errors: Record<string, string>; // by object
    raw: Record<string, number>; // values of the linked axes by object
  };
}

export interface TemplateParam {
  name: string;
  type: "number" | "integer" | "boolean";
  title: string;
  default: number | boolean;
  hint: string;
  unit: string;
  symbol: string; // its name in the sketch
  extra: boolean; // only the simulator needs it, TwinCAT does not know it
  min: number | null;
  max: number | null;
  step: number | null; // only multiples of it
}

/** Line drawing of a kinematic with its dimensions and axes. */
export interface Sketch {
  width: number;
  height: number;
  size: [number, number]; // room on the floor in mm
  paths: { look: string; d: string }[];
  dots: [number, number][];
  texts: { look: string; text: string; x: number; y: number }[];
}

export interface Template {
  kind: string;
  title: string;
  group: string;
  hint: string;
  tc_type: string; // name of the kinematic in TwinCAT, empty for simple devices
  tc_function: string; // its product, for example TF5112
  note: string; // what the manual of TwinCAT leaves open
  params: TemplateParam[];
  sketch: Sketch | null; // with the default dimensions
}

/** time, kind, object, other object */
export type SimEvent = [number, string, number, number];

/** begin, end, other object */
export type Span = [number, number, number?];

export interface Row {
  id: number;
  kind: "axis" | "sensor" | "part";
  group?: number;
  spans: Span[];
}

export interface RecordingInfo {
  name: string;
  duration: number;
  cycles: number[];
}

export interface Recording extends RecordingInfo {
  collisions: [number, number, number][];
  names: Record<string, string>;
  rows: Row[];
}

/** A surface that can be picked, in the frame of its mesh. */
export interface Face {
  first: number;
  count: number;
  kind: "plane" | "cylinder";
  p: Vec3;
  d: Vec3;
  r: number;
}

export const WORLD = 0;

export const partType = (o: Obj) => o.ptype || o.name;
