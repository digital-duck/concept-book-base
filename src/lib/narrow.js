// The one definition of "phone layout": narrow screens, plus phones held
// sideways. CSS keys off the `cb-narrow` class on <html>, so the query is not
// repeated in style.css.
const _query = window.matchMedia('(max-width: 768px), (max-height: 500px) and (pointer: coarse)')

export const isNarrow = () => _query.matches

function _apply() {
  document.documentElement.classList.toggle('cb-narrow', _query.matches)
}
_apply()
_query.addEventListener('change', () => {
  _apply()
  window.dispatchEvent(new CustomEvent('cb:narrowChanged'))
})
