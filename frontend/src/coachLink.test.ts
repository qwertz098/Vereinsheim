// The coach's link on the device (review of the attendance lists, finding 2): a link from the address is stored only
// after the server took it, a different working link is replaced only when the coach says so, a link the server does
// not take now stays, and only "Remove from this device" removes it (with the queue, service worker and cache).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { addressToken, forgetCoach, openCoach, storedToken, storeLink } from "./coachLink";
import { loadQueue, storeQueue } from "./coachQueue";

class Answer extends Error {
  constructor(public status: number) {
    super(String(status));
  }
}
const statusOf = (err: unknown) => (err instanceof Answer ? err.status : null);

/** A server that knows these tokens: "ok" works, "pin:<n>" asks for PIN n, everything else is 404. */
function server(...valid: string[]) {
  const calls: string[] = [];
  const start = async (auth: { token: string; pin: string }) => {
    calls.push(auth.token);
    const known = valid.find((v) => v === auth.token || v.startsWith(`${auth.token}=pin:`));
    if (!known) throw new Answer(404);
    const pin = known.split("=pin:")[1];
    if (pin && auth.pin !== pin) throw new Answer(401);
    return { first_name: auth.token };
  };
  return { start, calls };
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});
afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("coach link on the device", () => {
  it("takes the token out of the address without storing it", () => {
    window.history.replaceState(null, "", "/coach#abcdefghijklmnopqrstuvwxyz");
    expect(addressToken()).toBe("abcdefghijklmnopqrstuvwxyz");
    expect(window.location.hash).toBe("");
    expect(storedToken()).toBe("");
  });

  it("stores a new link only after the server took it", async () => {
    const bad = await openCoach("wrong", "", server("good").start, statusOf);
    expect(bad).toEqual({ state: "newInvalid", stored: false });
    expect(storedToken()).toBe("");
    const good = await openCoach("good", "", server("good").start, statusOf);
    expect(good.state).toBe("ready");
    expect(storedToken()).toBe("good");
  });

  it("stores a link with a PIN only once the PIN is right", async () => {
    const s = server("locked=pin:4711");
    expect((await openCoach("locked", "", s.start, statusOf)).state).toBe("pin");
    expect((await openCoach("locked", "1111", s.start, statusOf)).state).toBe("pin");
    expect(storedToken()).toBe("");
    expect((await openCoach("locked", "4711", s.start, statusOf)).state).toBe("ready");
    expect(storedToken()).toBe("locked");
  });

  it("keeps the stored link when an opened one does not work", async () => {
    storeLink("mine", "");
    const opened = await openCoach("broken", "", server("mine").start, statusOf);
    expect(opened).toEqual({ state: "newInvalid", stored: true });
    expect(storedToken()).toBe("mine");
  });

  it("asks before replacing a different link that still works", async () => {
    storeLink("mine", "");
    const s = server("mine", "other");
    const opened = await openCoach("other", "", s.start, statusOf);
    expect(opened.state).toBe("ask");
    expect(storedToken()).toBe("mine");
    expect(s.calls).toEqual(["other", "mine"]);
  });

  it("replaces a stored link that no longer works without asking", async () => {
    storeLink("old", "");
    const opened = await openCoach("renewed", "", server("renewed").start, statusOf);
    expect(opened.state).toBe("ready");
    expect(storedToken()).toBe("renewed");
  });

  it("keeps the stored link when the server does not take it now, and when there is no network", async () => {
    storeLink("mine", "");
    await storeQueue([{ group_id: 1, day: "2026-12-21", schedule_id: 1, entries: [] }]);
    expect((await openCoach("", "", server().start, statusOf)).state).toBe("unavailable");
    const offline = await openCoach("", "", async () => {
      throw new Answer(0);
    }, statusOf);
    expect(offline.state).toBe("failed");
    expect(storedToken()).toBe("mine");
    expect(await loadQueue()).toHaveLength(1);
  });

  it("removes everything only on Remove from this device", async () => {
    storeLink("mine", "4711");
    await storeQueue([{ group_id: 1, day: "2026-12-21", schedule_id: 1, entries: [] }]);
    const unregister = vi.fn(async () => true);
    const deleted: string[] = [];
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { getRegistrations: async () => [{ scope: "https://club.example/coach", unregister }] },
    });
    vi.stubGlobal("caches", {
      keys: async () => ["vh-coach-shell-v1", "other"],
      delete: async (key: string) => deleted.push(key),
    });
    await forgetCoach();
    expect(storedToken()).toBe("");
    expect(sessionStorage.length).toBe(0);
    expect(await loadQueue()).toEqual([]);
    expect(unregister).toHaveBeenCalledOnce();
    expect(deleted).toEqual(["vh-coach-shell-v1"]);
    vi.unstubAllGlobals();
  });
});
