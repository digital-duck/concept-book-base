// Vite build plugin: makes dist/ self-contained and installable. Sources under
// public/domains/ are never edited; only their copies in dist/ are.
//  1. copies MathJax, Mermaid and vis-network from node_modules to dist/vendor/
//  2. points the generated pages at those copies, and drops the Mermaid tags
//     from pages without a diagram
//  3. fails the build if a page still loads a script or style from another site
//  4. writes dist/sw.js from src/sw.js with the list of files to save
import { createHash } from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)))

// MathJax loads its fonts and TeX extensions relative to the main script.
const VENDOR = {
  'mathjax/tex-chtml.js': 'mathjax/es5/tex-chtml.js',
  'mathjax/input/tex/extensions': 'mathjax/es5/input/tex/extensions',
  'mathjax/output/chtml/fonts/woff-v2': 'mathjax/es5/output/chtml/fonts/woff-v2',
  'mermaid.min.js': 'mermaid/dist/mermaid.min.js',
  'vis-network.min.js': 'vis-network/standalone/umd/vis-network.min.js',
}
const REWRITE = [
  [/https:\/\/cdn\.jsdelivr\.net\/npm\/mathjax@[^/"]+\/es5\/tex-chtml\.js/g, 'mathjax/tex-chtml.js'],
  [/https:\/\/cdn\.jsdelivr\.net\/npm\/mermaid@[^/"]+\/dist\/mermaid\.min\.js/g, 'mermaid.min.js'],
  [/https:\/\/unpkg\.com\/vis-network@[^/"]+\/standalone\/umd\/vis-network\.min\.js/g, 'vis-network.min.js'],
]
const MERMAID_TAGS = /<script src="[^"]*mermaid[^"]*"><\/script>\s*|<script>mermaid\.initialize\([^<]*<\/script>\s*/g
const EXTERNAL = /<script[^>]+src="https?:|<link[^>]+rel="stylesheet"[^>]+href="https?:/

function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(e =>
    e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)])
}

export default function site() {
  let config
  return {
    name: 'cb-site',
    apply: 'build',
    configResolved(c) { config = c },
    closeBundle() {
      const dist = path.resolve(config.root, config.build.outDir)
      for (const [to, from] of Object.entries(VENDOR)) {
        fs.cpSync(path.join(ROOT, 'node_modules', from), path.join(dist, 'vendor', to), { recursive: true })
      }

      const external = []
      for (const file of walk(path.join(dist, 'domains')).filter(f => f.endsWith('.html'))) {
        const source = fs.readFileSync(file, 'utf8')
        let html = source.includes('class="mermaid"') ? source : source.replace(MERMAID_TAGS, '')
        for (const [from, to] of REWRITE) html = html.replace(from, `${config.base}vendor/${to}`)
        if (EXTERNAL.test(html)) external.push(path.relative(dist, file))
        if (html !== source) fs.writeFileSync(file, html)
      }
      if (external.length) {
        throw new Error(`${external.length} page(s) still load files from another site; ` +
          `add the address to REWRITE in scripts/vite-site.mjs. First: ${external[0]}`)
      }

      const hash = createHash('sha256').update(fs.readFileSync(path.join(ROOT, 'src/sw.js')))
      const files = walk(dist)
        .map(f => path.relative(dist, f).split(path.sep).join('/'))
        .filter(f => !f.startsWith('domains/') && f !== 'sw.js' && !path.basename(f).startsWith('.'))
        .sort()
      files.forEach(f => hash.update(f).update(fs.readFileSync(path.join(dist, f))))
      const sw = fs.readFileSync(path.join(ROOT, 'src/sw.js'), 'utf8')
        .replace('__FILES__', () => JSON.stringify(['', ...files]))
        .replace("'__VERSION__'", `'${hash.digest('hex').slice(0, 12)}'`)
      fs.writeFileSync(path.join(dist, 'sw.js'), sw)
    },
  }
}
