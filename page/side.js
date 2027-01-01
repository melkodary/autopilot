// The side: what belongs to what is open.
import {go, nightAt, taskAt} from './address.js'
import {nights, queue, running, settings} from './data.js'
import {TONE, count, date, el, head, icon, link, panel, several, upper} from './dom.js'
import {fields} from './form.js'
import {word} from './onward.js'
import {starting} from './task.js'
import {typeMark} from './types.js'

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

const line = (id, href, on, ...kids) => el('li', {}, link(id, href, {className: 'line', 'aria-current': on ? 'true' : null}, ...kids))
const list = (name, more, ...lines) => panel('', head(name, more), el('ul', {className: 'lines'}, lines))

// The five settings that change most often, as they are now. A press goes to that setting.
const QUICK = [['features.wait_until_away', 'Wait until I\u2019m away'], ['features.pause_when_back', 'Pause when I\u2019m back'], ['features.stack_by_default', 'Start before the merge'],
  ['orchestrator.model', 'Model'], ['orchestrator.effort', 'Effort']]
export function quickPanel() {
  if (!settings) return null
  return list('Quick controls', link('all-settings', '#settings', {className: 'push'}, 'All settings'), QUICK.map(([key, name]) => {
    const s = settings.find(s => s.key === key), id = `quick-${key}`
    if (!s) return null
    const row = line(id, '#settings', false, el('span', {className: 'grow'}, name), el('span', {className: s.value === true ? 'green' : s.value === false ? 'soft' : ''}, s.kind === 'tick' ? (s.value ? 'On' : 'Off') : upper(s.value)), icon('go'))
    row.firstChild.onclick = e => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) go('#settings', `t-${key}`) }
    return row
  }))
}

// What was merged, closed or put away lately.
export function donePanel() {
  const done = queue?.recent || []
  return done.length ? list('Recently done', [count(done.length), link('open-done', '#queue', {className: 'push', 'data-aim': 'done'}, 'In the queue')],
    done.slice(0, 3).map(t => line(`side-done-${t.id}`, taskAt(t.id), false, el('span', {className: 'grow'}, t.name), el('span', {className: 'mono soft'}, date(t.at).split(' ').slice(1).join(' '))))) : null
}

const SAID = {Running: 'running', Question: 'question', Failed: 'failed', 'Too fast': 'too fast', 'Partly done': 'partly done', 'Hit a usage limit': 'over a limit', Stopped: 'stopped', Paused: 'paused', Done: 'done'}
function counts(night, follow = false) {  // how each task ended. One that was paused and went on counts once
  const last = Object.values(Object.fromEntries(night.tasks.filter(t => !t.round === !follow).flatMap(t => Object.entries(t.each || {'': t.status}).map(([task, s]) => [`${t.repo} ${t.name} ${t.round} ${task}`, s]))))
  return Object.keys(SAID).map(s => [s, last.filter(x => x === s).length]).filter(c => c[1])
}
const said = ([status, n]) => status === 'Question' ? several(n, 'question') : `${n} ${SAID[status]}`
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

export const segment = t => el('i', {style: `background:var(--${TONE[t.status]})`})
// A night in one link: its label, a mark for each task, and how they ended.
export const nightLine = (n, id, className, on) => link(id, nightAt(n), {className, 'aria-current': on ? 'true' : null}, el('span', {className: 'grow'}, n.label),
  el('span', {className: 'mini', ariaHidden: 'true'}, n.tasks.length ? n.tasks.map(segment) : el('i')), el('span', {className: 'under soft'}, tally(n)))
export function nightsList(at = -1) {
  if (!nights?.length) return null
  const [from, to] = around(nights, at, at < 0 ? 5 : 7)
  return list('Nights', null, nights.slice(from, to).map((n, i) => el('li', {}, nightLine(n, `side-night-${n.id}`, 'line night', from + i === at))))
}
export const ranList = (night, at) => list(night.label, count(night.tasks.length), night.tasks.map((t, i) => line(`side-ran-${i + 1}`, nightAt(night, i + 1), i === at,
  el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, t.name), el('span', {className: 'mini', title: t.status}, segment(t), el('span', {className: 'sr'}, t.status)))))

const mark = (kind, t) => kind !== 'running' && starting.has(t.id) ? ['Starting', 'soft'] : ({needs: [t.kind, TONE[t.kind]], running: ['Running', 'green'],
  paused: ['Paused', 'soft'], next: [queue.tonight.indexOf(t) + 1, 'soft'], waiting: ['Waiting', 'soft'], ready: [word(t), 'soft']})[kind]
export function taskLines() {
  const groups = rows(queue)
  return KINDS.slice(0, -1).flatMap(kind => groups[kind].map(t => ({kind, t})))
}
export function tasksList(id) {
  const all = taskLines(), at = all.findIndex(l => l.t.id === id), [from, to] = around(all, at, 12)
  return !all.length ? null : list('Around it in the queue', link('side-queue', '#queue', {className: 'push'}, `All ${all.length}`), all.slice(from, to).map(({kind, t}) => {
    const [word, tone] = mark(kind, t)
    return line(`side-${t.id}`, taskAt(t.id), t.id === id, el('span', {className: `kind ${tone}`}, word), el('span', {className: 'grow'}, t.name), typeMark(t.type))
  }))
}

// What is next, with the task being written in its place.
export function nextList(editing) {
  if (!queue) return null
  const all = queue.tonight, at = all.findIndex(t => t.id === editing), {name, after, type} = editing ? {} : fields()
  const [from, to] = around(all, editing ? at : all.length, 7)
  return list(editing ? 'Next' : 'Where it lands in Next', [count(all.length + (editing || after ? 0 : 1)), all.length > 7 ? link('side-queue', '#queue', {className: 'push', 'data-aim': 'next'}, `All ${all.length}`) : null], all.slice(from, to).map((t, i) => line(`side-${t.id}`, taskAt(t.id), t.id === editing, el('span', {className: 'n'}, from + i + 1), el('span', {className: 'grow'}, t.name), typeMark(t.type))),
    editing ? null : el('li', {}, el('span', {className: 'line', 'aria-current': 'true'}, el('span', {className: 'n'}, after ? '\u2013' : all.length + 1),
      el('span', {className: 'grow'}, name || 'The new task'), typeMark(type), el('span', {className: 'chip green'}, after ? 'Waits' : 'New'))))
}
