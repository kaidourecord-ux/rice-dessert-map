/* 전국 글루텐프리 쌀디저트 지도 — Service Worker
   - index.html 등 앱 화면: 네트워크 우선(브라우저 HTTP 캐시도 건너뛰고 새로 받음) → 실패 시 캐시
   - places.json: 항상 네트워크에서 새로 받아오고, 성공할 때마다 캐시에 저장
     (앱을 열 때마다 최신 가게 목록이 자동 반영됩니다)
   - 그 밖의 정적 파일: 캐시 우선
   - 옵션을 바꿨을 때는 CACHE 이름의 버전을 올려 주세요. */
const CACHE = "rice-map-v28";
const SHELL = [
  "./",
  "./index.html",
  "./manifest.json?v=20261211",
  "./icon-192.png?v=20261211",
  "./icon-512.png?v=20261211",
  "./icon-512-maskable.png?v=20261211",
  "./favicon.png?v=20261211",
  "./apple-touch-icon.png?v=20261211",
  "./assets/splash-rice-portrait.webp",
  "./assets/splash-rice-portrait.jpg",
  "./assets/splash-rice-wide.webp",
  "./assets/splash-rice-wide.jpg",
  "./assets/banner-rice.webp",
  "./assets/banner-rice.jpg",
  "./vendor/leaflet/leaflet.css",
  "./vendor/leaflet/leaflet.js",
  "./vendor/leaflet/markercluster/leaflet.markercluster.js",
  "./vendor/leaflet/markercluster/MarkerCluster.css"
];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => cache.addAll(SHELL.map(u => new Request(u, { cache: "reload" }))))
      .catch(() => {})
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

/* 페이지가 기다리는 새 버전을 바로 쓰도록 합니다. */
self.addEventListener("message", event => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // Apps Script 등 외부 요청은 그대로 둡니다.

  // 앱 화면(HTML): 네트워크 우선 — 브라우저 HTTP 캐시(최대 10분)도 건너뛰어 새 화면을 받습니다.
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req.url, { cache: "reload", credentials: "same-origin" })
        .then(res => {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put("./index.html", copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match("./index.html").then(r => r || caches.match("./")))
    );
    return;
  }

  // 가게 목록: network-first (열 때마다 최신)
  if (url.pathname.endsWith("/places.json")) {
    event.respondWith(
      fetch(req.url, { cache: "reload", credentials: "same-origin" })
        .then(res => {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // 정적 파일: 캐시 우선, 없으면 받아서 저장
  event.respondWith(
    caches.match(req).then(hit => {
      if (hit) return hit;
      return fetch(req).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(req, copy)).catch(() => {});
        return res;
      });
    })
  );
});
