const CACHE='a16-public-assets-v6';
const ASSETS=['./manifest.webmanifest','./icon-192.png','./icon-512.png'];
const URLS=new Set(ASSETS.map(path=>new URL(path,self.registration.scope).href));
self.addEventListener('install',event=>event.waitUntil(
    caches.open(CACHE).then(cache=>cache.addAll(ASSETS)).then(()=>self.skipWaiting())
));
self.addEventListener('activate',event=>event.waitUntil(
    caches.keys().then(keys=>Promise.all(keys.filter(key=>key!==CACHE&&(key.startsWith('a16-shell-')||key.startsWith('a16-public-assets-')||key==='a16-v4')).map(key=>caches.delete(key))))
      .then(()=>self.clients.claim())
));
self.addEventListener('fetch',event=>{
    const request=event.request;
    if(request.method!=='GET'||!URLS.has(request.url)) return;
    // Only public icons and manifest may be cached; never login, HTML or search data.
    event.respondWith(fetch(request).catch(()=>caches.match(request).then(result=>result||Response.error())));
});
