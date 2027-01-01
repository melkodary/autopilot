// PRs that are built on each other: their rows together in the queue and on the overview, and the panel on each one's task.
import {taskAt} from './address.js'
import {queue} from './data.js'
import {count, el, head, icon, link, panel} from './dom.js'
import {stackHead, stackOf} from './merge.js'
import {rows} from './side.js'
/** @import {StackPr, Task} from './server.js' */

/** @param {Task} t */
const waits = t => !!t.pr && (t.kind === 'Review' || t.kind === 'Partly done')  // for the owner, with an open PR

// The tasks that need you and follow each other in this one's stack, the one that is merged first at the front. Nothing if it is alone there.
/** @param {Task} t @returns {Task[]} */
function around(t) {
  const needs = rows(queue).needs, there = (t.stacked || []).map(id => needs.find(n => n.id === id && waits(n))), at = there.findIndex(n => n?.id === t.id)
  if (at < 0) return []
  const from = there.slice(0, at).findLastIndex(n => !n) + 1, gap = there.indexOf(undefined, at), found = there.slice(from, gap < 0 ? there.length : gap)
  return found.length > 1 ? found : []
}

// The rows of what needs you, with those of a stack together where the first of them would stand. `draw` makes a row, and `most` is how many are
// drawn. Where a filter hides one of a stack, the others are normal rows. Only with `merges` they have their button.
/** @param {Task[]} list @param {(t: Task) => any} draw @param {{most?: number, merges?: boolean}} [how] */
export function needRows(list, draw, {most = Infinity, merges = false} = {}) {
  const done = new Set(), out = []
  let room = most
  for (const t of list) {
    if (room < 1) break
    if (done.has(t.id)) continue
    const all = around(t), whole = all.length && all.every(a => list.some(x => x.id === a.id)), shown = (whole ? all : [t]).slice(0, room)
    for (const a of whole ? all : [t]) done.add(a.id)
    room -= shown.length
    out.push(whole ? el('li', {className: 'together'}, stackHead(all, merges), el('ol', {className: 'lines'}, shown.map(draw))) : draw(t))
  }
  return out
}

const mark = () => icon('stacked')
// Beside the type of a task, on its own screen.
/** @param {Task} t */
export const stackTag = t => t.stacked ? el('span', {className: 'tag', title: `Merged as number ${t.stacked.indexOf(t.id ?? t.task) + 1}`}, mark(), `Stack ${t.stacked.indexOf(t.id ?? t.task) + 1} of ${t.stacked.length}`) : null

/** @param {StackPr} p */
const rung = (p, i) => el('span', {className: `rung ${p.state}`}, el('b', {}, p.state === 'merged' ? icon('passed') : i + 1))
// Each PR of the stack that this task is in.
/** @param {Task} t */
export function stackPanel(t) {
  if (!t.stacked) return null
  const stack = stackOf(t.id ?? t.task), prs = stack?.prs || []
  return panel('', head('Stack', count(t.stacked.length), el('span', {className: 'soft'}, '1 is merged first')), !prs.length ? el('p', {className: 'body small soft'}, stack === undefined ? 'Checking the PRs\u2026' : 'The PRs can\u2019t be read now.')
    : el('ol', {className: 'lines rail'}, prs.map((p, i) => el('li', {}, link(`stack-pr-${p.task}`, taskAt(p.task), {className: 'line', 'aria-current': p.task === (t.id ?? t.task) ? 'true' : null}, rung(p, i),
      el('span', {className: 'grow'}, el('span', {className: 'name'}, el('b', {}, p.name), el('span', {className: 'mono soft'}, `#${p.number}`)),
        el('span', {className: 'under small soft'}, i ? `Built on ${prs[i - 1].name}` : 'Goes straight into main')), el('span', {className: `how ${p.colour}`}, p.word))))))
}
