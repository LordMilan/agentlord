"""Installable PWA for both dashboards (2026-12-07): manifest, service worker, offline page, icons.

Used by server.py (phone, token auth) and laptop_server.py (localhost, no token). Both serve:
  /manifest.webmanifest   name, colours, start_url (+ ?t=<token> on the phone), icons 192/512/maskable
  /sw.js                  service worker: app shell cached, /api/* network-only (never cached), offline fallback
  /offline.html           shown when the shell is not cached yet and the network is gone
  /icons/<file>, /icon.svg, /apple-touch-icon.png, /favicon.ico
Icons are rendered from static/icons/icon.svg by scripts/make-pwa-icons.py and committed.

Web Push (2026-12-07): the service worker shows "Needs you" pushes and, on a tap, focuses the open app (it routes
the hash) or opens "/?t=<token>#<hash>" with the token the page handed over (Cache Storage "mbcc-tok", on-device only;
never in a payload). Sending: core/push.py + core/webpush.py.

Token handling (phone): the page's api() adds ?t=<token> to every API call and the server sets a dash_token
cookie on the first authenticated visit; the service worker passes requests through unchanged (fetch(request)),
so both reach the server. The cached shell is stored under the plain key "/" (the HTML holds no token) and API
responses are never written to the cache.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.realpath(__file__))
STATIC = os.path.join(HERE, "static")
ICONS = os.path.join(STATIC, "icons")

NAME = "AgentLord"
SHORT = "AgentLord"
THEME = "#04080d"  # neon dark --bg (neon.py)
BG = "#04080d"

OFFLINE_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="theme-color" content="%s">
<title>Offline &middot; %s</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:%s;color:#c8ffe9;
font:15px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;text-align:center}
img{width:96px;height:96px}button{margin-top:14px;padding:10px 18px;border-radius:10px;border:1px solid #3dffc0;
background:transparent;color:#3dffc0;font:inherit}</style></head>
<body><div><img src="/icons/icon-192.png" alt=""><h2>Dashboard offline</h2>
<p>The dashboard server on this device is not answering.<br>Phone: it restarts itself within a minute or two.</p>
<button onclick="location.reload()">Retry</button></div></body></html>
""" % (THEME, NAME, BG)

