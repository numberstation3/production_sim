import type { Params, Pose, Recording, RecordingInfo, Sketch, Template } from "./types";

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const raw = body instanceof Blob;
  const response = await fetch(`/api/${path}`, {
    method,
    headers: body === undefined || raw ? {} : { "Content-Type": "application/json" },
    body: raw ? body : body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new Error("Der Simulator antwortet nicht. Läuft das Backend noch?");
  });
  if (!response.ok) {
    const detail = await response
      .json()
      .then((r: { detail?: unknown }) => r.detail)
      .catch(() => null);
    throw new Error(typeof detail === "string" ? detail : `Fehler ${response.status} bei ${path}`);
  }
  return response;
}

const request = async <T>(method: string, path: string, body?: unknown): Promise<T> =>
  (await send(method, path, body)).json();

export interface ProjectInfo {
  name: string;
  saved: number; // seconds since 1970
}

export interface ImportResult {
  asset: string;
  triangles: number;
  min: [number, number, number];
  max: [number, number, number];
}

const post = <T = null>(path: string, body: unknown = {}) => request<T>("POST", path, body);
const project = (name: string) => `projects/${encodeURIComponent(name)}`;

export const api = {
  projects: () => request<{ projects: ProjectInfo[]; folder: string }>("GET", "projects"),
  createProject: (name: string) => post("projects", { name }),
  openProject: (name: string) => post(`${project(name)}/open`),
  copyProject: (source: string, name: string) => post(`${project(source)}/copy`, { name }),
  renameProject: (old: string, name: string) => request<null>("PATCH", project(old), { name }),
  /** Move it to the trash, the answer is its new place. */
  deleteProject: (name: string) => request<string>("DELETE", project(name)),
  projectFile: async (name: string) => (await send("GET", `${project(name)}/file`)).blob(),
  /** Open a project from a file, the answer is its name. */
  loadProject: (file: File) => post<string>(`projects/file?name=${encodeURIComponent(file.name)}`, file),
  openDemo: (kind: string) => post(`demo/${kind}`),
  templates: () => request<Template[]>("GET", "templates"),
  /** Drawing with these dimensions, fails with a text if they do not fit together. */
  sketch: (kind: string, params: Params) => post<Sketch | null>(`templates/${kind}/sketch`, params),

  insertTemplate: (kind: string, params: Params, parent: number, pose: Pose | null) =>
    post<number>("objects/template", { kind, params, parent, pose }),
  insertAsset: (asset: string, split: "one" | "parts", parent: number, pose: Pose) =>
    post<number>("objects/asset", { asset, split, parent, pose }),
  /** Nested fields are merged, so only the changed ones are needed. */
  patch: (id: number, changes: object, keepWorld = false) =>
    request<null>("PATCH", `objects/${id}?keep_world=${keepWorld}`, changes),
  /** Several objects in one step. */
  patchAll: (changes: Record<number, object>) => request<null>("PATCH", "objects", changes),
  remove: (id: number) => request<null>("DELETE", `objects/${id}`),
  duplicate: (id: number) => post<number>(`objects/${id}/duplicate`),
  split: (id: number) => post(`objects/${id}/split`),
  moveOrigin: (id: number, frame: Pose, withAxis = false) =>
    post(`objects/${id}/origin`, { frame, with_axis: withAxis }),
  changeTemplate: (id: number, params: Params) => post(`objects/${id}/template`, params),
  relativePose: (id: number, to: number) => request<Pose>("GET", `objects/${id}/pose?to=${to}`),
  patchScene: (changes: object) => request<null>("PATCH", "scene", changes),
  undo: () => post("undo"),
  redo: () => post("redo"),

  importFile: (file: File, scale: number) =>
    request<ImportResult>("POST", `assets?name=${encodeURIComponent(file.name)}&scale=${scale}`, file),

  setLive: (on: boolean) => post("live", { on }),
  reset: () => post("reset"),
  axes: () => request<{ id: number; name: string; unit: string }[]>("GET", "ads/axes"),
  symbols: () => request<{ name: string; type: string; comment: string }[]>("GET", "ads/symbols"),
  reconnect: () => post("ads/reconnect"),

  record: (on: boolean) => post<string | null>("recording", { on }),
  recordings: () => request<RecordingInfo[]>("GET", "recordings"),
  recording: (name: string) => request<Recording>("GET", `recordings/${name}`),
  recordingFrames: async (name: string) => (await fetch(`/api/recordings/${name}/frames`)).arrayBuffer(),
  removeRecording: (name: string) => request<null>("DELETE", `recordings/${name}`),
};
