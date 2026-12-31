// The chosen task, and what can be done with it.
import {load, program, queue} from './data.js'
import {$, COLOUR, clock, date, el, icon, length, narrow, post, say} from './dom.js'
import {addButton, openForm} from './form.js'
import {drawQueue} from './list.js'
import {dragging, move} from './move.js'
import {drawNights, nights} from './nights.js'
import {facts, point, reported} from './report.js'
import {view} from './view.js'

export let chosen = null  // the group and the id of the task in the panel

export const rows = q => ({needs: q.needs.map(n => ({...n, id: n.task, name: n.title})), running: q.running ? [q.running] : [], paused: q.paused, next: q.tonight, waiting: q.waiting, done: q.recent})

export function find() {  // the chosen task, also when it is in another group by now
  const groups = rows(queue)
  for (const kind of [chosen.kind, ...Object.keys(groups)]) {
    const t = groups[kind].find(t => t.id === chosen.id)
    if (t) return {kind, t}
  }
}

export function choose(kind, id, event) {
  const before = chosen
  chosen = kind && {kind, id}
  drawQueue()
  if (!chosen && before) $(`row-${before.kind}-${before.id}`)?.focus()
  // By mouse on a wide window the focus stays in the list. Otherwise the panel is where you go on.
  else if (chosen && (narrow.matches || !event?.detail)) $('chosen')?.focus()
}

export function cover() {  // on a narrow window the panel covers the page
  const covered = narrow.matches && !!chosen && view === 'queue'
  document.body.classList.toggle('covered', covered)
  for (const e of [document.querySelector('header'), $('list'), $('find')]) e.inert = covered
}
narrow.onchange = () => { cover(); if (nights) drawNights() }
$('shade').onclick = () => choose(null)
addEventListener('keydown', e => {
  if (e.key === 'Escape' && chosen && !dragging && !$('add').open && !document.querySelector(':popover-open') && e.target !== $('words')) choose(null)
})

const DONE = {'/remove': 'Removed from the queue.', '/retry': 'It runs again when it\u2019s next.', '/run': 'It is running now.',
  '/pause': on => on ? 'It pauses at its next step, and waits for you.' : 'You took the pause back.'}

export async function act(path, task, button, on) {
  const tools = button.parentElement
  tools.querySelector('[role=alert]')?.remove()
  button.disabled = true
  const problem = await post(path, {task, on})
  button.disabled = false
  if (problem) tools.append(el('span', {className: 'small', role: 'alert'}, problem))
  else if (path !== '/open') {
    say(path === '/pause' ? DONE[path](on) : DONE[path])
    if (path === '/remove') choose(null)
    addButton.focus()
    load()
  }
}

function runNow(t, button) {
  if (!confirm(`Run \u201c${t.name}\u201d now?\n\nIt starts a worker, which uses your Claude usage. You can pause it from this page.`)) return
  say('Starting it\u2026')
  act('/run', t.id, button)
}

export function button(what, t, label, onclick, className = 'act quiet') {
  const b = el('button', {className, id: `${what}-${t.id}`, onclick}, label)
  b.prepend(icon(what))
  return b
}

const prLink = t => t.pr ? el('a', {className: 'act', id: `pr-${t.id}`, href: t.pr, target: '_blank', rel: 'noreferrer'}, 'Open the PR') : null

