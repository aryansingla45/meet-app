import { describe, expect, it } from "vitest";
import { parseSchedulingRequest } from "./nlu.js";
import { findConflicts } from "./conflicts.js";

describe("parseSchedulingRequest (regex fallback)", () => {
  it("parses a timed meeting request", async () => {
    const intent = await parseSchedulingRequest(
      "Schedule 1 hour meeting tomorrow at 2pm",
      "America/New_York",
    );
    expect(intent.intent).toBe("schedule");
    expect(intent.durationMinutes).toBe(60);
    expect(intent.startTime).toBeTruthy();
    expect(intent.endTime).toBeTruthy();
  });

  it("detects focus blocks", async () => {
    const intent = await parseSchedulingRequest(
      "Block 4 hours tomorrow for Q3 planning",
      "UTC",
    );
    expect(intent.intent).toBe("focus_block");
    expect(intent.durationMinutes).toBe(240);
  });
});

describe("findConflicts query shape", () => {
  it("exports findConflicts function", () => {
    expect(typeof findConflicts).toBe("function");
  });
});
