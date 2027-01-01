const cacheName = 'tutorsetu-launch-v2';
const launch = '/launch.html';
self.addEventListener('install', event => event.waitUntil((async () => {
  const cache = await caches.open(cacheName);
  const response = await fetch(launch, {credentials:'omit', cache:'reload'});
  if (!response.ok || !(await response.clone().text()).includes('id="ts-launch"')) throw Error('Launch page unavailable');
  await cache.put(launch, response);
  await self.skipWaiting();
})()));
self.addEventListener('activate', event => event.waitUntil((async () => {
  for (const key of await caches.keys()) {
    if (key.startsWith('tutorsetu-launch-') && key !== cacheName) await caches.delete(key);
  }
  await self.clients.claim();
})()));
self.addEventListener('fetch', event => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || req.mode !== 'navigate' || url.origin !== self.location.origin) return;
  if (url.pathname === launch) {
    event.respondWith(caches.match(launch, {cacheName}).then(hit => hit || fetch(req)));
  } else {
    event.respondWith(fetch(req).catch(() => new Response(
      '<meta name="viewport" content="width=device-width"><title>TutorSetu</title><h2>Connection lost</h2><p>Reconnect and reload this page to continue.</p><a href="/launch.html">Open TutorSetu</a>',
      {headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}})));
  }
});
