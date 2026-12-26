// Phone-layout, offline and notes checks against the built site in dist/.
//   npm run test:mobile                      build, then run every part
//   node scripts/test_mobile.mjs graph notes run some parts on the current dist/
// The parts are independent and run at the same time, each with its own server
// and browser context. Needs Chromium: npx playwright install chromium
import assert from 'node:assert/strict'
import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)))
const DIST = path.join(ROOT, 'dist')
const BASE = `/${path.basename(ROOT)}/`
const catalog = JSON.parse(fs.readFileSync(path.join(DIST, 'domains/catalog.json'), 'utf8'))
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.webmanifest': 'application/manifest+json', '.woff': 'font/woff' }

const CH4 = 'jinqishen_qi_breath_form_ch04' // 24 nodes, two models
const CH3 = 'jinqishen_qi_breath_form_ch03' // one model

// Like GitHub Pages: 10-minute browser caching and real 404s. A test can take
// it down, slow it, make one path fail or replace a page.
async function serve() {
  const s = { down: false, delay: 0, replace: {}, failAfter: Infinity, hits: [] }
  const server = http.createServer(async (req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0])
    if (s.down || s.hits.length >= s.failAfter) return req.socket.destroy()
    s.hits.push(url)
    if (s.delay && url.includes('/domains/')) await new Promise(r => setTimeout(r, s.delay))
    let file = path.join(DIST, url.slice(BASE.length) || 'index.html')
    if (!url.startsWith(BASE) || !fs.existsSync(file)) { res.writeHead(404); return res.end('not found') }
    const body = s.replace[url] ?? fs.readFileSync(file)
    res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream', 'cache-control': 'max-age=600' })
    res.end(body)
  })
  await new Promise(r => server.listen(0, '127.0.0.1', r))
  s.origin = `http://127.0.0.1:${server.address().port}`
  s.url = s.origin + BASE
  s.close = () => { server.closeAllConnections(); server.close() }
  return s
}

const WAIT_MS = 8000 // a page is ready in well under a second; fail soon when it is not
const phone = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }
// A page's <body>: the head's MathJax settings contain `$$` too.
const read = u => fs.readFileSync(path.join(DIST, u.slice(BASE.length)), 'utf8').split('<body>')[1] || ''
const pageUrl = (d, node, lang = 'en', model = 'claude-sonnet-5-5') =>
  `${BASE}domains/${d}/output/college.${lang}/${model}/html/concept_${node}${lang === 'en' ? '' : `_${lang}`}.html`

// Not innerWidth: on phones it grows along with content that is too wide.
const noSideScroll = p => p.evaluate(w => document.documentElement.scrollWidth <= w, p.viewportSize().width)
const view = p => p.locator('.cb-ide-layout').getAttribute('data-view')
const tab = (p, v) => p.locator(`.cb-view-bar [data-view=${v}]`).tap()
const graph = p => p.frames().find(f => f.url().endsWith('/graph.html'))

async function openChapter(p, s, id) {
  await p.goto(`${s.url}#/domain/${id}`)
  await p.waitForFunction(() => {
    const w = document.querySelector('.cb-graph-viewer__frame')?.contentWindow
    return w?.document?.documentElement?.classList.contains('cb-narrow') && w.__cb_network?.getScale() >= 0.6
  })
}
// Tap a node where it is drawn, like a finger would, dragging the graph up
// first when the node is below the edge of the screen.
async function tapNode(p, id) {
  const f = await p.locator('.cb-graph-viewer__frame').boundingBox()
  const where = async () => graph(p).evaluate(n => {
    const c = window.__cb_network.canvasToDOM(window.__cb_network.getPosition(n))
    const r = document.getElementById('graph-container').getBoundingClientRect()
    return { x: c.x + r.x, y: c.y + r.y }
  }, id)
  let at = await where()
  if (at.y > f.height - 20) {
    const x = f.x + 6 // the empty left margin
    await p.mouse.move(x, f.y + f.height - 40)
    await p.mouse.down()
    await p.mouse.move(x, f.y + f.height - 340, { steps: 6 })
    await p.mouse.up()
    at = await where()
    assert(at.y > 0 && at.y < f.height, `${id} is not reachable by dragging`)
  }
  await p.touchscreen.tap(f.x + at.x, f.y + at.y)
}
async function shownPage(p, part) {
  await p.waitForFunction(x => {
    const f = document.querySelector('.cb-ide-content__frame')
    return f?.src.includes(x) && f.contentDocument?.readyState === 'complete' && f.contentDocument.querySelector('.page')
  }, part)
  return p.frames().find(f => f.url().includes(part))
}

