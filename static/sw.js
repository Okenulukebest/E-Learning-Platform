const CACHE_NAME = "lasulearn-v2";
const URLS_TO_CACHE = [
  "/",
  "/dashboard",
  "/static/manifest.json",
  "/static/app.js",
  "/static/icon-192.jpeg",
  "/static/icon-512.jpeg"
];

// Install - cache core files
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(URLS_TO_CACHE).catch((err) => {
        console.log("Cache addAll failed:", err);
      });
    })
  );
  self.skipWaiting();
});

// Activate - delete old caches
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
      );
    })
  );
  self.clients.claim();
});

// Fetch
self.addEventListener("fetch", (event) => {
  // FIX: Don't handle POST / API - let them go to network
  if (event.request.method !== "GET") return;

  event.respondWith(
    caches.match(event.request).then((cached) => {
      // For video/pdf/word - serve from cache if offline
      if (cached) {
        // Still try to update in background
        fetch(event.request).then((response) => {
          if (response && response.status === 200 && event.request.url.includes("/static/uploads/")) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
        }).catch(() => {});
        return cached;
      }

      return fetch(event.request).then((response) => {
        // Cache successful responses for uploads folder (PDF/Word/Video)
        if (event.request.url.includes("/static/uploads/") && response.status === 200) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        // Cache pages too for offline
        if (response && response.status === 200 && event.request.url.includes("/course/")) {
          const clone2 = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone2));
        }
        return response;
      }).catch(() => {
        // Offline fallback - return cached or offline page
        if (cached) return cached;
        return new Response("You are offline. This course was not cached yet. Go back and tap 'Cache for Offline' while online.", {
          headers: { "Content-Type": "text/html" }
        });
      });
    })
  );
});