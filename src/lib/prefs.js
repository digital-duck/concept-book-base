// Client-side user preferences (localStorage — survive reloads, unlike the
// in-memory backend settings).
const LEVELS = ['intro', 'core', 'college', 'research']
const KEY = 'cb.defaultLevel'

/** User's preferred default level, or '' to use each domain's own default. */
export function getDefaultLevel() {
  try {
    const v = localStorage.getItem(KEY)
    return LEVELS.includes(v) ? v : ''
  } catch (_) { return '' }
}

export function setDefaultLevel(v) {
  try {
    if (LEVELS.includes(v)) localStorage.setItem(KEY, v)
    else localStorage.removeItem(KEY)
  } catch (_) {}
}

export { LEVELS }
