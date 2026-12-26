// Proofreading note for the page being read: a toggle button plus an editor
// that opens above the reading bar. setPage(null) when no page is shown.
import { i18n, t } from '../i18n.js'
import { getNote, setNote, exportNotes } from '../lib/proofNotes.js'

export function NoteEditor() {
  let page = null

  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'cb-btn cb-note-btn'
  i18n(button, 'notes.button')
  button.disabled = true

  const sheet = document.createElement('div')
  sheet.className = 'cb-note-sheet'
  sheet.hidden = true

  const text = document.createElement('textarea')
  text.className = 'cb-note-sheet__text'
  text.rows = 4
  i18n(text, 'notes.placeholder', { attr: 'placeholder' })

  const status = document.createElement('p')
  status.className = 'cb-note-sheet__hint'
  i18n(status, 'notes.kept_here')

  const actions = document.createElement('div')
  actions.className = 'cb-note-sheet__actions'
  const action = (key, fn) => {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = 'cb-btn'
    i18n(b, key)
    b.addEventListener('click', fn)
    actions.appendChild(b)
  }
  action('notes.delete', () => {
    if (!text.value || !window.confirm(t('notes.delete_confirm'))) return
    text.value = ''
    save()
  })
  action('notes.export', exportNotes)
  action('notes.close', () => { sheet.hidden = true })
  sheet.append(text, status, actions)

  function mark() {
    button.classList.toggle('cb-note-btn--has', !!page && !!getNote(page))
  }
  function save() {
    if (!page) return
    i18n(status, setNote(page, text.value) ? 'notes.kept_here' : 'notes.not_saved')
    mark()
  }
  text.addEventListener('input', save)
  button.addEventListener('click', () => {
    sheet.hidden = !sheet.hidden
    if (!sheet.hidden) text.focus()
  })

  return {
    button,
    sheet,
    setPage(next) {
      page = next
      button.disabled = !page
      if (!page) sheet.hidden = true
      text.value = page ? getNote(page) : ''
      mark()
    },
  }
}
