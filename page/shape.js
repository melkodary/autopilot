// The shape of a night: a bar for each of its rows, along one line of time. Pointing at a bar or a row highlights both.
import {nightAt} from './address.js'
import {draw} from './deck.js'
import {$, TONE, clock, el, length} from './dom.js'
/** @import {Night} from './server.js' */

const MINUTE = 6e4, STEPS = [15, 30, 60, 120, 180, 360, 720].map(m => m * MINUTE)
const narrow = matchMedia('(width < 700px)')
let shown = null, pointed = null, keys = false  // the night on the screen, the address of the row or bar under the mouse, and whether the keyboard was used last

// The address of the row that is highlighted: the one under the mouse or the one the keyboard is on, whichever was used last.
function lit() {
  const focused = document.activeElement?.closest('.ran:focus-visible')?.getAttribute('href')
  return keys ? focused ?? pointed : pointed ?? focused
}
/** @param {Night} night */
export const isLit = (night, i) => nightAt(night, i + 1) === lit()

// The line above the strip. What it says of a task lies over the summary, which keeps its room, so nothing moves.
function line() {
  const t = shown.tasks.find((_, i) => isLit(shown, i))
  return el('div', {id: 'about', className: `about soft${t ? ' on' : ''}`}, el('p', {}, shown.text),
    t ? el('p', {className: 'one'}, el('span', {className: 'one-line'}, t.name), el('span', {}, ` \u00b7 ${clock(t.from)} \u00b7 ${length(t.to - t.from)} \u00b7 ${t.status}`)) : null)
}
/** @param {Night} night */
export function summary(night, text) {
  shown = night.tasks.length > 1 ? {...night, text} : null
  return shown ? line() : el('p', {className: 'soft'}, text)
}

function light() {
  if (!shown || !$('about')) return
  const now = line()
  if (!$('about').isEqualNode(now)) $('about').replaceWith(now)
  for (const e of /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('[data-ran]'))) e.classList.toggle('on', e.dataset.ran === lit())
}

// The steps that the time is divided in: from the last one before the first task to the first one after the last.
function axis(first, last) {
  const d = new Date(first), midnight = first - ((d.getHours() * 60 + d.getMinutes()) * MINUTE + first % MINUTE)
  const over = step => {
    const start = midnight + Math.floor((first - midnight) / step) * step
    return {step, start, steps: Math.max(1, Math.ceil((last - start) / step))}
  }
  const all = STEPS.map(over)
  return all.find(a => a.steps <= (narrow.matches ? 3 : 6)) || all.at(-1)
}

/** @param {Night} night */
export function shape(night) {
  const {tasks} = night
  if (tasks.length < 2) return null
  const {step, start, steps} = axis(Math.min(...tasks.map(t => t.from)), Math.max(...tasks.map(t => t.to)))
  const part = ms => `${ms / (step * steps) * 100}%`, place = (from, to) => `left:min(${part(from - start)},100% - 4px);width:${part(to - from)}`
  const gaps = []
  let end = Infinity
  for (const t of [...tasks].sort((a, b) => a.from - b.from)) {
    if (t.from - end >= 30 * MINUTE) gaps.push(el('span', {className: 'gap', style: place(end, t.from)}, el('span', {}, `Nothing ran \u00b7 ${length(t.from - end)}`)))
    end = end === Infinity ? t.to : Math.max(end, t.to)
  }
  return el('div', {className: 'shape', ariaHidden: 'true'}, el('div', {className: 'bars'}, gaps, tasks.map((t, i) => {
    const above = tasks.filter(o => o.to - o.from > t.to - t.from).length + 1  // the shorter one is on top
    const covered = tasks.some((o, j) => o.from < t.to && o.to > t.from && (o.to - o.from < t.to - t.from || o.to - o.from === t.to - t.from && j > i))
    const at = place(t.from, t.to)
    return [el('span', {className: `bar${isLit(night, i) ? ' on' : ''}`, 'data-ran': nightAt(night, i + 1), style: `${at};z-index:${above};background:var(--${TONE[t.status]})`,
      onclick: e => $(`ran-${i + 1}`).dispatchEvent(new MouseEvent('click', e))}, covered ? null : el('span', {}, t.name)), el('span', {className: 'ring', style: at})]
  })), el('div', {className: 'axis mono soft'}, Array.from({length: steps}, (_, i) => el('span', {style: `left:${i / steps * 100}%`}, clock(start + i * step)))))
}

narrow.onchange = draw
// Watched on the whole page: a refresh may draw a bar or a row again while the mouse is on it. A finger doesn't point, it opens.
const point = at => { if (at !== pointed) { pointed = at; light() } }
addEventListener('pointerover', e => point(e.pointerType === 'touch' ? null : /** @type {HTMLElement} */ (/** @type {Element} */ (e.target).closest?.('[data-ran]'))?.dataset.ran ?? null))
document.documentElement.addEventListener('pointerleave', () => point(null))
// Only a real move takes over from the keyboard: a page that scrolls or is drawn again under a still mouse doesn't.
addEventListener('pointermove', e => { if (keys && (e.movementX || e.movementY)) { keys = false; light() } })
addEventListener('keydown', e => { if (['Tab', 'Escape'].includes(e.key)) keys = true }, true)
addEventListener('focusin', light)
addEventListener('focusout', light)
