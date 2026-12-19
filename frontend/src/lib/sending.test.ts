import { describe, expect, it } from "vitest";
import { describeDuration, sendBlocker } from "./sending";

const ready = {
  hasUpload: true,
  validCount: 3,
  template: "Hi {{name}}",
  unknownPlaceholders: [] as string[],
  tooLong: 0,
  connected: true,
  alreadyStarted: false,
};

describe("sendBlocker", () => {
  it("allows sending when everything is ready", () => {
    expect(sendBlocker(ready)).toBeNull();
  });

  it.each([
    [{ alreadyStarted: true }, /has started/],
    [{ hasUpload: false }, /Upload your contacts/],
    [{ validCount: 0 }, /None of the uploaded contacts/],
    [{ template: "  " }, /Write a message template/],
    [{ unknownPlaceholders: ["order", "shoe"] }, /Remove \{\{order\}\}, \{\{shoe\}\}/],
    [{ tooLong: 2 }, /too long/],
    [{ connected: false }, /Connect WhatsApp/],
  ])("blocks with a reason when %o", (change, reason) => {
    expect(sendBlocker({ ...ready, ...change })).toMatch(reason);
  });
});

describe("describeDuration", () => {
  it.each([
    [10, "under a minute"],
    [60, "about 1 minute"],
    [150, "about 3 minutes"],
    [3600, "about 1 hour"],
    [3600 * 2 + 600, "about 2 hours 10 min"],
  ])("%i seconds is %s", (seconds, text) => {
    expect(describeDuration(seconds)).toBe(text);
  });
});
