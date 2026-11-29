import { expect, it } from "vitest";
import { addOn, date, money, sentence } from "./format";

it("formats money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0.5)).toBe("$0.50");
});

it("formats dates without shifting the day", () => {
  expect(date("2026-06-24")).toBe("Jun 24, 2026");
});

it("turns codes into words", () => {
  expect(sentence("emergency_medical")).toBe("Emergency medical");
  expect(addOn("pre_existing_waiver")).toBe("Pre-Existing Condition Waiver");
  expect(addOn("new_add_on")).toBe("New add on");
});
