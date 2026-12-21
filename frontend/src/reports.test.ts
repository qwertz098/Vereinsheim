import { describe, expect, it, vi } from "vitest";

import { fetchFile } from "./api";
import { scale } from "./chartScale";
import { useLatest } from "./composables";
import { parseBands } from "./views/reports/types";

describe("parseBands", () => {
  it("reads lower bounds separated by commas or spaces", () => {
    expect(parseBands("0, 7, 15 19;27")).toEqual([0, 7, 15, 19, 27]);
  });
  it("refuses what is not a list of whole numbers", () => {
    expect(parseBands("")).toBeNull();
    expect(parseBands("0, 7.5")).toBeNull();
    expect(parseBands("0, -1")).toBeNull();
  });
});

describe("chart scale (review 14: whole-number ticks)", () => {
  it("never makes fractional grid lines", () => {
    for (const max of [1, 3, 4, 6, 7, 9, 11, 13, 17, 23, 37, 99, 140, 1234]) {
      const { ticks, top } = scale(max);
      expect(ticks.every(Number.isInteger)).toBe(true);
      expect(ticks.every((v, i) => v === i * (ticks[1] ?? 1))).toBe(true); // evenly spaced
      expect(top).toBeGreaterThanOrEqual(max);
      expect(ticks.length).toBeLessThanOrEqual(6);
    }
  });
  it("has an axis when everything is zero", () => {
    expect(scale(0).ticks).toEqual([0, 1, 2, 3, 4]);
  });
});

describe("useLatest (review 6: statistics ask once per pause, older answers dropped)", () => {
  it("debounces and keeps only the newest answer", async () => {
    vi.useFakeTimers();
    const answers: number[] = [];
    const resolvers: ((v: number) => void)[] = [];
    const latest = useLatest(
      () => new Promise<number>((resolve) => resolvers.push(resolve)),
      (v) => answers.push(v),
    );
    latest.soon();
    latest.soon();
    latest.soon();
    await vi.advanceTimersByTimeAsync(200);
    expect(resolvers.length).toBe(1); // three changes, one request
    const first = latest.now();
    const second = latest.now();
    resolvers[2]?.(2);
    resolvers[1]?.(1); // the older one comes late
    resolvers[0]?.(0);
    await Promise.all([first, second]);
    expect(answers).toEqual([2]);
    vi.useRealTimers();
  });
});

describe("fetchFile (review 4: the export is fetched once, saved by a click)", () => {
  it("returns the file with its name, so the tab can save it again", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("a;b", { status: 200, headers: { "Content-Disposition": 'attachment; filename="mitglieder-2026-12-21.csv"' } })),
    );
    const file = await fetchFile("/exports/1/file");
    expect(file.name).toBe("mitglieder-2026-12-21.csv");
    expect(await file.blob.text()).toBe("a;b");
    vi.unstubAllGlobals();
  });
  it("turns a refused fetch into an ApiError with the server's code", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ code: "export_gone", detail: "gone" }), { status: 410 })));
    await expect(fetchFile("/exports/1/file")).rejects.toMatchObject({ status: 410, code: "export_gone" });
    vi.unstubAllGlobals();
  });
});
