// The whole queue, in groups.
import {checking, countdown, program, queue, running, trouble, upNext} from './data.js'
import {taskAt} from './address.js'
import {draw} from './deck.js'
import {$, HOW_TO_ADD, chip, date, el, icon, label, link, panel, put, reading, since, title, upper, wrong} from './dom.js'
import {drag, moveByKey} from './move.js'
import {nightsList, rows, tiles} from './side.js'
import {pauseButton, refusal} from './task.js'
import {tag} from './types.js'

let repo = ''  // what the list is filtered by, with what is in the search field
export const LIMIT = {next: 10, waiting: 6}, all = {}
const words = el('input', {type: 'search', id: 'words', placeholder: 'Find a task', ariaLabel: 'Find a task', autocomplete: 'off', oninput: () => draw()})
const repos = el('div', {className: 'row', role: 'group', ariaLabel: 'Show one repo'}), search = el('div', {className: 'wide row find'}, words, repos)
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

export const blank = () => panel('wide', el('p', {className: 'soft body'}, 'Reading the queue\u2026'),
  el('ul', {className: 'lines blank', ariaHidden: 'true'}, [55, 40, 65, 48].map(wide => el('li', {className: 'line'}, el('i', {style: 'width:64px'}), el('i', {style: `width:${wide}%`})))))

const runs = t => [chip(t.pausing ? 'Pausing' : 'Running', 'green'), el('span', {className: 'named'}, link(`row-${t.id}`, taskAt(t.id), {className: 'big'}, t.name), tag(t.type)),
  el('span', {className: 'mono small soft'}, `${since(t.from)} \u00b7 ${t.repo}`), pauseButton(t), refusal(t.id)]
export function runningPanel(list = running()) {
  if (!list.length) return null
  if (running().length === 1) return panel('wide row running', runs(list[0]))
  return panel('wide', el('div', {className: 'head'}, el('h2', {id: 'group-running', tabIndex: -1}, 'Running'), el('span', {className: 'count green'}, list.length)),
    el('ul', {className: 'lines'}, list.map(t => el('li', {className: 'row running'}, runs(t)))),
    program?.auto ? el('p', {className: 'more after'}, 'Nothing else starts by itself while any of them runs.') : null)
}

const SHORT = {'To read': 'Its answer', Question: 'Needs your answer', 'Partly done': 'Some is left', Failed: 'No attempts left', 'Too fast': 'Used too much'}
const review = n => n.left.length ? 'Left for you' : n.sent?.failed ? 'Changes not made' : n.came ? 'Changes made' : n.decisions.length ? 'Decisions to check' : 'Ready to review'
const CELLS = {  // what stands before a task's name, under it and after it
  needs: n => [label(n.kind), n.ask, SHORT[n.kind] || review(n)],
  next: t => [el('span', {className: 'n'}, queue.tonight.indexOf(t) + 1), t.note || t.group?.map(m => m.name).join(' \u00b7 '), t.led], paused: t => [null, countdown() && upNext()?.id === t.id ? `${t.note}. Goes on ${countdown()}` : t.note], waiting: t => [null, t.note],
  done: t => [null, '', `${upper(t.how)}, ${date(t.at)}`]}

function grip(t) {
  const label = `Move ${t.name}: drag it, or use the up and down arrow keys`
  return el('button', {className: 'icon grip', id: `move-${t.id}`, title: label, ariaLabel: label, onpointerdown: e => drag(t.id, e), onkeydown: e => moveByKey(t.id, e)}, icon('move'))
}

function group(kind, name, list, className = 'wide') {
  if (!list.length) return null
  const some = cut(kind, list) ? list.slice(0, LIMIT[kind]) : list, movable = kind === 'next' && queue.tonight.filter(t => !t.changes).length > 1
  return panel(`group ${className}`, el('div', {className: 'head'}, el('h2', {id: `group-${kind}`, tabIndex: -1}, name),
      movable ? el('span', {className: 'small soft'}, filtered() ? 'clear the filter to reorder' : 'drag to reorder') : null, el('span', {className: `count ${kind === 'needs' ? 'amber' : ''}`}, list.length)),
    el(kind === 'next' ? 'ol' : 'ul', {className: 'lines', id: kind === 'next' ? 'tonight' : null}, some.map(t => {
      const [first, under, last] = CELLS[kind](t), handle = movable && !filtered() && t.ready && !t.changes
      return el('li', {className: handle ? 'movable' : ''}, handle ? grip(t) : null, link(`row-${t.id}`, taskAt(t.id), {className: 'line', draggable: false},
        first, el('span', {className: 'grow'}, el('span', {className: 'name'}, el('b', {}, t.name), tag(t.type, 'after')), under ? el('span', {className: 'under small soft'}, under) : null),
        // The column, and the last cell, stay when empty: so the tags stand in one line.
        el('span', {className: 'column'}, tag(t.type)), el('span', {className: 'small soft repo'}, t.repo || 'Unknown repo'), el('span', {className: 'small soft last'}, last || ''), icon('go')))
    })),
    some.length < list.length ? el('p', {className: 'more'}, el('button', {className: 'link', id: `all-${kind}`, onclick: () => {
      all[kind] = true
      draw()
      $(`group-${kind}`).closest('section').querySelectorAll('.lines .line')[LIMIT[kind]]?.focus()
    }}, `Show ${list.length - some.length} more`)) : null)
}

export function queueScreen() {
  const screen = main => ({trail: [['Queue', '#queue']], main, side: [tiles('running', 'needs', 'next', 'night'), nightsList()]})
  if (!queue) return screen(checking() ? [title('The queue'), blank()] : wrong(trouble ? 'The queue can\u2019t be read now.' : 'There is no queue.'))
  const groups = rows(queue), size = inLine(groups).length, everything = Object.values(groups).flat()
  if (!everything.length) return screen(reading('The queue is empty', HOW_TO_ADD))
  search.hidden = size < 10 && !filtered()
  put(repos, ['', ...queue.form.repos.filter(r => r === repo || everything.some(t => t.repo === r))].map(r => el('button', {className: 'key', id: `repo-${r}`, ariaPressed: String(r === repo), onclick: () => { repo = r; draw() }},
    r ? `${r} ${inLine(groups).filter(t => t.repo === r).length}` : 'All repos')))
  const found = Object.fromEntries(Object.entries(groups).map(([kind, list]) => [kind, list.filter(match)])), half = found.paused.length && found.waiting.length ? '' : 'wide'
  const none = !Object.values(found).flat().length
  return screen([title(size ? `${size} ${size === 1 ? 'task' : 'tasks'} in the queue` : 'No task is in line', 'wide'), search,
    runningPanel(found.running),
    group('needs', 'Needs you', found.needs, 'alert wide'),
    group('next', 'Next', found.next) || (filtered() ? null : panel('wide', el('div', {className: 'head'}, el('h2', {id: 'group-next', tabIndex: -1}, 'Next')), el('p', {className: 'body'}, 'Nothing is ready to run.'))),
    group('paused', 'Paused', found.paused, half), group('waiting', 'Waiting', found.waiting, half), group('done', 'Recently done', found.done),
    none ? panel('wide body stack', el('p', {}, 'No task matches.'), el('div', {}, el('button', {className: 'key', id: 'clear', onclick: () => { repo = words.value = ''; draw(); words.focus() }}, 'Clear the filter'))) : null])
}
