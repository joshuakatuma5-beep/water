// AquaControl Pro - Service Worker v3 - Phone compatible
const CACHE = 'aquacontrol-v3';
const CORE = ['/', '/index.html', '/manifest.json', '/icon-192.png', '/icon-512.png'];
const API_BASE = 'http://localhost:5000'; // change to your Render URL after deploy

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE).catch(()=>{})));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim())
  );
});

// Push notifications for Low Tank / Tank Full / Leak (needs backend later)
self.addEventListener('push', (e) => {
  const data = e.data ? e.data.json() : {title:'AquaControl', body:'Tank update'};
  e.waitUntil(self.registration.showNotification(data.title || 'AquaControl', {
    body: data.body || 'Check your tank',
    icon: '/icon-192.png',
    badge: '/icon-192.png',
    vibrate: [200,100,200]
  }));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(clients.openWindow('/index.html'));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  // 1. NEVER cache API / backend calls - always go to network for real login/tanks/pump
  if (url.pathname.startsWith('/api/') || e.request.url.includes('localhost:5000') || e.request.url.includes('onrender.com')) {
    e.respondWith(fetch(e.request).catch(() => new Response(JSON.stringify({error:'Backend offline - using demo mode'}), {headers:{'Content-Type':'application/json'}})));
    return;
  }
  // 2. For pages/images - Cache first, then network, fallback to index.html offline
  if (e.request.method !== 'GET') return;
  e.respondWith(
    caches.match(e.request).then(cached => {
      const fetchPromise = fetch(e.request).then(res => {
        if (res.ok && url.origin === location.origin) {
          const clone = res.clone();
          caches.open(CACHE).then(c => c.put(e.request, clone));
        }
        return res;
      }).catch(() => cached || caches.match('/index.html'));
      return cached || fetchPromise;
    })
  );
});
