// Moon AI Study Assistant — Lightweight Service Worker for PWA installability
const CACHE_NAME = "moon-pwa-v2";

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(["/manifest.json", "/brand/moon-logo.png"]).catch(() => {}))
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  // Không chặn điều hướng trang (tránh lỗi network response khi chuyển trang Next.js)
  if (event.request.mode === "navigate") return;
  const url = new URL(event.request.url);
  // Chỉ xử lý tài nguyên tĩnh cùng origin; bỏ qua API và Next.js runtime/HMR
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/_next/")) return;

  event.respondWith(
    (async () => {
      try {
        return await fetch(event.request);
      } catch {
        const cached = await caches.match(event.request);
        return cached || Response.error();
      }
    })()
  );
});
