// Groups on the page: ticking the tasks of a new one, and the parts of a group's own screen.
import {go, here, taskAt} from './address.js'
import {changed, queue} from './data.js'
import {draw} from './deck.js'
import {$, clock, count, date, el, head, icon, link, panel, post, say, several} from './dom.js'
import {gripIn} from './move.js'
import {unfilter} from './queue.js'
import {facts} from './report.js'
import {find} from './side.js'
import {act, button, refusal} from './task.js'
import {tag} from './types.js'
import {face} from './unfold.js'
/** @import {Member, Task, WouldBe} from './server.js' */

const AGAIN = 50000  // what a group would be is asked anew when the page draws itself a minute later
let ticking = false, ticked = [], making = false, refused = ''
/** @type {{key?: string, at?: number, said?: WouldBe}} */
let seen = {}  // what the server last said of a group of these
let asking = ''  // the ones it is asked about

export const choosing = () => ticking
const offered = () => [...queue.tonight, ...queue.waiting]
const chosen = () => offered().filter(t => ticked.includes(t.id))

export function startTicking(ids = []) {
  [ticking, ticked, refused] = [true, ids, '']
  if (ids.length) unfilter()  // or what is ticked may be out of sight
  if (here !== '#queue') return go('#queue', `tick-${ids[0]}`)
  draw()
  /** @type {HTMLElement} */
  const box = document.querySelector('#main .box:enabled')
  box?.focus()
}
function stop() {
  [ticking, ticked, refused] = [false, [], '']
  draw()
  $('group-tasks')?.focus()
}
addEventListener('keydown', e => {  // before the page goes a level up
  if (e.key !== 'Escape' || !ticking || making || here !== '#queue' || /** @type {Element} */ (e.target).closest?.('input[type=search], select')) return
  e.preventDefault()
  stop()
}, true)

const cancel = id => el('button', {className: 'key', id, onclick: stop}, 'Cancel')
// In the head of Next: the way to ticking, and while that goes on, the way out.
export const groupButton = () => ticking ? cancel('stop-ticking') : offered().filter(t => !t.unfit).length < 2 ? null
  : el('button', {className: 'key', id: 'group-tasks', onclick: () => startTicking()}, icon('group'), 'Group tasks')

// Why this one can't be ticked, or nothing.
/** @param {Task} t */
function bar(t) {
  const repo = chosen()[0]?.repo
  return t.unfit ? `It ${t.unfit}.` : repo && t.repo !== repo ? `One group works in one repo, and this is in ${t.repo}` : ''
}
// A row while tasks are ticked: all of it is the label of its box.
/** @param {Task} t */
export function tickRow(t, {first, under, last}) {
  const why = bar(t), on = !why && ticked.includes(t.id)
  // What it is at is in its attributes, so that one that was put back is drawn again.
  return el('li', {className: on ? 'ticked' : why ? 'barred' : '', 'data-to': taskAt(t.id)}, el('label', {className: 'line'},
    el('input', {type: 'checkbox', className: 'box', id: `tick-${t.id}`, defaultChecked: on, disabled: !!why || making, onchange: () => {
      ticked = ticked.includes(t.id) ? ticked.filter(id => id !== t.id) : [...ticked, t.id]
      refused = ''
      draw()
    }}), face(t, {first, under: why || under, last})))
}

// What a group of these would be: who leads it and what to know first, or why it can't be one.
async function ask(ids, key) {
  if (asking === key) return
  asking = key
  /** @type {WouldBe} */
  let said = {}
  try {
    const r = await fetch(`/would-be?${ids.map(id => `task=${encodeURIComponent(id)}`).join('&')}`)
    if (r.ok) said = await r.json()
  } catch {}  // pressing "Group" says what is wrong
  if (asking !== key) return  // others are ticked by now
  asking = ''
  seen = {key, at: Date.now(), said}
  if (ticking) draw()
}

async function make(ids, n) {
  if (making) return
  making = true
  refused = ''
  draw()
  let name = ''
  const problem = await post('/group', {tasks: ids}, said => { name = said })
  making = false
  if (problem) {
    refused = problem
    if (here !== '#queue') say(`Not grouped. ${problem}`)
    return changed()
  }
  [ticking, ticked] = [false, []]
  changed()
  say(`${n} tasks are one group now.`)
  if (here === '#queue') go(taskAt(name))
  else draw()
}

export const mind = text => el('p', {className: 'mind small'}, el('span', {className: 'tag'}, 'Mind'), el('span', {}, text))

