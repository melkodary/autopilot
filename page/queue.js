// The whole queue, in groups.
import {checking, countdown, nights, program, queue, running, trouble, upNext} from './data.js'
import {taskAt} from './address.js'
import {draw} from './deck.js'
import {$, HOW_TO_ADD, ago, chip, clock, count, date, el, icon, label, link, panel, put, reading, several, since, title, upper, wrong} from './dom.js'
import {drag, moveByKey} from './move.js'
import {under, word} from './onward.js'
import {quickPanel, rows} from './side.js'
import {roomPanel} from './room.js'
import {pauseButton, refusal, starting} from './task.js'
import {tag} from './types.js'

let repo = ''  // what the list is filtered by, with what is in the search field
export const LIMIT = {next: 10, waiting: 6, ready: 6}, all = {}
const words = el('input', {type: 'search', id: 'words', placeholder: 'Find a task', ariaLabel: 'Find a task', autocomplete: 'off', oninput: () => draw()})
const repos = el('div', {className: 'row', role: 'group', ariaLabel: 'Show one repo'}), top = el('div', {className: 'row find'}, title('Queue', 'grow'), words)
const filtered = () => !!(repo || words.value)
const match = t => (!repo || t.repo === repo) && t.name.toLowerCase().includes(words.value.trim().toLowerCase())
const inLine = groups => [...groups.running, ...groups.paused, ...groups.next, ...groups.waiting]
const cut = (kind, list) => LIMIT[kind] && !all[kind] && list.length > LIMIT[kind] + 2  // never hides just one or two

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
function known(t) {
  const run = (nights || []).flatMap(n => n.tasks).find(r => r.task === t.id && r.status === 'Running')
  return el('div', {className: 'facts'}, fact('Repo', t.repo), fact('Started', `${clock(t.from)} \u00b7 ${since(t.from)}`), fact('Led by', t.led),
    fact('Subagents', run?.agents?.length ? `${run.agents.length} started` : ''), fact('Cost so far', run?.cost))
}
// A running task with its own Pause. On the overview it also has what is known of the run.
// One that runs alone is the largest thing there, with its text.
const runs = (t, full, alone) => [el('div', {className: 'row'}, chip(t.pausing ? 'Pausing' : 'Running', 'green live'),
    full && alone ? el('span', {className: 'named'}, el('h2', {className: 'big'}, t.name), tag(t.type)) : el('span', {className: 'named'}, link(`row-${t.id}`, taskAt(t.id), {className: 'mid'}, t.name), tag(t.type)),
    full ? null : el('span', {className: 'mono soft'}, `${t.repo} \u00b7 for ${since(t.from)}`),
    pauseButton(t), full && alone ? link(`row-${t.id}`, taskAt(t.id), {className: 'key'}, 'Open', icon('go')) : null, refusal(t.id)),
  full && alone && t.task ? el('p', {className: 'soft text clamp', dir: 'auto'}, t.task) : null, full ? known(t) : null]
export function runningPanel(list, full = false) {
  if (!list.length) return null
  if (running().length === 1) return panel('running', runs(list[0], full, true))
  return panel('', el('div', {className: 'head'}, el('h2', {id: 'group-running', tabIndex: -1}, 'Running'), count(list.length),
      program?.auto ? el('span', {className: 'soft push'}, 'Nothing else starts by itself while any of them runs') : null),
    el('ul', {className: 'lines'}, list.map(t => el('li', {className: 'running'}, runs(t, full)))))
}

// When a task that is next gets its turn: after the one before it, after all that run, or the countdown for the first one.
// Nothing while nothing starts by itself.
export function turn(t, short) {
  if (starting.has(t.id)) return 'starting'
  if (!program?.auto) return ''
  const line = [...queue.paused.filter(p => !p.by_owner && !p.waits), ...queue.tonight], before = line[line.findIndex(x => x.id === t.id) - 1], now = running()
  const place = before && queue.tonight.indexOf(before) + 1
  if (before) return short && !place ? 'up next' : `after ${short ? place : before.name}`
  if (now.length) return short ? 'up next' : `after ${now.length > 1 ? 'the running tasks' : now[0].name}`
  return countdown() ? `${short ? '' : 'starts '}${countdown()}` : ''
}
// Beside a name: the repo, and how long ago it asked, how long it runs, or when it starts.
export const meta = (t, last) => el('span', {className: 'meta'}, el('span', {className: 'mono repo'}, t.repo || 'Unknown repo'), el('span', {className: 'mono last'}, last || ''))

