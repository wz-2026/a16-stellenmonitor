const CACHE = 'a16-shell-v5';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png'];
const SHELL_URLS = new Set(SHELL.map(path => new URL(path, self.registration.scope).href));

self.addEventListener('install', event => {
    event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
    event.waitUntil(caches.keys().then(keys => Promise.all(
        keys.filter(key => key !== CACHE && (key.startsWith('a16-shell-') || key === 'a16-v4'))
            .map(key => caches.delete(key))
    )).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
    const request = event.request;
    const url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;
    // Never cache live data or search requests.
    if (url.pathname.endsWith('/results.json') || url.pathname.endsWith('/results-keyword.json') || url.pathname.startsWith('/api/')) return;
    if (!SHELL_URLS.has(url.href) && request.mode !== 'navigate') return;
    event.respondWith((async () => {
        try {
            const response = await fetch(request);
            if (response.ok && SHELL_URLS.has(url.href)) {
                const cache = await caches.open(CACHE);
                await cache.put(request, response.clone()).catch(() => {});
            }
            return response;
        } catch {
            return (await caches.match(request)) ||
                (request.mode === 'navigate' && await caches.match(new URL('./index.html', self.registration.scope).href)) ||
                Response.error();
        }
    })());
});
