import { type RefObject, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { State } from "./motion";
import { shownMotion, useStore } from "./store";
import type { Obj } from "./types";

const listeners = new Set<() => void>();
let seen = 0;
let ticks = 0;
let timer = 0;

/** Numbers in the panels follow the motion eight times a second, that is enough to read. */
function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  timer ||= window.setInterval(() => {
    const version = shownMotion().version;
    if (version === seen) return;
    seen = version;
    ticks++;
    for (const l of listeners) l();
  }, 125);
  return () => {
    listeners.delete(listener);
    if (!listeners.size) {
      clearInterval(timer);
      timer = 0;
    }
  };
}

export const useMotionTick = () => useSyncExternalStore(subscribe, () => ticks);

/** Present state of an object, undefined if there is none. */
export function useState3D(id: number): State | undefined {
  useMotionTick();
  return shownMotion().states.get(id);
}

export const useMoving = () => useStore((s) => s.status.live || s.playback !== null);

export const useSelected = (): Obj | undefined =>
  useStore((s) => (s.selection === null ? undefined : s.byId.get(s.selection)));

/** Load something once and again when one of the values changes. */
export function useLoaded<T>(load: () => Promise<T>, empty: T, dependencies: unknown[]): T {
  const [value, setValue] = useState(empty);
  // biome-ignore lint: the caller names the dependencies
  useEffect(() => {
    let valid = true;
    load().then(
      (v) => valid && setValue(v),
      () => valid && setValue(empty),
    );
    return () => {
      valid = false;
    };
  }, dependencies);
  return value;
}

/** Present width of an element. */
export function useWidth<T extends HTMLElement>(): [RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

