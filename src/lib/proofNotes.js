// Proofreading notes, one per exact page (chapter + concept + level + language
// + model), kept in this browser only. The storage key carries the site's base
// path because every digital-duck.github.io site shares one localStorage.
const KEY = `cb-proof-notes:${import.meta.env.BASE_URL}`

const _id = p => [p.domain, p.node, p.level, p.lang, p.model].join('|')

function _read() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {} } catch (_) { return {} }
}

export function getNote(page) {
  return _read()[_id(page)]?.text || ''
}

// Returns false when the browser refused to store it (e.g. storage is full).
export function setNote(page, text) {
  const all = _read()
  if (text.trim()) all[_id(page)] = { ...page, text, ts: new Date().toISOString() }
  else delete all[_id(page)]
  try {
    localStorage.setItem(KEY, JSON.stringify(all))
    navigator.storage?.persist?.().catch(() => {})
    return true
  } catch (_) { return false }
}

export function noteCount() {
  return Object.keys(_read()).length
}

export function notesAsMarkdown() {
  const chapters = new Map()
  Object.values(_read())
    .sort((a, b) => a.domain.localeCompare(b.domain) || a.node.localeCompare(b.node) || _id(a).localeCompare(_id(b)))
    .forEach(n => chapters.set(n.domain, [...(chapters.get(n.domain) || []), n]))
  const out = [`# Proofreading notes (${new Date().toISOString().slice(0, 10)})`]
  for (const [domain, notes] of chapters) {
    out.push('', `## ${notes[0].chapter} (${domain})`)
    for (const n of notes) {
      out.push('', `### ${n.label} (${n.node})`, '',
        `- Version: ${n.level}, ${n.lang}, ${n.model}`,
        `- Page: public/domains/${domain}/${n.file}`, '',
        ...n.text.trim().split('\n').map(line => `> ${line}`))
    }
  }
  return out.join('\n') + '\n'
}

// Share menu when the browser has one, else a .md download. Never clears notes.
export async function exportNotes() {
  const text = notesAsMarkdown()
  if (navigator.share) {
    try {
      await navigator.share({ title: 'Proofreading notes', text })
      return
    } catch (err) {
      if (err.name === 'AbortError') return // the reader closed the menu
    }
  }
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }))
  a.download = `proofreading-notes-${new Date().toISOString().slice(0, 10)}.md`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
