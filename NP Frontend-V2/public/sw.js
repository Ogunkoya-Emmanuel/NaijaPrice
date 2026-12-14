/*
 * Service worker: installable app and offline support.
 *  - /assets/* (hashed): cache-first
 *  - page navigations: network, falling back to the cached app shell
 *  - API GET requests: network-first, falling back to the last cached copy
 *  - POST requests are never cached
 * Bump VERSION to invalidate all caches.
 */
const VERSION = "v1";
const SHELL = `naijaprice-shell-${VERSION}`;
const DATA = `naijaprice-data-${VERSION}`;
const SHELL_FILES = ["/", "/index.html", "/manifest.webmanifest", "/favicon-64.png", "/icon-192.png"];
const MAX_DATA_ENTRIES = 150;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => ![SHELL, DATA].includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

async function trim(cacheName, max) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - max; i++) await cache.delete(keys[i]);
}

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    if (response.ok) {
      cache.put(request, response.clone());
      trim(cacheName, MAX_DATA_ENTRIES);
    }
    return response;
  } catch (err) {
    const cached = await cache.match(request);
    if (cached) return cached;
    throw err;
  }
}

async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return; // never touch submissions
  const url = new URL(req.url);

  // Page navigations: network, falling back to the saved app when offline
  if (req.mode === "navigate") {
    event.respondWith(fetch(req).catch(() => caches.match("/index.html")));
    return;
  }

  // Same-origin app files
  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith("/assets/")) event.respondWith(cacheFirst(req, SHELL));
    return;
  }

  // API data (separate origin): network-first
  const isApi = /\/(commodities|markets|prices|forecast|map|budget)\b/.test(url.pathname);
  if (isApi) event.respondWith(networkFirst(req, DATA));
});
