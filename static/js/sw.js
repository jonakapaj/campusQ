// CampusQ service worker. Served at /sw.js so it controls the whole site.
//
// Privacy first: pages (HTML) are NEVER cached. Students use shared computers in
// university labs, and a cached feed or profile must not outlive a logout. Only
// static assets are cached, plus one offline page for when the network is gone.
const VERSION = "campusq-v1";
const OFFLINE_URL = "/offline/";

self.addEventListener("install", (event) => {
  // Fetched without cookies, so the cached copy can't belong to anyone.
  const offline = new Request(OFFLINE_URL, { credentials: "omit" });
  event.waitUntil(caches.open(VERSION).then((cache) => cache.add(offline)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    // Always the network; the offline page only when there is no network at all.
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    // Static files have hashed names in production, so cache-first is safe.
    event.respondWith(
      caches.match(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(VERSION).then((cache) => cache.put(request, copy));
            }
            return response;
          })
      )
    );
  }
  // Everything else (media, HTMX requests) goes straight to the network, uncached.
});
