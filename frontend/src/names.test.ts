import { expect, test } from "vitest";
import { continued } from "./names";

test.each([
  ["Roboter A1", ["Roboter A1", "Roboter A2", "Roboter A3"]],
  ["Achse 09", ["Achse 09", "Achse 10", "Achse 11"]],
  ["GVL.stR2.aPos[1]", ["GVL.stR2.aPos[1]", "GVL.stR2.aPos[2]", "GVL.stR2.aPos[3]"]],
  ["Förderer", []],
])("%s", (first, names) => expect(continued(first, 3)).toEqual(names));

test("known names decide which number is counted", () => {
  const known = ["J1 Roboter 2", "J2 Roboter 2", "J3 Roboter 2"];
  expect(continued("J1 Roboter 2", 3, known)).toEqual(known);
  expect(continued("J1 Roboter 2", 3)).toEqual(["J1 Roboter 2", "J1 Roboter 3", "J1 Roboter 4"]);
});