// The bar at the bottom while tasks are ticked.
export function groupBar() {
  if (!ticking) return null
  const gone = ticked.filter(id => !offered().some(t => t.id === id && !t.unfit))
  if (gone.length) {  // one started or was changed meanwhile
    ticked = ticked.filter(id => !gone.includes(id))
    refused = ''
    say(`${several(gone.length, 'ticked task')} can\u2019t be in a group any more.`)
  }
  // A group that others join stays as it is, and they come after its tasks.
  const list = chosen(), groups = list.filter(t => t.group), ids = [...groups, ...list.filter(t => !t.group)].map(t => t.id), key = ids.join('\n')
  const n = list.reduce((sum, t) => sum + (t.group?.length || 1), 0), enough = list.length > 1
  if (enough && (seen.key !== key || Date.now() - seen.at > AGAIN)) ask(ids, key)
  const said = /** @type {WouldBe} */ (enough && seen.key === key ? seen.said : {}), why = refused || said.refused, off = !enough || making || !!said.refused
  const place = !list[0]?.group && list.every(t => queue.tonight.includes(t)) ? `, in the place of ${list[0]?.name}` : ''
  return el('section', {id: 'grouping', className: 'foot grouping', role: 'group', ariaLabel: 'The group you are making'},
    el('p', {className: 'grow', role: 'status'}, !list.length ? 'Tick the tasks that go together' : !enough ? 'Tick at least one more' : `${n} tasks in ${list[0].repo}`,
      el('span', {className: 'under small soft'}, !enough ? 'One worker does them, in one PR.' : [`One worker, one PR${place}.`, said.led ? [' Led by ', el('span', {className: 'mono'}, said.led), said.own_lead ? ', as you set for the group.' : ', the strongest of them.'] : null])),
    el('div', {className: 'row'}, cancel('stop-grouping'), el('button', {className: 'act', id: 'make-group', ariaDisabled: off ? 'true' : null, onclick: () => off ? null : make(ids, n)},
      icon(making ? 'spin' : 'group', making ? 'spin' : ''), making ? 'Grouping\u2026' : groups.length > 1 ? 'Make them one group' : groups.length ? 'Add to the group' : enough ? `Group ${n} tasks` : 'Group')),
    why ? el('p', {className: 'small red refusal', role: 'alert'}, why) : null, (said.warnings || []).map(mind))
}
export const aboutGroups = () => [panel('body stack', el('h2', {className: 'row'}, icon('group'), 'A group'),
  el('p', {className: 'small soft'}, 'Several tasks of one repo, done by one worker, in one PR. It has one place in line, where its first task was.'),
  el('p', {className: 'small soft'}, 'You choose what goes together. Autopilot never suggests a group.')),
panel('', head('It warns, and still lets you'), el('p', {className: 'body small soft'}, 'When a task waits for something, when a spec or research is with a build, when there are more than four tasks, or when only some are led by Fable.'))]

// Takes a task out. With one left there is no group any more.
/** @param {Member} m @param {Task} group */
export async function takeOut(m, group) {
  if (!await act('/ungroup', m.id, undefined, `${m.name} is out of the group.`) || find(group.id)) return
  say(`${m.name} is out. One task is left, so the group is gone.`)
  if (here === taskAt(group.id)) go('#queue')
}

// A group's tasks in order, and what can be done with them. `fixed` is while it runs or is paused, `joins` whether
// others can join it, and `stuck` whether it waits for the owner.
/** @param {Task} t @param {boolean} [fixed] @param {boolean} [joins] @param {boolean} [stuck] */
export const itsTasks = (t, fixed, joins, stuck) => panel('', head('Its tasks', count(t.group.length), el('span', {className: 'soft push'}, `Done in this order${fixed ? '' : ' \u00b7 drag to change it'}`)),
  el('ol', {className: 'lines', id: 'members'}, t.group.map((m, i) => el('li', {className: fixed ? '' : 'movable'}, el('div', {className: 'held'}, fixed ? null : gripIn(t.id, m),
    link(`member-${m.id}`, taskAt(m.id), {className: 'line grow'}, el('span', {className: 'n'}, i + 1), el('span', {className: 'grow'}, el('b', {}, m.name), el('span', {className: 'one-line small soft', dir: 'auto'}, m.task)),
      m.led && m.led !== t.led ? el('span', {className: 'mono soft'}, m.led) : null, tag(m.type)),
    fixed ? null : button('out', m, 'Take out', () => takeOut(m, t), 'key', `Take ${m.name} out`)), refusal(m.id)))),
  fixed ? null : el('div', {className: 'row ends-list'}, joins ? el('button', {className: 'key', id: 'join', onclick: () => startTicking([t.id])}, icon('add'), 'Add another task') : null,
    el('span', {className: 'small soft grow'}, `A task that is taken out goes back in line, right after the group.${stuck ? ' Any change here gives the group a fresh start, so it can run again.' : ''}`)))

/** @param {Task} t */
const all = t => t.group.length === 2 ? 'both' : `all ${t.group.length}`
/** @param {Task} t */
export const comesBack = t => panel('', head('What comes back'), el('ul', {className: 'lines'},
  [['Review', 'blue', `One PR for ${all(t)}, with a part for each task and its commits`], ['Question', 'amber', 'A task that stops with a question also gets a row of its own in Needs you']].map(([word, tone, text]) =>
    el('li', {className: 'line'}, el('span', {className: `kind ${tone}`}, word), el('span', {className: 'grow'}, text)))))

// The side of a group's screen.
/** @param {Task} t @param {boolean} [fixed] */
export function thisGroup(t, fixed) {
  const at = new Date(t.queued || NaN)
  return panel('', head('This group'), el('div', {className: 'body stack'}, facts([
    ['Led by', t.led && [el('span', {className: 'mono'}, t.led), el('small', {}, fixed ? '' : t.own_lead ? 'As you set it. \u201cEdit\u201d changes it.' : 'The strongest of its tasks. \u201cEdit\u201d sets its own.')]],
    ['Worker', `One, for ${all(t)}`], ['Result', 'One PR'], ['Queued', isNaN(+at) ? '' : el('span', {className: 'mono'}, `${date(at)}, ${clock(at)}`)]]), fixed ? null : (t.warnings || []).map(mind)))
}

// The same in short, in an unfolded row.
/** @param {Task} t */
export const inShort = t => [el('ol', {className: 'lines boxed'}, el('li', {className: 'line small soft'}, 'One worker does them in this order, and opens one PR'),
  t.group.map((m, i) => el('li', {className: 'line'}, el('span', {className: 'n'}, i + 1), el('span', {className: 'grow one-line'}, m.name, m.task ? el('span', {className: 'soft'}, ` \u00b7 ${m.task}`) : null), tag(m.type)))),
t.led ? el('p', {className: 'mono soft'}, `Led by ${t.led}${t.own_lead ? '' : ', the strongest of its tasks'}`) : null]
