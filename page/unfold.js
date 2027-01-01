// The rows of the overview and the queue, which unfold in place. One is unfolded at a time.
import {taskAt} from './address.js'
import {draw} from './deck.js'
import {$, el, icon, keep} from './dom.js'
import {forgetRefusals, front} from './task.js'
import {kindTag} from './types.js'
/** @import {Task} from './server.js' */

let unfolded = keep('unfolded')  // the id of its task

// Whether the unfolded part of this task is on the screen, with its buttons.
export const unfoldedHere = id => !!$(`front-${id}`)

function toggle(id) {
  const top = () => $(`row-${id}`)?.getBoundingClientRect().top, before = top()
  unfolded = keep('unfolded', unfolded === id ? null : id)
  forgetRefusals(false)  // also what GitHub said of a PR: it is looked at anew
  draw()
  scrollBy(0, top() - before)  // the one that folded above it took room away
}

// Beside a name: the repo, and how long ago it asked, how long it runs, or when it starts.
/** @param {Task} t */
const meta = (t, last) => el('span', {className: 'meta'}, el('span', {className: 'mono repo'}, t.repo || 'Unknown repo'), el('span', {className: 'mono last'}, last || ''))

// What a row says: `first` before its name, `under` under it and `last` after it.
/** @param {Task} t */
export const face = (t, {first, under, last}) => [first, el('span', {className: 'grow'}, el('span', {className: 'name'}, el('b', {}, t.name), kindTag(t)), under ? el('span', {className: 'under small soft'}, under) : null), meta(t, last)]

// `first` stands before the name, `under` under it and `last` after it. `grip` moves the row, and `after` is what stays beside it.
// What is no task gives what it holds as `inside`.
/** @param {Task} t */
/** @param {string} kind @param {any} t @param {{first?: any, under?: any, last?: any, grip?: any, after?: any, more?: any, inside?: () => any, className?: string}} parts */
export function row(kind, t, {first, under, last, grip, after, more, inside, className = ''}) {
  const open = unfolded === t.id
  return el('li', {className: [grip ? 'movable' : '', className].join(' ').trim(), 'data-to': inside ? null : taskAt(t.id)}, el('div', {className: 'held'}, grip,
    el('button', {className: 'line', id: `row-${t.id}`, ariaExpanded: String(open), onclick: () => toggle(t.id)}, icon('go', 'turn'), face(t, {first, under, last})), after), more,
    open ? el('div', {className: 'front stack', id: `front-${t.id}`}, inside ? inside() : front(kind, t)) : null)
}
