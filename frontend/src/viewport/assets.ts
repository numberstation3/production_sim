import { type BufferGeometry, type Object3D, type Mesh } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import type { Face } from "../types";

interface Info {
  name: string;
  nodes: { name: string; parent: number; mesh: number | null }[];
  faces: Face[][]; // by mesh
}

/** Surfaces of the bodies. Not in userData: three.js would copy that for every single object. */
export const facesOf = new WeakMap<BufferGeometry, Face[]>();

/** An imported file. Node k of its tree is the three.js object with the name n<k>. */
export class Asset {
  constructor(
    private root: Object3D,
    private info: Info,
  ) {
    root.traverse((o) => {
      const node = /^n(\d+)$/.exec(o.name);
      const mesh = node ? (info.nodes[Number(node[1])]?.mesh ?? null) : null;
      if (mesh === null) return;
      // the triangles are the object itself or its direct child
      for (const m of [o, ...o.children]) {
        if ((m as Mesh).isMesh && !/^n\d+$/.test(m === o ? "" : m.name)) {
          facesOf.set((m as Mesh).geometry, info.faces[mesh] ?? []);
        }
      }
    });
  }

  /** Copy of a node with everything below it, in its own frame. */
  node(k: number): Object3D | null {
    const found = this.root.getObjectByName(`n${k}`);
    if (!found) return null;
    const copy = found.clone(true);
    copy.position.set(0, 0, 0);
    copy.quaternion.identity();
    copy.scale.set(1, 1, 1);
    return copy;
  }

  dispose(): void {
    this.root.traverse((o) => (o as Partial<Mesh>).geometry?.dispose());
  }

  /** The node is an assembly that can be split. */
  isAssembly(k: number): boolean {
    const children = this.info.nodes.flatMap((n, i) => (n.parent === k ? [i] : []));
    return children.length > 1 || (children.length === 1 && this.isAssembly(children[0] as number));
  }
}

const loading = new Map<string, Promise<Asset>>();
const loaded = new Map<string, Asset>();
const loader = new GLTFLoader();

export function loadAsset(id: string): Promise<Asset> {
  let asset = loading.get(id);
  if (!asset) {
    asset = (async () => {
      const [info, glb] = await Promise.all([
        fetch(`/api/assets/${id}.json`).then((r) => r.json() as Promise<Info>),
        fetch(`/api/assets/${id}.glb`).then((r) => r.arrayBuffer()),
      ]);
      const result = new Asset((await loader.parseAsync(glb, "")).scene, info);
      loaded.set(id, result);
      return result;
    })();
    loading.set(id, asset);
    asset.catch(() => loading.delete(id));
  }
  return asset;
}

export const loadedAsset = (id: string) => loaded.get(id);

/** Forget all other files: each new dimension of a robot brings new bodies, and projects can be large. */
export function keepAssets(used: Set<string>): void {
  for (const [id, asset] of loaded) {
    if (used.has(id)) continue;
    asset.dispose();
    loaded.delete(id);
    loading.delete(id);
  }
}
