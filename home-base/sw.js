"use strict";   // Home Base opens with the laptop asleep too: the links to the server still work then
const BOX = "homebase-2", FILES = ["./", "index.html", "manifest.json", "icon-192.png", "apple-touch-icon.png"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(BOX).then((c) => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((L) => Promise.all(L.filter((k) => k.startsWith("homebase-") && k !== BOX).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => { const u = new URL(e.request.url); if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.includes("/api/")) return;
  e.respondWith((async () => { const c = await caches.open(BOX), have = await c.match(e.request, { ignoreSearch: true }), net = fetch(e.request).then((r) => { if (r.ok) c.put(e.request, r.clone()); return r; }); if (!have) return net;
    net.catch(() => {}); return Promise.race([net.then((r) => r.ok ? r : have, () => have), new Promise((r) => setTimeout(() => r(have), 2500))]); })()); });
