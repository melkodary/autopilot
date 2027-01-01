// The side: everything that is not open, in brief.
import {nightAt, taskAt} from './address.js'
import {nights, queue, running, usage} from './data.js'
import {TONE, el, icon, link, panel, several, since} from './dom.js'
import {fields} from './form.js'
import {starting} from './task.js'
import {typeMark} from './types.js'

const KINDS = ['needs', 'running', 'paused', 'next', 'waiting', 'done']
export const rows = q => ({needs: q.needs.map(n => ({...n, id: n.task, ask: n.title === n.name ? '' : n.title})), running: running(q),
  paused: q.paused, next: q.tonight, waiting: q.waiting, done: q.recent})

export function find(id) {
  const groups = queue && rows(queue)
  for (const kind of groups ? ['running', ...KINDS] : []) {
    const t = groups[kind].find(t => t.id === id)
    if (t) return {kind, t}
  }
}

const tile = (what, href, name, text, tone = '', aim) => link(`tile-${what}`, href, {className: `tile ${tone === 'amber' ? 'alert' : ''}`, 'data-aim': aim},
  el('span', {className: 'label'}, name), el('span', {className: `mono small ${tone}`}, text), icon('go'))

// One line for each panel of the home screen and for the latest run, without what the screen already shows.
export function tiles(...without) {
  const q = queue && rows(queue), night = nights?.[0], shown = what => !without.includes(what)
  return [
    shown('running') && running().length > 1 ? tile('running', '#queue', 'Running', several(running().length, 'task'), 'green', 'running')
      : shown('running') && running().length ? tile('running', taskAt(running()[0].id), 'Running', since(running()[0].from), 'green') : null,
    shown('needs') && q?.needs.length ? tile('needs', '#queue', 'Needs you', q.needs.length, 'amber', 'needs') : null,
    shown('next') && q ? tile('next', '#queue', 'Next', q.next.length || 'Nothing ready', '', 'next') : null,
    shown('night') && nights ? tile('night', night ? nightAt(night) : '#nights', 'Latest run', night ? tally(night) : 'No nights yet') : null,
    shown('room') ? tile('room', '#room', 'Room', roomText()) : null]
}
export const doneTile = () => queue?.recent.length ? tile('done', '#queue', 'Recently done', queue.recent.length, '', 'done') : null
export const roomText = () => !usage ? 'Reading usage\u2026' : usage.limits.length ? usage.limits.map(l => `${l.used}%`).join(' \u00b7 ') + (usage.live ? '' : ', last run') : 'Usage unknown'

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

const list = (name, ...lines) => panel('', el('div', {className: 'head'}, el('h2', {}, name)), el('ul', {className: 'lines'}, lines))
const line = (id, href, on, ...kids) => el('li', {}, link(id, href, {className: 'line', 'aria-current': on ? 'true' : null}, ...kids))

export const segment = t => el('i', {style: `background:var(--${TONE[t.status]})`})
export function nightsList(at = -1) {
  if (!nights?.length) return null
  const [from, to] = around(nights, at, at < 0 ? 5 : 7)
  return list('Nights', nights.slice(from, to).map((n, i) => {
    const worst = counts(n)[0] || counts(n, true)[0]
    return line(`side-night-${n.id}`, nightAt(n), from + i === at, el('span', {className: 'grow'}, n.label),
      el('span', {className: 'mini', ariaHidden: 'true'}, n.tasks.length ? n.tasks.map(segment) : el('i')),
      el('span', {className: `small last ${worst ? TONE[worst[0]] : 'soft'}`}, tally(n)))
  }))
}
export const ranList = (night, at) => list(night.label, night.tasks.map((t, i) => line(`side-ran-${i + 1}`, nightAt(night, i + 1), i === at,
  el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, t.name), el('span', {className: 'mini one', title: t.status}, segment(t), el('span', {className: 'sr'}, t.status)))))

const mark = (kind, t) => kind !== 'running' && starting.has(t.id) ? ['Starting', 'soft'] : ({needs: [t.kind, TONE[t.kind]], running: ['Running', 'green'],
  paused: ['Paused', 'soft'], next: [queue.tonight.indexOf(t) + 1, 'soft'], waiting: ['Waiting', 'soft']})[kind]
export function taskLines() {
  const groups = rows(queue)
  return KINDS.slice(0, 5).flatMap(kind => groups[kind].map(t => ({kind, t})))
}
export function tasksList(id) {
  const all = taskLines(), at = all.findIndex(l => l.t.id === id), [from, to] = around(all, at, 12)
  return !all.length ? null : list('The queue', all.slice(from, to).map(({kind, t}) => {
    const [word, tone] = mark(kind, t)
    return line(`side-${t.id}`, taskAt(t.id), t.id === id, el('span', {className: `kind ${tone}`}, word), el('span', {className: 'grow'}, t.name), typeMark(t.type))
  }), all.length > 12 ? el('li', {}, link('side-queue', '#queue', {className: 'line small soft'}, `All ${all.length} in the queue`, icon('go'))) : null)
}

// What is next, with the task being written in its place.
export function nextList(editing) {
  if (!queue) return null
  const all = queue.tonight, at = all.findIndex(t => t.id === editing), {name, after, type} = editing ? {} : fields()
  const [from, to] = around(all, editing ? at : all.length, 7)
  return list('Next', all.slice(from, to).map((t, i) => line(`side-${t.id}`, taskAt(t.id), t.id === editing, el('span', {className: 'n'}, from + i + 1), el('span', {className: 'grow'}, t.name), typeMark(t.type))),
    editing ? null : el('li', {}, el('span', {className: 'line amber', 'aria-current': 'true'}, el('span', {className: 'n amber'}, after ? '\u2013' : all.length + 1),
      el('span', {className: 'grow'}, name || 'The new task'), el('span', {className: 'small'}, after ? 'waits' : 'new'), typeMark(type))),
    all.length > 7 ? el('li', {}, link('side-queue', '#queue', {className: 'line small soft', 'data-aim': 'next'}, `All ${all.length} that are next`, icon('go'))) : null)
}
