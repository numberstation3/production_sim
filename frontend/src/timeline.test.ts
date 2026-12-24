import { expect, test } from "vitest";
import { clusters, cyclesOf, inRange, moved, ticks, timeIn, zoomed } from "./timeline";

test("ticks are round and fit into the width", () => {
  expect(ticks([0, 10], 800)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  expect(ticks([12.3, 13.1], 400)).toEqual([12.4, 12.6, 12.8, 13]);
  expect(ticks([0, 600], 800)).toEqual([0, 60, 120, 180, 240, 300, 360, 420, 480, 540, 600]);
  expect(ticks([0, 10], 0)).toEqual([]);
});

test("a cycle goes from one start to the next", () => {
  expect(cyclesOf([1, 5, 8])).toEqual([
    [1, 5],
    [5, 8],
  ]);
  expect(cyclesOf([1])).toEqual([]);
});

test("time in a range counts only the part inside", () => {
  const spans: [number, number][] = [
    [0, 2],
    [3, 5],
    [8, 9],
  ];
  expect(timeIn(spans, [1, 4])).toBe(2);
  expect(inRange(spans, [1, 4])).toHaveLength(2);
});

test("zoom keeps the time under the pointer and stays in the recording", () => {
  expect(zoomed([0, 10], 0.5, 4, 10)).toEqual([2, 7]);
  expect(zoomed([2, 7], 4, 4, 10)).toEqual([0, 10]);
  expect(zoomed([0, 10], 0.0001, 0, 10)).toEqual([0, 0.1]);
  expect(moved([2, 4], 100, 10)).toEqual([8, 10]);
  expect(moved([2, 4], -100, 10)).toEqual([0, 2]);
});

test("close events share a mark", () => {
  const found = clusters([1, 2, 30, 31, 60], (e) => e, 10);
  expect(found.map((c) => c.events)).toEqual([[1, 2], [30, 31], [60]]);
});
