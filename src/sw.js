// Service worker. scripts/vite-site.mjs fills in the two __PLACEHOLDERS__ and
// writes the result to dist/sw.js; the dev server does not use it.
//
// - App files, icons and vendor libraries: saved at install, served from there.
// - domains/: network first, so a corrected page shows as soon as it is
//   published; the saved copy is used when offline or after 4 seconds.
//
// Cache names carry the site's path: every site on the same github.io host
// shares one cache storage.
const FILES = __FILES__
const VERSION = '__VERSION__'

const ROOT = new URL('./', self.location).href
const PATH = new URL(ROOT).pathname
const SHELL = `cb-shell:${PATH}:${VERSION}`
const CONTENT = `cb-content:${PATH}` // same name in src/lib/offline.js
const TIMEOUT_MS = 4000

const OFFLINE_PAGE = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body data-cb-offline style="font-family:system-ui,sans-serif;padding:32px 20px;color:#444;line-height:1.6">
<p><b>This page is not available offline.</b><br>Connect to the internet, or use “Download for offline” on the home page.</p>
<p lang="zh"><b>此页面尚未离线保存。</b><br>请连接网络，或在首页点击“下载离线内容”。</p></body></html>`

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const shell = await caches.open(SHELL)
    await shell.addAll(FILES.map(f => new Request(ROOT + f, { cache: 'no-cache' })))
    // The first visit loads the catalog before this worker is in control.
    const content = await caches.open(CONTENT)
    await content.add(new Request(`${ROOT}domains/catalog.json`, { cache: 'no-cache' }))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(`cb-shell:${PATH}:`) && name !== SHELL) await caches.delete(name)
    }
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', event => {
  const { request } = event
  const url = new URL(request.url)
  const key = url.origin + url.pathname
  if (request.method !== 'GET' || !key.startsWith(ROOT)) return
  if (request.headers.has('x-cb-download')) return
  if (key.startsWith(`${ROOT}domains/`)) {
    if (/\.(html|json)$/.test(key)) event.respondWith(content(event, key))
    return
  }
  event.respondWith(shell(request, key))
})

async function shell(request, key) {
  const cache = await caches.open(SHELL)
  return (await cache.match(key, { ignoreVary: true })) || fetch(request)
}

async function content(event, key) {
  const cache = await caches.open(CONTENT)
  // `no-cache` revalidates with the server: GitHub Pages lets the browser
  // reuse a page for 10 minutes otherwise.
  const network = fetch(key, { cache: 'no-cache' }).then(async res => {
    if (res.ok) await cache.put(key, res.clone())
    return res
  })
  event.waitUntil(network.catch(() => {}))
  const saved = await cache.match(key, { ignoreVary: true })
  try {
    if (!saved) return await network
    const slow = new Promise(resolve => setTimeout(resolve, TIMEOUT_MS, null))
    const res = await Promise.race([network, slow])
    return res && res.status < 500 ? res : saved
  } catch (_) {
    if (saved) return saved
    return event.request.mode === 'navigate'
      ? new Response(OFFLINE_PAGE, { status: 503, headers: { 'content-type': 'text/html; charset=utf-8' } })
      : Response.error()
  }
}
