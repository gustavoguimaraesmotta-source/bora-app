// Service worker do Bora: permite instalar o app no celular e abrir sem internet (exceto o mapa).
// Página e arquivos vêm da rede quando há conexão (versão mais nova) e do aparelho quando não há.
// A cada publicação: mude VERSION aqui e o ?v= dos scripts no index.html (e na lista abaixo).
const VERSION = '2026-12-06-4';
const CACHE = 'bora-' + VERSION;
const SHELL = [
  './', './index.html', './app.js?v=10', './config.js?v=4', './data/places.json', './manifest.webmanifest',
  './icons/icon-192.png', './icons/icon-512.png', './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png', './icons/favicon-32.png'
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith('bora-') && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

const keep = (req, res) => {
  if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
  return res;
};

self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  // Mapa, fontes e bibliotecas de fora passam direto.
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  e.respondWith(
    fetch(req, { cache: 'no-cache' }).then(res => keep(req, res))
      .catch(() => caches.match(req).then(hit => hit || (req.mode === 'navigate' ? caches.match('./index.html') : undefined)))
  );
});
