import { expect, test } from "vitest";
import { when } from "./dates";

const now = new Date(2026, 11, 24, 0, 30);

test.each([
  [new Date(2026, 11, 24, 0, 5), "heute 00:05"],
  [new Date(2026, 11, 23, 23, 59), "gestern 23:59"],
  [new Date(2026, 11, 23, 0, 0), "gestern 00:00"],
  [new Date(2026, 11, 22, 23, 59), "22.12.2026"],
  [new Date(2025, 11, 24, 0, 30), "24.12.2025"],
])("%s", (date, text) => expect(when(date.getTime() / 1000, now)).toBe(text));

test("the day after the change of the clocks", () => {
  expect(when(new Date(2026, 9, 24, 12).getTime() / 1000, new Date(2026, 9, 25, 12))).toBe("gestern 12:00");
});