const PARTS = {
  async layout({ browser, s }) {
    const p = await (await browser.newContext(phone)).newPage()
    await p.goto(s.url)
    await p.locator('.cb-card').first().waitFor()
    assert(await noSideScroll(p), 'home page scrolls sideways')
    assert(!(await p.locator('a[href="#/settings"]').isVisible()), 'Settings is visible')
    // The check above must be able to fail.
    await p.evaluate(() => { document.querySelector('.cb-header__logo').style.minWidth = '600px' })
    assert(!(await noSideScroll(p)), 'overflow check does not detect a wide header')

    await openChapter(p, s, CH4)
    await tab(p, 'read')
    assert.equal(await p.locator('.cb-book-pane__controls').isVisible(), false, 'controls shown with no concept')
    await tab(p, 'graph')
    await tapNode(p, 'baduanjin_full_set')
    const f = await shownPage(p, 'concept_baduanjin_full_set')
    assert.equal((await p.locator('.cb-ide-content__frame').boundingBox()).width, 390)
    assert(await noSideScroll(p), 'chapter page scrolls sideways')
    assert.equal(await p.locator('.cb-author-only:visible').count(), 0, 'authoring controls visible')
    const options = async i => p.locator('.cb-book-pane__select').nth(i).locator('option').evaluateAll(o => o.map(x => x.value))
    assert.deepEqual((await options(0)).sort(), ['claude-opus-5-6', 'claude-sonnet-5-5'])
    assert.deepEqual(await options(1), ['college'])
    assert.deepEqual(await options(2), ['en', 'zh'])
    await p.locator('.cb-book-pane__select').nth(0).selectOption('claude-opus-5-6')
    await shownPage(p, 'claude-opus-5-6/html/concept_baduanjin_full_set')
    await p.locator('.cb-book-pane__select').nth(2).selectOption('zh')
    await shownPage(p, 'college.zh/claude-opus-5-6')

    // One page with a table and one with a long formula, wherever they are.
    const find = re => catalog.flatMap(d => d.generated_concepts.map(c => `${BASE}domains/${d.id}/${c.file}`))
      .find(u => re.test(read(u)))
    for (const [what, re] of [['table', /<table[\s\S]*?<\/table>/], ['formula', /\$\$[^$]{60,}\$\$/]]) {
      const url = find(re)
      assert(url, `no page with a ${what}`)
      const [, d, node] = url.match(/domains\/([^/]+)\/.*concept_(.+?)(?:_zh)?\.html/)
      await openChapter(p, s, d)
      await graph(p).evaluate(n => window.selectNode(n), node)
      const page = await shownPage(p, `concept_${node}`)
      if (what === 'formula') await page.waitForSelector('mjx-container')
      await page.waitForFunction(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)
    }

    await openChapter(p, s, CH3)
    await tapNode(p, catalog.find(d => d.id === CH3).capstone)
    await shownPage(p, CH3)
    assert(!(await options(0)).includes('claude-opus-5-6'), 'offers a model without pages')

    // Desktop: side by side, all controls, no phone bars.
    const w = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage()
    await w.goto(`${s.url}#/domain/${CH4}`)
    await w.locator('.cb-ide-gen-btn').waitFor()
    assert.equal(await w.locator('.cb-narrow-only:visible').count(), 0)
    assert.equal(await w.locator('.cb-ide-toc').isVisible(), true)
    assert.equal(await w.locator('.cb-ide-left').isVisible(), true)
    assert((await options.call(null, 0)).length >= 1)
    assert.equal(await w.locator('.cb-book-pane__select').first().locator('option').count(), 7)
  },

  async graph({ browser, s }) {
    const context = await browser.newContext(phone)
    // Every chapter: size and learning order, a few chapters at a time.
    const queue = [...catalog]
    await Promise.all(Array.from({ length: 4 }, async () => {
      const p = await context.newPage()
      for (let d; (d = queue.shift());) {
        await openChapter(p, s, d.id)
        const check = () => graph(p).evaluate(() => {
          const net = window.__cb_network
          const width = document.getElementById('graph-container').clientWidth
          return window.__cb_RAW.nodes.every(n => {
            const b = net.getBoundingBox(n.id)
            return net.canvasToDOM({ x: b.left, y: 0 }).x >= 0 && net.canvasToDOM({ x: b.right, y: 0 }).x <= width
          }) && net.getScale() >= 0.6
            && window.__cb_RAW.nodes.every((a, i, all) => all.slice(i + 1).every(b => {
              const [p, q] = [net.getBoundingBox(a.id), net.getBoundingBox(b.id)]
              return p.right <= q.left || q.right <= p.left || p.bottom <= q.top || q.bottom <= p.top
            }))
        })
        assert(await check(), `${d.id}: does not fit or nodes overlap`)
        assert.equal(await graph(p).evaluate(() => getComputedStyle(document.querySelector('#notes-sidebar')).display), 'none')
        const wrong = await p.evaluate(() => {
          const viewer = document.querySelector('.cb-graph-viewer')
          const raw = document.querySelector('.cb-graph-viewer__frame').contentWindow.__cb_RAW
          return raw.nodes.flatMap(n => {
            const order = viewer.getLearningPath(n.id).map(x => x.id)
            return order.at(-1) !== n.id || raw.edges.some(e => order.includes(e.to) && !(order.indexOf(e.from) < order.indexOf(e.to) && order.includes(e.from)))
              ? [n.id] : []
          })
        })
        assert.deepEqual(wrong, [], `${d.id}: learning order`)
        // Capstone path listed before anything is chosen.
        await tab(p, 'path')
        assert.equal(await p.locator('.cb-ide-toc__list a').last().getAttribute('data-node-id'), d.capstone)
        await tab(p, 'graph')
        const other = await p.locator('.cb-lang-picker').inputValue() === 'zh' ? 'en' : 'zh'
        await p.locator('.cb-lang-picker').selectOption(other)
        assert(await check(), `${d.id}: does not fit after switching to ${other}`)
      }
    }))

    const p = await (await browser.newContext(phone)).newPage()
    await p.goto(s.url)
    await p.locator('.cb-card').first().waitFor()
    await openChapter(p, s, CH4)
    const target = catalog.find(d => d.id === CH4).capstone
    await tapNode(p, target)
    await p.waitForFunction(() => document.querySelector('.cb-ide-layout').dataset.view === 'read')
    await shownPage(p, `concept_${target}`)
    const ids = () => p.locator('.cb-ide-toc__list a').evaluateAll(a => a.map(x => x.dataset.nodeId))
    const order = await ids()
    const [prev, next] = ['first-child', 'last-child'].map(x => p.locator(`.cb-read-bar > .cb-btn:${x}`))
    assert(await next.isDisabled(), 'Next enabled at the end')
    for (const id of [order.at(-2), order.at(-3)]) { await prev.tap(); await shownPage(p, `concept_${id}`) }
    await next.tap()
    await shownPage(p, `concept_${order.at(-2)}`)
    assert.deepEqual(await ids(), order, 'path changed while moving along it')
    await tab(p, 'path')
    await p.locator('.cb-ide-toc__list a').first().tap()
    await shownPage(p, `concept_${order[0]}`)
    assert.equal(await view(p), 'read')
    assert(await prev.isDisabled(), 'Previous enabled at the start')

    // Back: read → path → read → graph → home.
    for (const v of ['path', 'read', 'graph']) {
      await p.goBack()
      assert.equal(await view(p), v)
    }
    assert.deepEqual(await graph(p).evaluate(() => window.__cb_network.getSelectedNodes()), [target])
    await p.goBack()
    await p.locator('.cb-card').first().waitFor()
  },

  async libs({ browser, s }) {
    const context = await browser.newContext(phone)
    const external = []
    await context.route(u => u.origin !== s.origin && u.protocol.startsWith('http'), r => { external.push(r.request().url()); return r.abort() })
    const p = await context.newPage()
    await openChapter(p, s, CH4)
    const pages = catalog.flatMap(d => d.generated_concepts.map(c => `${BASE}domains/${d.id}/${c.file}`))
    const diagram = pages.find(u => read(u).includes('class="mermaid"'))
    const formula = pages.find(u => /\$\$[^$]+\$\$/.test(read(u)) && !read(u).includes('class="mermaid"'))
    const f = await context.newPage()
    const asked = []
    f.on('request', r => asked.push(r.url()))
    await f.goto(s.origin + formula)
    await f.waitForSelector('mjx-container')
    assert(!asked.some(u => u.includes('mermaid')), 'Mermaid loaded on a page without a diagram')
    const g = await context.newPage()
    await g.goto(s.origin + diagram)
    await g.waitForSelector('pre.mermaid svg')
    assert.deepEqual(external, [])
  },

  async offline({ browser, s }) {
    const context = await browser.newContext(phone)
    const p = await context.newPage()
    await p.goto(s.url)
    await p.waitForFunction(() => navigator.serviceWorker.controller)
    const cdp = await context.newCDPSession(p)
    const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors')
    // Incognito-like test contexts always report `in-incognito`.
    assert.deepEqual(installabilityErrors.map(e => e.errorId).filter(e => e !== 'in-incognito'), [])
    assert((await cdp.send('Page.getAppManifest')).url.endsWith(`${BASE}manifest.webmanifest`))

    // Offline without a download: the chapter list works, an unsaved page says so.
    s.down = true
    await p.reload()
    await p.locator('.cb-card').first().waitFor()
    await p.goto(`${s.url}#/domain/${CH3}`)
    await p.waitForFunction(() => document.querySelector('.cb-graph-viewer__frame')?.contentDocument?.body?.hasAttribute('data-cb-offline'))
    s.down = false

    // Interrupted download, then resume.
    await p.goto(s.url)
    const button = p.locator('.cb-home-tools__download')
    const status = p.locator('.cb-home-tools__status')
    await button.waitFor()
    s.failAfter = s.hits.length + 200
    await button.tap()
    await p.waitForFunction(() => /incomplete/.test(document.querySelector('.cb-home-tools__status').textContent))
    s.failAfter = Infinity
    s.hits.length = 0
    await button.tap()
    await p.waitForFunction(() => /^Downloaded/.test(document.querySelector('.cb-home-tools__status').textContent), null, { timeout: 60000 })
    const files = new Set(catalog.flatMap(d => ['output/graph.html', ...[...d.generated_concepts, ...d.books].map(x => x.file)].map(f => `${BASE}domains/${d.id}/${f}`)))
    const fetched = s.hits.filter(u => u.endsWith('.html')).length
    assert(fetched < files.size - 150 && fetched > 0, `resume fetched ${fetched} of ${files.size}`)

    // Airplane mode: every graph and page, then one chapter by hand.
    s.down = true
    const missing = await p.evaluate(async urls => {
      const bad = []
      await Promise.all(urls.map(async u => { const r = await fetch(u).catch(() => null); if (!r?.ok || !(await r.text()).includes('</html>')) bad.push(u) }))
      return bad
    }, [...files])
    assert.deepEqual(missing, [])
    await p.reload()
    await p.locator('.cb-card').first().waitFor()
    assert.match(await status.textContent(), /^Downloaded/)
    await openChapter(p, s, CH4)
    const target = catalog.find(d => d.id === CH4).capstone
    await tapNode(p, target)
    await shownPage(p, `concept_${target}`)
    const pages = [...files]
    const f = await context.newPage()
    await f.goto(s.origin + pages.find(u => /\$\$[^$]+\$\$/.test(read(u))))
    await f.waitForSelector('mjx-container')
    await f.goto(s.origin + pages.find(u => read(u).includes('class="mermaid"')))
    await f.waitForSelector('pre.mermaid svg')
    s.down = false

    // A published correction shows at once; a slow network falls back to it.
    const url = pageUrl(CH4, target)
    const fixed = t => fs.readFileSync(path.join(DIST, url.slice(BASE.length)), 'utf8').replace('<main>', `<main><p id="fix">${t}</p>`)
    const fixText = () => f.locator('#fix').textContent()
    for (const t of ['first', 'second']) {
      s.replace[url] = fixed(t)
      await f.goto(s.origin + url)
      assert.equal(await fixText(), t)
    }
    s.replace[url] = fixed('third')
    s.delay = 8000
    const start = Date.now()
    await f.goto(s.origin + url, { waitUntil: 'commit' })
    const waited = Date.now() - start
    assert(waited >= 3500 && waited < 7000, `slow network: waited ${waited} ms`)
    assert.equal(await fixText(), 'second')
  },

  async notes({ browser, s }) {
    const context = await browser.newContext({ ...phone, acceptDownloads: true })
    await context.addInitScript(() => {
      window.shared = []
      navigator.share = async d => { window.shared.push(d); if (window.cancelShare) throw new DOMException('', 'AbortError') }
    })
    const p = await context.newPage()
    const note = p.locator('.cb-note-sheet__text')
    const open = async (d, node) => {
      await openChapter(p, s, d)
      await graph(p).evaluate(n => window.selectNode(n), node)
      await shownPage(p, `${d}/output/college`)
      if (!(await note.isVisible())) await p.locator('.cb-note-btn').tap()
    }
    // The same concept id in two chapters.
    const byName = new Map()
    catalog.forEach(d => new Set(d.generated_concepts.filter(c => c.language === 'en').map(c => c.name)).forEach(n => byName.set(n, [...(byName.get(n) || []), d.id])))
    const [shared, [a, b]] = [...byName].find(([, ds]) => ds.length > 1)

    await open(CH4, 'baduanjin_full_set')
    await p.locator('.cb-book-pane__select').nth(2).selectOption('zh')
    await shownPage(p, 'college.zh/claude-sonnet-5-5')
    await p.locator('.cb-note-btn').tap()
    await note.fill('第二式：左右写反了\nsecond line')
    await p.locator('.cb-book-pane__select').nth(0).selectOption('claude-opus-5-6')
    await shownPage(p, 'college.zh/claude-opus-5-6')
    assert.equal(await note.inputValue(), '', 'note leaked to another model')
    await p.locator('.cb-book-pane__select').nth(2).selectOption('en')
    await shownPage(p, 'college.en/claude-opus-5-6')
    assert.equal(await note.inputValue(), '', 'note leaked to another language')
    await open(a, shared)
    await note.fill('note in chapter A')
    await open(b, shared)
    assert.equal(await note.inputValue(), '', 'note leaked to another chapter')

    await p.reload()
    await open(a, shared)
    assert.equal(await note.inputValue(), 'note in chapter A')

    await p.goto(s.url)
    await p.locator('.cb-home-tools__notes').tap()
    const text = await p.evaluate(() => window.shared[0].text)
    for (const id of [CH4, a]) assert(text.includes(`(${id})`), `${id} missing from export`)
    assert(text.includes('> 第二式：左右写反了\n> second line'))
    const paths = [...text.matchAll(/^- Page: (.+)$/gm)].map(m => m[1])
    assert.equal(paths.length, 2)
    paths.forEach(f => assert(fs.existsSync(path.join(ROOT, f)), `${f} does not exist`))
    assert(paths.some(f => f.includes('college.zh/claude-sonnet-5-5')))

    // Cancelled share keeps the notes; no share menu means a download.
    await p.evaluate(() => { window.cancelShare = true })
    await p.locator('.cb-home-tools__notes').tap()
    assert.match(await p.locator('.cb-home-tools__notes').textContent(), /2/)
    await p.evaluate(() => { navigator.share = undefined })
    const [download] = await Promise.all([p.waitForEvent('download'), p.locator('.cb-home-tools__notes').tap()])
    assert.equal(fs.readFileSync(await download.path(), 'utf8'), text)

    p.on('dialog', d => d.accept())
    await open(a, shared)
    await p.locator('.cb-note-sheet__actions .cb-btn').first().tap()
    assert.equal(await note.inputValue(), '')
    await p.goto(s.url)
    assert.match(await p.locator('.cb-home-tools__notes').textContent(), /1/)
  },
}

const names = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(PARTS)
const unknown = names.filter(n => !PARTS[n])
if (unknown.length) throw new Error(`Unknown part: ${unknown}. Parts: ${Object.keys(PARTS)}`)
const launched = await chromium.launch()
const browser = {
  async newContext(options) {
    const context = await launched.newContext(options)
    context.setDefaultTimeout(WAIT_MS)
    return context
  },
}
const results = await Promise.all(names.map(async name => {
  const s = await serve()
  const start = Date.now()
  let error = null
  try { await PARTS[name]({ browser, s }) } catch (e) { error = e }
  s.close()
  console.log(`${error ? 'FAIL' : 'ok  '} ${name} (${((Date.now() - start) / 1000).toFixed(1)} s)`)
  if (error) console.log(error.stack)
  return !error
}))
await launched.close()
process.exit(results.every(Boolean) ? 0 : 1)