_SW_TEMPLATE = r"""// AgentLord dashboard service worker (dashboard/pwa.py). Version: @@VER@@
const CACHE = 'mbcc-@@VER@@';
const SHELL = ['/offline.html', '/icons/icon-192.png', '/icons/icon-512.png', '/icon.svg'];
const TOKC = 'mbcc-tok';  // phone: the page hands its ?t= token over, so a notification tap opens an authed page
self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    await c.addAll(SHELL);
    try {  // the page itself (needs the cookie / token; skipped quietly when not authenticated yet)
      const r = await fetch('/', {credentials: 'same-origin'});
      if (r.ok) await c.put('/', r);
    } catch (_) {}
    self.skipWaiting();
  })());
});
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== CACHE && k !== TOKC) await caches.delete(k);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;                 // POSTs go straight to the server
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (url.pathname.startsWith('/api/')) {           // network-only: API data (and tokens) never touch the cache
    e.respondWith(fetch(req).catch(() => new Response(JSON.stringify({error: 'offline'}),
      {status: 503, headers: {'Content-Type': 'application/json'}})));
    return;
  }
  if (req.mode === 'navigate') {                    // network-first for the page, cached shell when offline
    e.respondWith((async () => {
      try {
        const r = await fetch(req);
        if (r.ok && url.pathname === '/') { const c = await caches.open(CACHE); c.put('/', r.clone()); }
        return r;
      } catch (_) {
        const c = await caches.open(CACHE);
        return (await c.match('/')) || (await c.match('/offline.html'));
      }
    })());
    return;
  }
  if (url.pathname.startsWith('/icons/') || url.pathname === '/icon.svg' || url.pathname === '/offline.html') {
    e.respondWith(caches.match(url.pathname).then(r => r || fetch(req)));
  }
});
// ---- Web Push (2026-12-07): "Needs you" notifications. Payload {title, body, url, tag}: no secrets inside ----
self.addEventListener('message', e => {
  const d = e.data || {};
  if (d.type === 'token' && typeof d.t === 'string' && d.t.length < 200)
    e.waitUntil(caches.open(TOKC).then(c => c.put('/__t', new Response(d.t))));
});
async function tok() {
  try { const r = await (await caches.open(TOKC)).match('/__t'); return r ? await r.text() : ''; } catch (_) { return ''; }
}
const SW_VERSION = '2026-12-10h';  // bump on push-handling changes so installed apps update the worker
self.addEventListener('push', e => {
  e.waitUntil((async () => {
    let d = {};
    try { d = e.data ? e.data.json() : {}; } catch (_) { try { d = {body: e.data ? e.data.text() : ''}; } catch (__) {} }
    if (!d || typeof d !== 'object') d = {};
    const title = d.title || 'Needs you';
    let ok = true, err = '', n = -1;
    try {  // always show one, payload or not, focused client or not
      await self.registration.showNotification(title, {
        body: d.body || 'Open the dashboard', tag: d.tag || 'needs', renotify: true, data: {url: d.url || '/'},
        icon: '/icons/icon-192.png', badge: '/icons/icon-192.png',
        // 2026-12-07: buzz and stay on screen until tapped/dismissed
        vibrate: [250, 120, 250, 120, 250], requireInteraction: true, silent: false, timestamp: Date.now(),
        data: {url: d.url || '/', name: d.name || '', host: d.host || ''},
        // 2026-12-07: web notifications have no text box on Android,
        // so buttons: OK (types OK into that Claude session), Reply (opens the chat), Clear (drops the item)
        actions: d.name ? [{action: 'ok', title: 'OK ✓'}, {action: 'reply', title: 'Reply'}, {action: 'clear', title: 'Clear'}] : []});
      n = (await self.registration.getNotifications()).length;
    } catch (x) { ok = false; err = String(x).slice(0, 160); }
    for (const c of await self.clients.matchAll({type: 'window', includeUncontrolled: true}))
      c.postMessage({type: 'push', data: d, shown: ok, n});
    try {  // delivery evidence for the server (push.log): the SW got it and showNotification resolved
      const t = await tok();
      await fetch('/api/action' + (t ? '?t=' + encodeURIComponent(t) : ''), {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/json', 'X-Dash': '1'},
        body: JSON.stringify({action: 'push_ack', tag: d.tag || '', ok, err, n, v: SW_VERSION,
                              perm: (self.Notification && Notification.permission) || '?'})});
    } catch (_) {}
  })());
});
async function act(body) {
  const t = await tok();
  try {
    const r = await fetch('/api/action' + (t ? '?t=' + encodeURIComponent(t) : ''), {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-Dash': '1'}, body: JSON.stringify(body)});
    const j = await r.json().catch(() => ({}));
    return r.ok && j.ok !== false ? '' : (j.msg || j.error || ('HTTP ' + r.status));
  } catch (x) { return String(x).slice(0, 80); }
}
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const nd = e.notification.data || {};
  if ((e.action === 'ok' || e.action === 'clear') && nd.name) {
    e.waitUntil((async () => {
      const err = e.action === 'ok'
        ? await act({action: 'session_send', name: nd.name, host: nd.host, text: 'OK'})
        : await act({action: 'needs_clear', name: nd.name, host: nd.host});
      if (e.action === 'ok' && !err && !nd.name.startsWith('LOGIN-')) await act({action: 'needs_clear', name: nd.name, host: nd.host});
      await self.registration.showNotification(err ? 'Could not send: ' + err : (e.action === 'ok' ? (nd.name.startsWith('LOGIN-') ? 'Starting sign-in: number follows' : 'Sent OK to ' + nd.name) : 'Cleared ' + nd.name),
        {tag: 'needs-done', body: err ? 'Open the dashboard to answer.' : '', icon: '/icons/icon-192.png', silent: true,
         data: {url: '/#chats/chat/' + nd.name + (nd.host ? '@' + nd.host : '')}});
      if (!err) setTimeout(async () => { for (const n of await self.registration.getNotifications({tag: 'needs-done'})) n.close(); }, 4000);
    })());
    return;
  }
  const url = new URL((e.notification.data && e.notification.data.url) || '/', location.origin);
  if (url.origin !== location.origin) return;
  e.waitUntil((async () => {
    // top-level pages first: a multiview pane (iframe) is a window client too and must not take the click
    const all = (await self.clients.matchAll({type: 'window', includeUncontrolled: true}))
      .sort((a, b) => (b.frameType === 'top-level') - (a.frameType === 'top-level'));
    for (const c of all) {
      if (new URL(c.url).origin !== location.origin) continue;
      try { await c.focus(); } catch (_) {}
      c.postMessage({type: 'open', hash: url.hash});
      return;
    }
    const t = await tok();
    await self.clients.openWindow('/' + (t ? '?t=' + encodeURIComponent(t) : '') + url.hash);
  })());
});
"""


