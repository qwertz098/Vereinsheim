import { describe, expect, it } from "vitest";

import { iso, lastDay } from "./dates";
import { eventDraft, eventPayload } from "./drafts";
import { photoMarkdown } from "./editing";
import { isFont } from "./fonts";
import { href } from "./types";

describe("website helpers", () => {
  it("builds addresses from paths of the structure", () => {
    expect(href("fussball/u12")).toBe("/fussball/u12");
    expect(href("")).toBe("/");
    expect(href(null)).toBe("/");
  });

  it("knows month lengths", () => {
    expect(lastDay(2028, 2)).toBe(29);
    expect(iso(2027, 3, 4)).toBe("2027-03-04");
  });

  it("sends no end time without a start time, and the attachment only when changed", () => {
    const d = { ...eventDraft(null, "2027-01-01"), title: "x", end_time: "20:00" };
    expect(eventPayload(d)).toMatchObject({ start_time: null, end_time: null, end_date: null });
    expect("attachment" in eventPayload(d)).toBe(false);
    expect(eventPayload({ ...d, attachment: "" })).toMatchObject({ attachment: "" });
  });

  it("accepts only bundled fonts", () => {
    expect(isFont("lora")).toBe(true);
    expect(isFont("comic-sans")).toBe(false);
  });

  it("escapes captions of photos put into a text (review 1, finding 14)", () => {
    expect(photoMarkdown("Team [U12] \\ final", 7)).toBe("![Team \\[U12\\] \\\\ final](photo:7)");
  });
});
