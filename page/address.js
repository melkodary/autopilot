// Which screen the address asks for, and getting from one to the next.
import {dragging} from './move.js'
import {$} from './dom.js'
import {forgetRefused} from './decisions.js'
import {draw, lines, trail} from './deck.js'
import {forgetRefusals} from './task.js'
import {leaveFields} from './quick.js'
import {reveal} from './queue.js'
import {checking} from './data.js'
import {forgetMockups} from './mockups.js'
/** @import {Night} from './server.js' */

const now = () => location.hash || '#'
export let here = now(), came = null  // the address shown, and the one before it
const opened = {}, scrolls = {}  // for each address: the link that was used there, and how far down it was
let aim = null, asking = false  // the group of the queue to go to, and whether the browser asks something
let wanted = null  // what gets the focus on the next screen, if not what usually does

export const taskAt = id => `#queue/${encodeURIComponent(id)}`
export const editAt = id => `#edit/${encodeURIComponent(id)}`
export const decisionsAt = (id, n) => `#decisions/${encodeURIComponent(id)}${n ? `/${n}` : ''}`
export const changesAt = (id, part) => `#add/${encodeURIComponent(id)}${part ? `/${part}` : ''}`  // the form of a new task that makes the changes to this one, or only a `part` of them
export const nextAt = id => `#next/${encodeURIComponent(id)}`  // the form of the task that comes after this research or spec
export const mockupAt = (id, pr, n = 1) => `#mockup/${encodeURIComponent(id)}/${pr}/${n}`  // the number of the PR, and which of its mockups
export const sessionAt = (id, agent) => `#session/${encodeURIComponent(id)}${agent ? `/${encodeURIComponent(agent)}` : ''}`  // what a worker wrote and ran, or its subagent
/** @param {Night} night @param {number} [n] */
export const nightAt = (night, n) => `#nights/${encodeURIComponent(night.id)}${n ? `/${n}` : ''}`

const LEVELS = {'': [1, 1], queue: [1, 2], ideas: [1, 1], nights: [1, 3], sessions: [1, 1], room: [1, 1], brake: [1, 1], stats: [1, 1], settings: [1, 1], add: [1, 3], next: [2, 2], edit: [2, 2], decisions: [2, 3], session: [2, 3], mockup: [4, 4]}
export function where() {
  try {
    const parts = here.slice(1).split('/').map(decodeURIComponent), [least, most] = LEVELS[parts[0]] || [9, 0]
    if (parts.length >= least && parts.length <= most && (parts.length === 1 || parts.every(Boolean))) return {screen: parts[0] || 'home', id: parts[1], n: parts[2], of: parts[3]}
  } catch {}  // not an address
  return {screen: 'unknown'}
}

export function go(address, focus = null) {
  scrolls[here] = scrollY
  aim = null
  wanted = address === here ? null : focus
  if (address !== here) location.hash = address
}
export const up = () => trail.at(-2)?.[1] || '#'

/** @param {HTMLElement} a */
const rowOf = a => a?.dataset.to ? /** @type {HTMLElement} */ (a.querySelector('[id^=row-]')) : a

function arrive() {
  const from = here, again = !!history.state?.seen, closing = again || from !== '#' && ['#', ...trail.map(t => t[1])].includes(now())
  if (from === now()) return
  if (again) scrolls[from] = scrollY  // by the browser's own buttons
  here = now()
  came = from
  history.replaceState({seen: true}, '')
  forgetRefusals()
  forgetRefused()
  leaveFields()
  forgetMockups()
  if (here !== '#queue') aim = null
  if (aim) reveal(aim)
  else if (closing && here === '#queue') reveal(null, from)
  const group = aim
  draw()  // goes to the group, if it is there
  if (group) return aim && $('title')?.focus()
  const links = /** @type {HTMLElement[]} */ ([...document.querySelectorAll('#main a, #main [data-to], #side a')]), last = opened[here] && $(opened[here])
  const first = wanted && $(wanted), row = !first && closing && (last?.getAttribute('href') === from ? last : rowOf(links.find(a => (a.dataset.to || a.getAttribute('href')) === from)) || last)
  wanted = null
  scrollTo(0, closing && !first ? scrolls[here] || 0 : 0)
  const to = first || row || null, focused = to || $('title')
  focused?.focus({preventScroll: true})
  to?.scrollIntoView({block: 'nearest'})
}

// Goes to the group that was asked for, once it is there.
export function aimed() {
  const group = aim && $(`group-${aim}`)
  if (!group && checking()) return
  if (aim && !group) $('title')?.focus()
  group?.scrollIntoView()
  group?.focus({preventScroll: true})
  aim = null
}

// The browser's own question. The key that answers it is not meant for the page.
export function ask(text) {
  asking = true
  const yes = confirm(text)
  setTimeout(() => { asking = false }, 200)
  return yes
}

history.scrollRestoration = 'manual'
history.replaceState({seen: true}, '')
addEventListener('hashchange', arrive)
addEventListener('click', e => {
  const a = /** @type {HTMLElement} */ (/** @type {Element} */ (e.target).closest?.('a[href^="#"]'))
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  if (a.closest('#main, #side')) opened[here] = a.id
  scrolls[here] = scrollY
  aim = a.dataset.aim || null
  if (!aim || a.getAttribute('href') !== here) return
  reveal(aim)  // it is on this screen already, so nothing else goes there
  draw()
})
addEventListener('keydown', e => {
  if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || dragging || asking || /** @type {Element} */ (e.target).closest?.('input:not(.quick input), textarea, select')) return
  const to = e.key === 'Escape' ? here !== '#' && !e.repeat && up() : lines.at < 0 ? null : lines.all[lines.at + ({ArrowLeft: -1, ArrowRight: 1}[e.key] ?? NaN)]
  if (!to) return
  e.preventDefault()
  go(to)
})