const SHORT = {'To read': 'Its answer', Question: 'Needs your answer', 'Partly done': 'Some is left', Failed: 'No attempts left', 'Too fast': 'Used too much'}
const review = n => n.conflicts?.some(c => c.yours) ? 'A conflict to decide' : n.left.length ? 'Left for you' : n.sent?.failed ? n.sent.conflict ? 'Conflicts not resolved' : 'Changes not made' : n.came ? n.came.conflict ? n.conflicts.length ? 'Conflicts resolved' : 'No conflict found' : 'Changes made' : n.decisions.length ? 'Decisions to check' : 'Ready to review'
const CELLS = {  // what stands before a task's name, under it and after it
  needs: n => [label(n.kind), n.ask || SHORT[n.kind] || review(n), n.at ? ago(n.at) : ''],
  next: t => [el('span', {className: 'n'}, queue.tonight.indexOf(t) + 1), t.note || t.group?.map(m => m.name).join(' \u00b7 '), turn(t)], paused: t => [null, countdown() && upNext()?.id === t.id ? `${t.note}. Goes on ${countdown()}` : t.note], waiting: t => [null, t.note],
  ready: t => [el('span', {className: 'kind soft'}, word(t)), under(t), `merged, ${date(t.at)}`],
  done: t => [null, '', `${upper(t.how)}, ${date(t.at)}`]}

function grip(t) {
  const label = `Move ${t.name}: drag it, or use the up and down arrow keys`
  return el('button', {className: 'icon grip', id: `move-${t.id}`, title: label, ariaLabel: label, onpointerdown: e => drag(t.id, e), onkeydown: e => moveByKey(t.id, e)}, icon('move'))
}

function group(kind, name, list) {
  if (!list.length) return null
  const some = cut(kind, list) ? list.slice(0, LIMIT[kind]) : list, movable = kind === 'next' && queue.tonight.filter(t => !t.changes).length > 1
  return panel(`group ${kind === 'needs' ? 'alert' : ''}`, el('div', {className: 'head'}, el('h2', {id: `group-${kind}`, tabIndex: -1}, name), count(list.length),
      movable ? el('span', {className: 'soft push'}, filtered() ? 'Clear the filter to change the order' : 'Drag to change the order') : null),
    el(kind === 'next' ? 'ol' : 'ul', {className: 'lines', id: kind === 'next' ? 'tonight' : null}, some.map(t => {
      const [first, under, last] = CELLS[kind](t), handle = movable && !filtered() && t.ready && !t.changes
      return el('li', {className: handle ? 'movable' : ''}, handle ? grip(t) : null, link(`row-${t.id}`, taskAt(t.id), {className: 'line', draggable: false},
        first, el('span', {className: 'grow'}, el('span', {className: 'name'}, el('b', {}, t.name), tag(t.type)), under ? el('span', {className: 'under small soft'}, under) : null),
        meta(t, last), icon('go')))
    })),
    some.length < list.length ? el('p', {className: 'head'}, el('button', {className: 'link', id: `all-${kind}`, onclick: () => {
      all[kind] = true
      draw()
      $(`group-${kind}`).closest('section').querySelectorAll('.lines .line')[LIMIT[kind]]?.focus()
    }}, `Show ${list.length - some.length} more`)) : null)
}

export function queueScreen() {
  const screen = main => ({trail: [['Queue', '#queue']], main, side: [quickPanel(), roomPanel()]})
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
    group('next', 'Next', found.next) || (filtered() ? null : panel('', el('div', {className: 'head'}, el('h2', {id: 'group-next', tabIndex: -1}, 'Next')), el('p', {className: 'body'}, 'Nothing is ready to run.'))),
    group('paused', 'Paused', found.paused), group('waiting', 'Waiting', found.waiting), group('ready', 'Ready to spec or build', found.ready), group('done', 'Recently done', found.done),
    none ? panel('body stack', el('p', {}, 'No task matches.'), el('div', {}, el('button', {className: 'key', id: 'clear', onclick: () => { repo = words.value = ''; draw(); words.focus() }}, 'Clear the filter'))) : null])
}
