import { expect, test } from "vitest";
import { calculate } from "./calculate";

test.each([
  ["12", 12],
  ["3,5", 3.5],
  [".5", 0.5],
  ["-20", -20],
  ["120+35/2", 137.5],
  ["2*(3+4)-1", 13],
  ["-(3,5 * 2)", -7],
  ["10 - 4 - 3", 3],
  ["2*-3", -6],
])("%s", (text, value) => expect(calculate(text)).toBeCloseTo(value));

test.each(["", "abc", "1+", "(1", "1 2", "1/0", "1..2", "alert(1)", "2)"])("„%s“ is not valid", (text) =>
  expect(calculate(text)).toBeNull(),
);
