// The service worker of the installed coach page (public/coach-sw.js; review of the attendance lists, finding 10): it
// answers only for the address /coach (nothing else that starts with it), and a new version of the page drops the
// files of earlier versions from its cache.
import { describe, expect, it } from "vitest";

import code from "../public/coach-sw.js?raw";

type Handler = (event: unknown) => void;

class FakeCache {
  entries = new Map<string, string>();
  async match(req: string | { url: string }) {
    const key = typeof req === "string" ? `https://club.example${req}` : req.url;
    const body = this.entries.get(key);
    return body === undefined ? undefined : new Response(body);
  }
  async put(req: string | { url: string }, res: Response) {
    const key = typeof req === "string" ? `https://club.example${req}` : req.url;
    this.entries.set(key, await res.text());
  }
  async keys() {
    return [...this.entries.keys()].map((url) => ({ url }));
  }
  async delete(req: { url: string }) {
    return this.entries.delete(req.url);
  }
}

function worker(page: string) {
  const handlers: Record<string, Handler> = {};
  const cache = new FakeCache();
  const caches = {
    open: async () => cache,
    match: (req: string | { url: string }) => cache.match(req),
    keys: async () => ["vh-coach-shell-v1"],
    delete: async () => true,
  };
  const self = {
    location: { origin: "https://club.example" },
    addEventListener: (name: string, fn: Handler) => (handlers[name] = fn),
    skipWaiting: () => undefined,
    clients: { claim: async () => undefined },
  };
  const fetch = async (what: string | { url: string }) =>
    new Response(typeof what === "string" && what !== "/coach" ? `file ${what}` : page, { status: 200 });
  new Function("self", "caches", "fetch", "Response", code)(self, caches, fetch, Response);
  async function navigate(path: string): Promise<boolean> {
    const waits: Promise<unknown>[] = [];
    let answered: Promise<Response> | null = null;
    handlers.fetch!({
      request: { method: "GET", url: `https://club.example${path}`, mode: "navigate" },
      respondWith: (p: Promise<Response>) => (answered = p),
      waitUntil: (p: Promise<unknown>) => waits.push(p),
    });
    if (answered) await answered;
    await Promise.all(waits);
    return answered !== null;
  }
  async function tell(data: unknown): Promise<void> {
    const waits: Promise<unknown>[] = [];
    handlers.message!({ data, waitUntil: (p: Promise<unknown>) => waits.push(p) });
    await Promise.all(waits);
  }
  return { cache, navigate, tell };
}

describe("coach service worker", () => {
  it("answers only for /coach", async () => {
    const w = worker("<html></html>");
    expect(await w.navigate("/coach")).toBe(true);
    for (const path of ["/coach/x", "/coaches", "/coach-sw.js", "/admin", "/"]) {
      expect(await w.navigate(path)).toBe(false);
    }
  });

  it("drops the assets of an earlier page", async () => {
    const w = worker('<script src="/assets/index-new.js"></script><link href="/assets/index-new.css">');
    w.cache.entries.set("https://club.example/coach", '<script src="/assets/index-old.js"></script>');
    for (const name of ["index-old.js", "index-new.js", "index-new.css", "CoachApp-old.js"]) {
      w.cache.entries.set(`https://club.example/assets/${name}`, "x");
    }
    w.cache.entries.set("https://club.example/icons/icon.png", "x");
    await w.navigate("/coach");
    expect([...w.cache.entries.keys()].toSorted()).toEqual([
      "https://club.example/assets/index-new.css",
      "https://club.example/assets/index-new.js",
      "https://club.example/coach",
      "https://club.example/icons/icon.png",
    ]);
  });

  // walk-through of the whole app (Fable, 2026-12-22): after one visit the page did not start offline
  it("keeps the shell of the first visit when the page asks, and nothing else of the site", async () => {
    const w = worker('<script src="/assets/index-new.js"></script>');
    await w.tell({ type: "keep-shell", paths: ["/assets/index-new.js", "/assets/CoachApp-new.js", "/icons/icon.png", "/api/v1/public/club/look", "/admin", 7] });
    expect([...w.cache.entries.keys()].toSorted()).toEqual([
      "https://club.example/assets/CoachApp-new.js",
      "https://club.example/assets/index-new.js",
      "https://club.example/coach",
      "https://club.example/icons/icon.png",
    ]);
    await w.tell({ type: "something else", paths: ["/assets/other.js"] });
    expect(w.cache.entries.has("https://club.example/assets/other.js")).toBe(false);
  });
});