def _read(name, mode="rb"):
    with open(os.path.join(ICONS, name), mode) as f:
        return f.read()


def _ver():
    h = hashlib.sha1(_SW_TEMPLATE.encode() + OFFLINE_HTML.encode())
    for n in sorted(os.listdir(ICONS)):
        h.update(_read(n))
    return h.hexdigest()[:10]


SW_JS = _SW_TEMPLATE.replace("@@VER@@", _ver())
ICON_SVG = _read("icon.svg", "r")


def _brand():
    try:
        import brand
        return brand.load()
    except Exception:
        return {"title": NAME, "short": SHORT}


def manifest(token=None):
    start = "/?t=" + token if token else "/"
    return json.dumps({
        "id": "/",
        "name": _brand()["title"],
        "short_name": _brand()["short"],
        "description": "Laptop/phone chat bots: workers, chats, lease and services",
        "start_url": start,
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": BG,
        "theme_color": THEME,
        "icons": [
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
        ],
    })


HEAD = ('<meta name="theme-color" content="%s">\n'
        '<meta name="mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-title" content="%s">\n'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">\n'
        '<link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials">\n'
        '<link rel="icon" href="/icon.svg" type="image/svg+xml">\n'
        '<link rel="icon" href="/icons/icon-192.png" sizes="192x192" type="image/png">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n') % (THEME, SHORT)

_FILES = {"/icons/icon-192.png": "icon-192.png", "/icons/icon-512.png": "icon-512.png",
          "/icons/icon-maskable-512.png": "icon-maskable-512.png", "/icons/apple-touch-icon.png": "apple-touch-icon.png",
          "/apple-touch-icon.png": "apple-touch-icon.png", "/favicon.ico": "icon-192.png"}


def static(path):
    """(content_type, body, cache_control) for a public PWA asset, else None. No auth needed: nothing here is secret
    (the manifest with the token is served separately, behind auth)."""
    if path == "/sw.js":
        return "application/javascript; charset=utf-8", SW_JS, "no-cache"
    if path == "/offline.html":
        return "text/html; charset=utf-8", OFFLINE_HTML, "no-cache"
    if path in ("/icon.svg", "/icons/icon.svg"):
        return "image/svg+xml", ICON_SVG, "max-age=86400"
    if path in _FILES:
        return "image/png", _read(_FILES[path]), "max-age=86400"
    if path == "/vendor/mermaid.min.js":  # flow diagrams in chat (```mermaid blocks); npm mermaid 11.4.1 (MIT), sha512 checked
        with open(os.path.join(STATIC, "vendor", "mermaid-11.4.1.min.js"), "rb") as f:
            return "application/javascript; charset=utf-8", f.read(), "max-age=604800"
    return None
