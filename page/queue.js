// The whole queue, in groups.
import {brakePanel} from './brake.js'
import {checking, countdown, nights, program, queue, running, trouble, upNext} from './data.js'
import {taskAt} from './address.js'
import {draw} from './deck.js'
import {$, HOW_TO_ADD, ago, chip, clock, count, date, el, icon, label, link, panel, put, reading, several, since, title, upper, wrong} from './dom.js'
import {aboutGroups, choosing, groupBar, groupButton, tickRow} from './group.js'
import {became} from './merge.js'
import {grip} from './move.js'
import {under, word} from './onward.js'
import {quickPanel} from './quick.js'
import {rows} from './side.js'
import {roomPanel} from './room.js'
import {pauseButton, refusal, starting} from './task.js'
import {needRows} from './stack.js'
import {kindTag} from './types.js'
import {row} from './unfold.js'
/** @import {Item, Task} from './server.js' */

let repo = ''  // what the list is filtered by, with what is in the search field
export const LIMIT = {next: 10, waiting: 6, ready: 6}, all = {}
const words = el('input', {type: 'search', id: 'words', placeholder: 'Find a task', ariaLabel: 'Find a task', autocomplete: 'off', oninput: () => draw()})
const repos = el('div', {className: 'row', role: 'group', ariaLabel: 'Show one repo'}), top = el('div', {className: 'row find'}, title('Queue', 'grow'), words)
const filtered = () => !!(repo || words.value)
/** @param {Task} t */
const match = t => (!repo || t.repo === repo) && t.name.toLowerCase().includes(words.value.trim().toLowerCase())
const inLine = groups => [...groups.running, ...groups.paused, ...groups.next, ...groups.waiting]
const cut = (kind, list) => (!choosing() || kind === 'ready') && LIMIT[kind] && !all[kind] && list.length > LIMIT[kind] + 2  // never hides just one or two

export const unfilter = () => { repo = words.value = '' }

// Makes sure that a group, or the task at this address, isn't hidden.
export function reveal(kind, address) {
  if (!queue) return
  const groups = rows(queue)
  if (kind && !groups[kind].some(match)) repo = words.value = ''
  for (const [k, list] of Object.entries(groups)) if (list.filter(match).findIndex(t => taskAt(t.id) === address) >= LIMIT[k]) all[k] = true
}

export const blank = () => panel('', el('p', {className: 'soft body'}, 'Reading the queue\u2026'),
  el('ul', {className: 'lines blank', ariaHidden: 'true'}, [55, 40, 65, 48].map(width => el('li', {className: 'line'}, el('i', {style: 'width:64px'}), el('i', {style: `width:${width}%`})))))

// A fact with its name above it.
const fact = (name, value) => value ? el('div', {}, el('span', {className: 'small soft'}, name), el('span', {className: 'mono'}, value)) : null
// What the page knows of this run. Only the nights have its subagents and its cost.
/** @param {Task} t */
function known(t) {
  const run = (nights || []).flatMap(n => n.tasks).find(r => r.task === t.id && r.status === 'Running')
  return el('div', {className: 'facts'}, fact('Repo', t.repo), fact('Started', `${clock(t.from)} \u00b7 ${since(t.from)}`), fact('Led by', t.led),
    fact('Subagents', run?.agents?.length ? `${run.agents.length} started` : ''), fact('Cost so far', run?.cost))
}
// The one that runs alone is the largest thing on the overview, with its text and what is known of the run.
/** @param {Task} t */
const largest = t => panel('running', el('div', {className: 'row'}, chip(t.pausing ? 'Pausing' : 'Running', 'green live'), el('span', {className: 'named'}, el('h2', {className: 'big'}, t.name), kindTag(t)),
  pauseButton(t), link(`row-${t.id}`, taskAt(t.id), {className: 'key'}, 'Open', icon('go')), refusal(t.id)),
t.task ? el('p', {className: 'soft text clamp', dir: 'auto'}, t.task) : null, known(t))
// A running task's row has its own Pause, and on the overview what is known of the run.
/** @param {Task} t */
const runs = (t, full) => row('running', t, {className: 'running', first: chip(t.pausing ? 'Pausing' : 'Running', 'green live'), last: `for ${since(t.from)}`, after: pauseButton(t), more: [refusal(t.id), full ? known(t) : null]})
export function runningPanel(list, full = false) {
  if (!list.length) return null
  if (full && running().length === 1) return largest(list[0])
  return panel('', el('div', {className: 'head'}, el('h2', {id: 'group-running', tabIndex: -1}, 'Running'), count(list.length),
      program?.auto ? el('span', {className: 'soft push'}, 'Nothing else starts by itself while any of them runs') : null),
    el('ul', {className: 'lines'}, list.map(t => runs(t, full))))
}

// When a task that is next gets its turn: after the one before it, after all that run, or the countdown for the first one.
// Nothing while nothing starts by itself.
/** @param {Task} t @param {boolean} [short] */
export function turn(t, short) {
  if (starting.has(t.id)) return 'starting'
  if (!program?.auto) return ''
  const line = [...queue.paused.filter(p => !p.by_owner && !p.waits), ...queue.tonight], before = line[line.findIndex(x => x.id === t.id) - 1], now = running()
  const place = before && queue.tonight.indexOf(before) + 1
  if (before) return short && !place ? 'up next' : `after ${short ? place : before.name}`
  if (now.length) return short ? 'up next' : `after ${now.length > 1 ? 'the running tasks' : now[0].name}`
  return countdown() ? `${short ? '' : 'starts '}${countdown()}` : ''
}

