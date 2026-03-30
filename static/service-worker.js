const CACHE_NAME = 'nmf-collector-v7';

const urlsToCache = [
  '/',
  '/collector/login',
  '/success',
  '/static/manifest.json',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  '/static/icons/apple-touch-icon.png',
  '/static/offline.html'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(urlsToCache))
      .then(() => self.skipWaiting())
  );
});


self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) =>
      Promise.all(
        cacheNames.map((cacheName) => {
          if (cacheName !== CACHE_NAME) {
            return caches.delete(cacheName);
          }
        })
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') {
    event.respondWith(fetch(event.request));
    return;
  }

  const url = new URL(event.request.url);

  if (
    url.pathname.startsWith('/api/') ||
    url.pathname.startsWith('/manage_vendor/') ||
    url.pathname.startsWith('/admin/') ||
    url.pathname.startsWith('/vendor/')
  ) {
    event.respondWith(
      fetch(event.request).catch(() => caches.match('/static/offline.html'))
    );
    return;
  }

  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response && response.status === 200) {
            const responseClone = response.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(event.request, responseClone);
            });
          }
          return response;
        })
        .catch(async () => {
          const pathname = url.pathname;

          if (pathname === '/collector_form') {
            const cachedDashboard = await caches.match('/collector_form');
            if (cachedDashboard) return cachedDashboard;
          }

          const cachedPage = await caches.match(event.request);
          if (cachedPage) return cachedPage;

          const cachedLogin = await caches.match('/collector/login');
          if (cachedLogin) return cachedLogin;

          return caches.match('/static/offline.html');
        })
    );
    return;
  }

  event.respondWith(
    caches.match(event.request).then((response) => {
      if (response) return response;

      return fetch(event.request)
        .then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200) {
            const responseClone = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(event.request, responseClone);
            });
          }
          return networkResponse;
        })
        .catch(() => caches.match('/static/offline.html'));
    })
  );
});