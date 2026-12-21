import { describe, expect, it } from "vitest";
import { campaign } from "../test/fixtures";
import { summarise } from "./campaignStats";
import { greeting } from "./greeting";

describe("greeting", () => {
  it.each([
    [0, "Good morning"],
    [11, "Good morning"],
    [12, "Good afternoon"],
    [17, "Good afternoon"],
    [18, "Good evening"],
    [23, "Good evening"],
  ])("at %i:00 says %s", (hour, text) => {
    expect(greeting(new Date(2026, 11, 19, hour, 30))).toBe(text);
  });
});

describe("summarise", () => {
  it("totals campaigns, sent and failed messages", () => {
    const stats = summarise([
      campaign({ sent: 10, failed: 2 }),
      campaign({ id: "c2", sent: 5, failed: 0 }),
    ]);

    expect(stats.map((s) => [s.label, s.value])).toEqual([
      ["Campaigns", 2],
      ["Messages sent", 15],
      ["Failed sends", 2],
    ]);
  });

  it("is all zeros with no campaigns", () => {
    expect(summarise([]).map((s) => s.value)).toEqual([0, 0, 0]);
  });
});