const SHORT = {'To read': 'Its answer', Question: 'Needs your answer', 'Partly done': 'Some is left', Failed: 'No attempts left', 'Too fast': 'Used too much'}
/** @param {Task} n */
const review = n => n.conflicts?.some(c => c.yours) ? 'A conflict to decide' : n.left.length ? 'Left for you' : n.sent?.failed ? n.sent.conflict ? 'Conflicts not resolved' : 'Changes not made' : n.came ? n.came.conflict ? n.conflicts.length ? 'Conflicts resolved' : 'No conflict found' : 'Changes made' : n.decisions.length ? 'Decisions to check' : 'Ready to review'
// What a row says under the name. What is already said there comes before what its PR is built on.
/** @param {Task} n */
export function underNeed(n) {
  const text = n.ask || SHORT[n.kind] || review(n)
  return !n.on ? text : text === 'Ready to review' ? `Built on ${n.on}` : `${text} \u00b7 Built on ${n.on}`
}
/** @type {{[kind: string]: (t: Task) => any[]}} */
const CELLS = {  // what stands before a task's name, under it and after it
  needs: n => [label(n.kind), underNeed(n), n.at ? ago(n.at) : ''],
  next: t => [el('span', {className: 'n'}, queue.tonight.indexOf(/** @type {Item} */ (t)) + 1), t.note || t.group?.map(m => m.name).join(' \u00b7 '), turn(t)], paused: t => [null, countdown() && upNext()?.id === t.id ? `${t.note}. Goes on ${countdown()}` : t.note], waiting: t => [null, t.note],
  ready: t => [el('span', {className: 'kind soft'}, word(t)), under(t), `merged, ${date(t.at)}`],
  done: t => [null, '', `${became(t)}, ${date(t.at)}`]}

function group(kind, name, list) {
  if (!list.length) return null
  const some = cut(kind, list) ? list.slice(0, LIMIT[kind]) : list, movable = kind === 'next' && queue.tonight.filter(t => !t.changes).length > 1, ticks = choosing() && ['next', 'paused', 'waiting'].includes(kind)
  const draw = t => {
    const [first, under, last] = CELLS[kind](t)
    return ticks ? tickRow(t, {first, under, last}) : row(kind, t, {first, under, last, grip: movable && !filtered() ? grip(t) : null})
  }
  return panel(`group ${kind === 'needs' ? 'alert' : ''}`, el('div', {className: 'head'}, el('h2', {id: `group-${kind}`, tabIndex: -1}, name), count(list.length),
      kind === 'next' ? el('span', {className: 'push'}, el('span', {className: 'soft'}, ticks ? 'Tick the tasks that go together' : !movable ? '' : filtered() ? 'Clear the filter to change the order' : 'Drag to change the order'), groupButton()) : null),
    el(kind === 'next' ? 'ol' : 'ul', {className: 'lines', id: kind === 'next' ? 'tonight' : null}, kind === 'needs' ? needRows(some, draw, {merges: true}) : some.map(draw)),
    some.length < list.length ? el('p', {className: 'head'}, el('button', {className: 'link', id: `all-${kind}`, onclick: () => {
      all[kind] = true
      draw()
      /** @type {NodeListOf<HTMLElement>} */
      const lines = $(`group-${kind}`).closest('section').querySelectorAll('.lines .line')
      lines[LIMIT[kind]]?.focus()
    }}, `Show ${list.length - some.length} more`)) : null)
}

export function queueScreen() {
  const screen = main => ({trail: [['Queue', '#queue']], main, side: [choosing() ? aboutGroups() : quickPanel(), roomPanel(), brakePanel()]})
  if (!queue) return screen(checking() ? [title('Queue'), blank()] : wrong(trouble ? 'The queue can\u2019t be read now.' : 'There is no queue.'))
  const groups = rows(queue), size = inLine(groups).length, everything = Object.values(groups).flat()
  if (!everything.length) return screen(reading('The queue is empty', HOW_TO_ADD))
  words.hidden = repos.hidden = size < 10 && !filtered()
  put(repos, ['', ...queue.form.repos.filter(r => r === repo || everything.some(t => t.repo === r))].map(r => el('button', {className: 'key pill', id: `repo-${r}`, ariaPressed: String(r === repo), onclick: () => { repo = r; draw() }},
    r ? [r, el('span', {className: 'mono'}, inLine(groups).filter(t => t.repo === r).length)] : 'All repos')))
  const found = Object.fromEntries(Object.entries(groups).map(([kind, list]) => [kind, list.filter(match)]))
  const none = !Object.values(found).flat().length
  return screen([top, repos, el('p', {className: 'soft'}, size ? `${several(size, 'task')} in line` : 'No task is in line', groups.needs.length ? `, and ${groups.needs.length} ${groups.needs.length === 1 ? 'needs' : 'need'} you.` : '.'),
    runningPanel(found.running),
    group('needs', 'Needs you', found.needs),
    group('next', 'Next', found.next) || (filtered() ? null : panel('', el('div', {className: 'head'}, el('h2', {id: 'group-next', tabIndex: -1}, 'Next'), el('span', {className: 'push'}, groupButton())), el('p', {className: 'body'}, 'Nothing is ready to run.'))),
    group('paused', 'Paused', found.paused), group('waiting', 'Waiting', found.waiting), group('ready', 'Ready to spec or build', found.ready), group('done', 'Recently done', found.done),
    none ? panel('body stack', el('p', {}, 'No task matches.'), el('div', {}, el('button', {className: 'key', id: 'clear', onclick: () => { repo = words.value = ''; draw(); words.focus() }}, 'Clear the filter'))) : null, groupBar()])
}
