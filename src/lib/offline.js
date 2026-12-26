// "Download for offline": saves every chapter graph and every page listed in
// catalog.json into the cache src/sw.js reads from.
const BASE = import.meta.env.BASE_URL
const CACHE = `cb-content:${BASE}` // same name in src/sw.js
const KEY = `cb-offline:${BASE}`   // {run, done}: run = unfinished run's id, done = ISO date
const PARALLEL = 6

const _listeners = new Set()
export const progress = { running: false, finished: 0, total: 0, failed: false }

export const offlineSupported = () => 'serviceWorker' in navigator && 'caches' in window

export function registerServiceWorker() {
  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register(`${BASE}sw.js`).catch(err => console.warn('Service worker:', err))
  }
}

export function offlineState() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {} } catch (_) { return {} }
}
function _save(state) {
  try { localStorage.setItem(KEY, JSON.stringify(state)) } catch (_) { /* private mode */ }
}

export function onProgress(fn) {
  _listeners.add(fn)
  return () => _listeners.delete(fn)
}
const _emit = () => _listeners.forEach(fn => fn())

// The header tells the service worker to stay out of the way: its fallback to
// a saved copy would make a failed download look like a success.
async function _fetch(url) {
  const res = await fetch(url, { cache: 'no-cache', headers: { 'x-cb-download': '1' } })
  if (!res.ok) throw new Error(`${res.status} ${url}`)
  return res
}

async function _store(cache, url, res, run) {
  await cache.put(url, new Response(await res.blob(), {
    headers: { 'content-type': res.headers.get('content-type') || 'text/html', 'x-cb-run': run },
  }))
}

export async function downloadAll() {
  if (progress.running) return
  const before = offlineState()
  // Resuming an unfinished run keeps its id, so files it already saved are skipped.
  const run = before.run || String(Date.now())
  _save({ ...before, run })
  Object.assign(progress, { running: true, finished: 0, total: 0, failed: false })
  _emit()
  try {
    navigator.storage?.persist?.().catch(() => {})
    const cache = await caches.open(CACHE)
    const catalogUrl = new URL(`${BASE}domains/catalog.json`, location.href).href
    const catalogRes = await _fetch(catalogUrl)
    const catalog = await catalogRes.clone().json()

    const urls = new Set()
    for (const d of catalog) {
      const at = file => urls.add(new URL(`${BASE}domains/${d.id}/${file}`, location.href).href)
      if (d.has_navigator) at('output/graph.html')
      ;[...(d.generated_concepts || []), ...(d.books || [])].forEach(x => x.file && at(x.file))
    }
    progress.total = urls.size
    const queue = [...urls]
    const worker = async () => {
      while (queue.length && !progress.failed) {
        const url = queue.shift()
        try {
          const saved = await cache.match(url)
          if (saved?.headers.get('x-cb-run') !== run) await _store(cache, url, await _fetch(url), run)
          progress.finished++
        } catch (_) { progress.failed = true }
        _emit()
      }
    }
    await Promise.all(Array.from({ length: PARALLEL }, worker))
    if (!progress.failed) {
      await _store(cache, catalogUrl, catalogRes, run)
      // Drop pages that are no longer published.
      for (const req of await cache.keys()) {
        if (!urls.has(req.url) && req.url !== catalogUrl) await cache.delete(req)
      }
      _save({ done: new Date().toISOString() })
    }
  } catch (_) {
    progress.failed = true
  }
  progress.running = false
  _emit()
}
