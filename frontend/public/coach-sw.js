// Service worker of the coach's page installed as an app (scope /coach; backend/app/pwa.py). It keeps only the app
// shell: the page /coach itself and the web app's files under /assets/ (their names carry a hash, so they never
// change), and nothing else of the site (only the address /coach, not /coach-sw.js or anything starting with it).
// Never an API answer: names and attendance stay on the server (decisions 2026-12-21). When a new version of the
// page arrives, the files of earlier versions are dropped (only those the new page names stay; the rest of the new
// version is kept as the page loads it). The very first visit is loaded before this worker takes over, so the page
// then asks it to keep the shell it already has ("keep-shell"); else the page would start offline only from the second
// visit on. "Remove from this device" unregisters it and deletes its cache (src/coachLink.ts).
const CACHE = "vh-coach-shell-v1";
const PAGE = "/coach";

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

/** The /assets/ files a page names (scripts, styles, preloads). */
function assetsOf(html) {
  return new Set([...html.matchAll(/["'(](\/assets\/[^"'()\s]+)/g)].map((m) => m[1]));
}

/** Keep the new page; when it differs from the kept one, drop the assets the new page does not name. */
async function keepPage(response) {
  const cache = await caches.open(CACHE);
  const before = await cache.match(PAGE);
  const html = await response.clone().text();
  await cache.put(PAGE, response);
  if (before && (await before.text()) === html) return;
  const wanted = assetsOf(html);
  for (const request of await cache.keys()) {
    const path = new URL(request.url).pathname;
    if (path.startsWith("/assets/") && !wanted.has(path)) await cache.delete(request);
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  if (request.mode === "navigate") {
    if (url.pathname !== PAGE) return; // the rest of the site goes its own way
    // the page: from the network when there is one (a new version), else the kept copy
    event.respondWith(
      fetch(request).then((response) => {
        if (response.ok) event.waitUntil(keepPage(response.clone()));
        return response;
      }).catch(() => caches.match(PAGE).then((hit) => hit || Response.error())),
    );
    return;
  }
  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/") || url.pathname === "/favicon.svg") {
    event.respondWith(
      caches.match(request).then((hit) => hit || fetch(request).then((response) => {
        if (response.ok) {
          const copy = response.clone();
          event.waitUntil(caches.open(CACHE).then((c) => c.put(request, copy)));
        }
        return response;
      })),
    );
  }
});

const KEPT = (path) => path.startsWith("/assets/") || path.startsWith("/icons/") || path === "/favicon.svg";

/** The first visit: the page tells which of its files it has loaded already; they and the page are kept now. */
self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type !== "keep-shell") return;
  const paths = (Array.isArray(data.paths) ? data.paths : []).filter((p) => typeof p === "string" && KEPT(p));
  event.waitUntil(
    fetch(PAGE)
      .then((response) => (response.ok ? keepPage(response) : undefined))
      .then(() => caches.open(CACHE))
      .then((cache) => Promise.all(paths.map((path) => cache.match(path).then((hit) => hit || fetch(path).then((response) => {
        if (response.ok) return cache.put(path, response);
      })))))
      .catch(() => undefined), // no network any more: the next visit keeps it
  );
});
