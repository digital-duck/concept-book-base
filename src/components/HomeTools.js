// Phone-only strip on the home page: offline download and notes export.
import { getLocale, t } from '../i18n.js'
import { downloadAll, offlineState, offlineSupported, onProgress, progress } from '../lib/offline.js'
import { exportNotes, noteCount } from '../lib/proofNotes.js'

export function HomeTools() {
  const el = document.createElement('div')
  el.className = 'cb-home-tools cb-narrow-only'

  const download = document.createElement('button')
  download.type = 'button'
  download.className = 'cb-btn cb-home-tools__download'
  download.addEventListener('click', downloadAll)

  const status = document.createElement('span')
  status.className = 'cb-home-tools__status'
  status.setAttribute('role', 'status')

  const notes = document.createElement('button')
  notes.type = 'button'
  notes.className = 'cb-btn cb-home-tools__notes'
  notes.addEventListener('click', exportNotes)

  // The service worker, and so offline reading, exists only in a built site.
  if (import.meta.env.PROD && offlineSupported()) el.append(download, status)
  el.append(notes)

  function render() {
    const { run, done } = offlineState()
    const { running, finished, total } = progress
    download.disabled = running
    download.textContent = t(running ? 'offline.downloading' : run ? 'offline.retry' : done ? 'offline.update' : 'offline.download')
    status.textContent = running ? `${finished} / ${total || '…'}`
      : run ? t('offline.incomplete')
      : done ? t('offline.done', { date: new Date(done).toLocaleString(getLocale(), { dateStyle: 'medium', timeStyle: 'short' }) })
      : ''
    const count = noteCount()
    notes.hidden = !count
    notes.textContent = t('notes.export_all', { count })
  }
  render()
  const stop = onProgress(() => (el.isConnected ? render() : stop()))
  return el
}