const PANELS = {
  needs: n => [el('div', {className: 'row', style: 'align-items:center;gap:6px 12px'},
      el('span', {className: 'tag', style: `background:var(${COLOUR[n.kind]})`}, n.kind), el('span', {className: 'small soft'}, n.repo)),
    n.text ? el('p', {}, n.text) : null,
    n.recommend || n.hint ? el('ul', {className: 'report notes'}, n.recommend ? point('question', 'care', n.recommend, '', 'It recommends') : null, n.hint ? point(n.pr ? 'branch' : 'todo', 'dim', n.hint) : null) : null,
    el('div', {className: 'buttons row'}, prLink(n), n.stuck ? [
      queue.edit[n.id] ? button('edit', n, 'Edit the task', () => openForm(n.id), 'act') : null,
      el('button', {className: 'act quiet', id: `retry-${n.id}`, onclick: e => act('/retry', n.id, e.currentTarget)}, 'Try again'),
      el('button', {className: 'act quiet', id: `open-${n.id}`, onclick: e => act('/open', n.id, e.currentTarget)}, 'Open its files')] : null),
    el('div', {className: 'report'}, reported(n))],
  done: t => [t.built ? el('p', {}, t.built) : null, facts([['Repo', t.repo], ['Finished', `${date(t.at)}, ${t.how}`]]),
    t.pr ? el('div', {className: 'buttons row'}, prLink(t)) : null, el('div', {className: 'report'}, reported(t))],
  running: t => [...taskText(t, `Started at ${clock(t.from)}, ${length(Math.max(0, Date.now() - t.from))} ago`), el('p', {className: 'small soft'}, t.pausing ? `It pauses at its next step. Agents it started finish first. ${t.asked ? 'It then waits until you run it again.' : 'It goes on by itself later, unless you keep it paused.'}` : 'It can\u2019t be changed while it runs. Pausing keeps its work, and it stays paused until you run it again.'),
    t.asked ? el('div', {className: 'buttons row'}, button('run', t, 'Don\u2019t pause', e => act('/pause', t.id, e.currentTarget, false))) : el('div', {className: 'buttons row'}, button('pause', t, t.pausing ? 'Keep it paused' : 'Pause', e => act('/pause', t.id, e.currentTarget, true), 'act'))],
  paused: t => [...taskText(t, t.note, goesOn(t)), el('p', {className: 'small soft'}, 'It can\u2019t be changed while it is paused. Removing it gives up the session, and leaves its branch.'), tools(t)],
  next: t => [...taskText(t, `Number ${queue.tonight.indexOf(t) + 1} in line`), tools(t)],
  waiting: t => [...taskText(t, t.note), tools(t)]}

// When a paused task goes on: what the program waits for now.
const goesOn = t => t.by_owner ? 'When you press \u201cRun now\u201d' : program?.auto ? {running: 'After the task that runs now'}[program.kind] || upper(program.text.replace(AWAY, ''))
  : program?.on ? 'When you press \u201cRun now\u201d, or switch autopilot on' : 'When you press \u201cRun now\u201d'

export const AWAY = /^Waiting: you're working\. Starts /, upper = text => text && text[0].toUpperCase() + text.slice(1)

function taskText(t, state, next) {
  return [t.task ? el('p', {className: 'said', dir: 'auto'}, t.task) : null,
    facts([['State', state], ['Goes on', next], ['Repo', t.repo], ['Led by', t.led], ['Runs after', t.after?.length ? t.after.join(', ') + (t.stack ? ', without waiting for the merge' : '') : null],
      ['Sources', t.sources?.length ? t.sources.map(s => el('div', {}, /^https?:/.test(s) ? el('a', {href: s, target: '_blank', rel: 'noreferrer'}, s) : s)) : null]])]
}

const tools = t => el('div', {className: 'buttons row'},
  t.able ? button('run', t, 'Run now', e => runNow(t, e.currentTarget), 'act') : null,
  queue.edit[t.id] ? button('edit', t, 'Edit', () => openForm(t.id)) : null,
  t.ready && queue.tonight.indexOf(t) !== 0 ? button('top', t, 'Move to the top', () => { move(t, 0); $('chosen')?.focus() }) : null,
  button('remove', t, 'Remove', e => act('/remove', t.id, e.currentTarget)),
  queue.running && (t.ready || queue.paused.includes(t)) ? el('p', {className: 'small soft', style: 'flex-basis:100%'}, `You can run it once \u201c${queue.running.name}\u201d has ended or is paused. Only one task runs at a time.`) : null)

export function drawPanel() {
  const found = chosen && find(), panel = $('panel')
  if (found) chosen.kind = found.kind
  panel.hidden = false
  panel.classList.toggle('idle', !chosen)
  panel.replaceChildren(...(chosen ? [
    el('h2', {id: 'chosen', tabIndex: -1}, found ? found.t.name : 'That task isn\u2019t here any more'),
    ...(found ? PANELS[found.kind](found.t).filter(Boolean) : [el('p', {}, 'It was removed, or finished a while ago. The Nights tab shows what ran.')]),
    el('div', {}, el('button', {className: 'act quiet', id: 'close', onclick: () => choose(null)}, 'Close'))]
    : [el('p', {className: 'soft'}, 'Choose a task to read it, edit it or run it.')]))
  cover()
}
