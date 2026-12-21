// The offline queue of the coach's phone: one item per session, newest entries win, sending stops while offline and
// drops what the server refuses.
import { describe, expect, it } from "vitest";

import { flushWith, merge, queueKey, type QueuedSave } from "./coachQueue";

const planned = (entries: QueuedSave["entries"], day = "2026-12-21"): QueuedSave => ({
  group_id: 1, schedule_id: 7, day, entries,
});

describe("coach queue", () => {
  it("keeps one item per session with the newest entries", () => {
    let q: QueuedSave[] = [];
    q = merge(q, planned([{ member_id: 1, status: "present" }, { member_id: 2, status: "absent" }]));
    q = merge(q, planned([{ member_id: 2, status: "excused" }]));
    q = merge(q, planned([{ member_id: 1, status: "present" }], "2026-12-20"));
    expect(q).toHaveLength(2);
    expect(q[0]!.entries).toEqual([{ member_id: 1, status: "present" }, { member_id: 2, status: "excused" }]);
  });

  it("tells sessions apart by record, plan and day, or the phone's key", () => {
    expect(queueKey({ group_id: 1, day: "2026-12-21", session_id: 5, entries: [] })).toBe("s:5");
    expect(queueKey({ group_id: 1, day: "2026-12-21", client_key: "abc12345", entries: [] })).toBe("k:1:abc12345");
    expect(queueKey(planned([]))).not.toBe(queueKey(planned([], "2026-12-20")));
  });

  it("stops while offline and drops what the server refuses", async () => {
    const q = [planned([], "2026-12-19"), planned([], "2026-12-20"), planned([], "2026-12-21")];
    const sentDays: string[] = [];
    const result = await flushWith(q, async (item) => {
      if (item.day === "2026-12-19") throw new Error("403");
      if (item.day === "2026-12-21") throw new Error("0");
      sentDays.push(item.day);
    }, (err) => Number((err as Error).message));
    expect(sentDays).toEqual(["2026-12-20"]);
    expect(result.sent).toBe(1);
    expect(result.refused.map((x) => x.day)).toEqual(["2026-12-19"]);
    expect(result.left.map((x) => x.day)).toEqual(["2026-12-21"]);
  });

  // review of the attendance lists, finding 1: only a refusal for good drops an entry
  it.each([400, 403, 404, 409])("drops an item the server refuses for good (%i)", async (status) => {
    const result = await flushWith([planned([])], async () => {
      throw new Error(String(status));
    }, (err) => Number((err as Error).message));
    expect(result.refused).toHaveLength(1);
    expect(result.left).toHaveLength(0);
  });

  it.each([0, 401, 423, 429, 500, 502, 503])("keeps everything and stops on %i", async (status) => {
    const q = [planned([], "2026-12-20"), planned([], "2026-12-21")];
    let tries = 0;
    const result = await flushWith(q, async () => {
      tries += 1;
      throw new Error(String(status));
    }, (err) => Number((err as Error).message));
    expect(tries).toBe(1);
    expect(result.refused).toEqual([]);
    expect(result.left).toEqual(q);
    expect((result.stopped as Error).message).toBe(String(status));
  });

  it("keeps an item on an error that is no answer of the server", async () => {
    const result = await flushWith([planned([])], async () => {
      throw new TypeError("bug");
    }, () => null);
    expect(result.left).toHaveLength(1);
  });
});
