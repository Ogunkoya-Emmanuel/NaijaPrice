/*
 * NaijaPrice service worker - makes the app installable and usable offline.
 *
 * What gets saved on the phone, and how:
 *  - App code (/assets/*, hashed file names): saved the first time it loads,
 *    then served from the phone (cache-first). Saves data on every visit.
 *  - Pages: always try the network; if offline, show the saved app.
 *  - Price data from the API (GET only): try the network first so prices are
 *    fresh; if offline or the network fails, show the last saved copy.
 *    Price submissions (POST) are never cached.
 *
 * Bump VERSION to force everyone onto fresh caches after a big change.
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

  // API data (our backend is on another origin): fresh when online, saved copy when offline
  const isApi = /\/(commodities|markets|prices|forecast|map|budget)\b/.test(url.pathname);
  if (isApi) event.respondWith(networkFirst(req, DATA));
});
