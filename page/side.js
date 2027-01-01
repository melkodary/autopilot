// The side: what belongs to what is open.
import {nightAt, taskAt} from './address.js'
import {nights, queue, running} from './data.js'
import {TONE, count, date, el, head, icon, link, panel, several} from './dom.js'
import {fields} from './form.js'
import {word} from './onward.js'
import {starting} from './task.js'
import {autoTag, typeMark} from './types.js'
/** @import {Item, Night, Task} from './server.js' */

const KINDS = ['needs', 'running', 'paused', 'next', 'waiting', 'ready', 'done']  // those that are ready are merged, and their next step is offered
export const rows = q => ({needs: q.needs.map(n => ({...n, id: n.task, ask: n.title === n.name ? '' : n.title})), running: running(q),
  paused: q.paused, next: q.tonight, waiting: q.waiting, ready: q.onward || [], done: q.recent})

export function find(id) {
  const groups = queue && rows(queue)
  for (const kind of groups ? ['running', ...KINDS] : []) {
    const t = groups[kind].find(t => t.id === id)
    if (t) return {kind, t}
  }
}

// A task that is in a group now: {m: the task, n: its place in it, t: the group, kind: where that is}.
export function member(id) {
  const found = queue?.inside?.[id] && find(queue.inside[id]), all = Array.isArray(found?.t.group) ? found.t.group : [], n = all.findIndex(m => m.id === id)
  return n < 0 ? null : {...found, m: {...all[n], repo: found.t.repo}, n}
}

export const line = (id, href, on, ...kids) => el('li', {}, link(id, href, {className: 'line', 'aria-current': on ? 'true' : null}, ...kids))
export const list = (name, more, ...lines) => panel('', head(name, more), el('ul', {className: 'lines'}, lines))

// What was merged, closed or put away lately.
export function donePanel() {
  const done = queue?.recent || []
  return done.length ? list('Recently done', [count(done.length), link('open-done', '#queue', {className: 'push', 'data-aim': 'done'}, 'In the queue')],
    done.slice(0, 3).map(t => line(`side-done-${t.id}`, taskAt(t.id), false, el('span', {className: 'grow'}, t.name), autoTag(t), el('span', {className: 'mono soft'}, date(t.at).split(' ').slice(1).join(' '))))) : null
}

const SAID = {Running: 'running', Question: 'question', Failed: 'failed', 'Too fast': 'too fast', 'Partly done': 'partly done', 'Hit a usage limit': 'over a limit', Stopped: 'stopped', Paused: 'paused', Done: 'done'}
/** @param {Night} night */
function counts(night, follow = false) {  // how each task ended. One that was paused and went on counts once
  const last = Object.values(Object.fromEntries(night.tasks.filter(t => !t.round === !follow).flatMap(t => Object.entries(t.each || {'': t.status}).map(([task, s]) => [`${t.repo} ${t.name} ${t.round} ${task}`, s]))))
  return Object.keys(SAID).map(s => [s, last.filter(x => x === s).length]).filter(c => c[1])
}
const said = ([status, n]) => status === 'Question' ? several(n, 'question') : `${n} ${SAID[status]}`
/** @param {Night} night */
function tally(night) {
  const all = counts(night)
  return [...[...all.filter(c => c[0] === 'Done'), ...all.filter(c => c[0] !== 'Done')].map(said), ...counts(night, true).map(([status, n]) => `${several(n, 'follow-up')} ${SAID[status]}`)].join(', ') || 'Nothing ran'
}

// The lines around the open one, when there are too many.
function around(list, at, most) {
  if (list.length <= most) return [0, list.length]
  const from = Math.min(Math.max(0, at - Math.floor(most / 2)), list.length - most)
  return [from, from + most]
}

/** @param {Task} t */
export const segment = t => el('i', {style: `background:var(--${TONE[t.status]})`})
// A night in one link: its label, a mark for each task, and how they ended.
/** @param {Night} n */
export const nightLine = (n, id, className, on) => link(id, nightAt(n), {className, 'aria-current': on ? 'true' : null}, el('span', {className: 'grow'}, n.label),
  el('span', {className: 'mini', ariaHidden: 'true'}, n.tasks.length ? n.tasks.map(segment) : el('i')), el('span', {className: 'under soft'}, tally(n)))
export function nightsList(at = -1) {
  if (!nights?.length) return null
  const [from, to] = around(nights, at, at < 0 ? 5 : 7)
  return list('Nights', null, nights.slice(from, to).map((n, i) => el('li', {}, nightLine(n, `side-night-${n.id}`, 'line night', from + i === at))))
}
/** @param {Night} night */
export const ranList = (night, at) => list(night.label, count(night.tasks.length), night.tasks.map((t, i) => line(`side-ran-${i + 1}`, nightAt(night, i + 1), i === at,
  el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, t.name), el('span', {className: 'mini', title: t.status}, segment(t), el('span', {className: 'sr'}, t.status)))))

/** @param {Task} t */
export const mark = (kind, t) => kind !== 'running' && starting.has(t.id) ? ['Starting', 'soft'] : ({needs: [t.kind, TONE[t.kind]], running: ['Running', 'green'],
  paused: ['Paused', 'soft'], next: [queue.tonight.indexOf(/** @type {Item} */ (t)) + 1, 'soft'], waiting: ['Waiting', 'soft'], ready: [word(t), 'soft']})[kind]
export function taskLines() {
  const groups = rows(queue)
  return KINDS.slice(0, -1).flatMap(kind => groups[kind].map(t => ({kind, t})))
}
export function tasksList(id) {
  const all = taskLines(), at = all.findIndex(l => l.t.id === id), [from, to] = around(all, at, 12)
  return !all.length ? null : list('Around it in the queue', link('side-queue', '#queue', {className: 'push'}, `All ${all.length}`), all.slice(from, to).map(({kind, t}) => {
    const [word, tone] = mark(kind, t)
    return line(`side-${t.id}`, taskAt(t.id), t.id === id, el('span', {className: `kind ${tone}`}, word), el('span', {className: 'grow'}, t.name), autoTag(t), typeMark(t.type))
  }))
}

// What is next, with the task being written in its place.
export function nextList(editing) {
  if (!queue) return null
  editing = member(editing)?.t.id || editing
  const all = queue.tonight, at = all.findIndex(t => t.id === editing), {name, after, type, auto_merge} = editing ? {} : fields()
  const [from, to] = around(all, editing ? at : all.length, 7)
  return list(editing ? 'Next' : 'Where it lands in Next', [count(all.length + (editing || after ? 0 : 1)), all.length > 7 ? link('side-queue', '#queue', {className: 'push', 'data-aim': 'next'}, `All ${all.length}`) : null], all.slice(from, to).map((t, i) => line(`side-${t.id}`, taskAt(t.id), t.id === editing, el('span', {className: 'n'}, from + i + 1), el('span', {className: 'grow'}, t.name), autoTag(t), typeMark(t.type))),
    editing ? null : el('li', {}, el('span', {className: 'line', 'aria-current': 'true'}, el('span', {className: 'n'}, after ? '\u2013' : all.length + 1),
      el('span', {className: 'grow'}, name || 'The new task'), autoTag({auto_merge}), typeMark(type), el('span', {className: 'chip green'}, after ? 'Waits' : 'New'))))
}
