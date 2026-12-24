import type { IconName } from "./components/icons";
import type { Obj, Template } from "./types";

const TEMPLATE_ICONS: Record<string, IconName> = {
  linear: "linear",
  rotary: "rotary",
  gripper: "gripper",
  table: "table",
  box: "cube",
  cylinder: "cylinder",
  frame: "frame",
  magazine: "magazine",
  sink: "sink",
  beam: "sensor",
  zone: "zone",
  camera: "camera",
  h_bot: "portal",
  five_axes_2: "portal",
  five_axes_3: "portal",
};

// the other kinematics of TwinCAT by the beginning of their names
const FAMILY_ICONS: [string, IconName][] = [
  ["delta", "delta"],
  ["tripod", "delta"],
  ["two_", "delta"],
  ["cable", "rope"],
  ["stewart", "platform"],
  ["pillar", "platform"],
];

export const templateIcon = (kind: string): IconName =>
  TEMPLATE_ICONS[kind] ?? FAMILY_ICONS.find(([start]) => kind.startsWith(start))?.[1] ?? "robot";

/** Icon and word for what an object is. */
export function kindOf(o: Obj, templates: Template[]): [IconName, string] {
  if (o.template) {
    const { kind } = o.template;
    return [templateIcon(kind), templates.find((t) => t.kind === kind)?.title ?? "Vorlage"];
  }
  if (o.camera) return ["camera", "Kamera"];
  if (o.sensor?.removes) return ["sink", "Teilesenke"];
  if (o.sensor) return o.sensor.type === "beam" ? ["sensor", "Lichtschranke"] : ["zone", "Bereichssensor"];
  if (o.magazine) return ["magazine", "Magazin"];
  if (o.axis) return o.axis.type === "rot" ? ["rotary", "Drehachse"] : ["linear", "Linearachse"];
  if (o.geometry?.type === "rope") return ["rope", "Seil"];
  if (o.geometry?.type === "cylinder") return ["cylinder", "Zylinder"];
  if (o.geometry) return ["cube", "Körper"];
  return ["frame", "Koordinatensystem"];
}

/** Meaning of the error number of an object, the same as nError in the PLC. */
export const ERRORS: Record<number, string> = {
  1: "AttachedTo: Dieses Objekt gibt es nicht",
  2: "AttachedTo: Die Kette würde sich im Kreis schließen",
  3: "Die Achsstellung ist mit den Maßen der Kinematik nicht möglich",
  4: "Die Achse steht außerhalb von Minimum und Maximum",
};

/** Kinds of events that should not happen in a cell, see Event in backend/prodsim/sim.py */
export const WARNINGS = new Set(["collision", "unreachable", "below", "above"]);
