// Draws the page: the top, the menu, the main part with what is open, and the side with what belongs to it.
import {aimed, changesAt, decisionsAt, here, nextAt, taskAt, up, where} from './address.js'
import {countdown, look, program, queue, readBrake, running, trouble, updated, upNext, usage} from './data.js'
import {brakeDoes, brakeScreen} from './brake.js'
import {cardScreen, changesScreen, filled} from './decisions.js'
import {$, el, icon, link, post, put, say, several, since, upper, wrong} from './dom.js'
import {formScreen} from './form.js'
import {home} from './home.js'
import {ideasScreen} from './ideas.js'
import {menu} from './menu.js'
import {notPulled} from './merge.js'
import {mockupScreen} from './mockups.js'
import {dragging} from './move.js'
import {nightScreen, ranScreen} from './nights.js'
import {addedInForm, inForm, stepName} from './onward.js'
import {queueScreen} from './queue.js'
import {allSettings, roomScreen} from './room.js'
import {sessionScreen} from './session.js'
import {sessionsScreen} from './sessions.js'
import {settingsScreen} from './settings.js'
import {nightsList} from './side.js'
import {statsScreen, toStats} from './stats.js'
import {taskScreen} from './task.js'
/** @import {Task} from './server.js' */

export let trail = []  // where you are, below home: [name, address]
export let lines = {all: [], at: -1}  // the addresses in the side's list, and which one is open

// A new task that is filled in from a finished one: its address, what it is filled in with, and where that comes from.
const fromChanges = at => ({at: changesAt(at.id, at.n), give: () => filled(at.id, at.n), says: 'Filled in from what you want changed.', back: [decisionsAt(at.id), 'See the decisions'], none: 'There is nothing to change here, or it is in a new task already.'})
const fromNext = id => ({at: nextAt(id), give: () => inForm(id), says: `Filled in from \u201c${stepName(id)}\u201d.`, added: () => addedInForm(id), back: [taskAt(id), 'See the task'], none: 'This can\u2019t be queued from here now. It may be in the queue already.'})

const SCREENS = {home: () => home(), queue: at => at.id ? taskScreen(at.id) : queueScreen(), nights: at => at.n ? ranScreen(at.id, at.n) : nightScreen(at.id),
  ideas: () => ideasScreen(), sessions: () => sessionsScreen(), room: () => roomScreen(), brake: () => ({trail: [['Room to run', '#room'], ['Brake', '#brake']], main: brakeScreen(), side: [brakeDoes(), allSettings(), toStats()]}), stats: () => ({trail: [['Statistics', '#stats']], main: statsScreen(), wide: true}), settings: () => settingsScreen(), add: at => formScreen(null, at.id && fromChanges(at)), next: at => formScreen(null, fromNext(at.id)), edit: at => formScreen(at.id),
  decisions: at => at.n ? cardScreen(at.id, at.n) : changesScreen(at.id),
  session: at => sessionScreen(at.id, at.n),
  mockup: at => mockupScreen(at.id, at.n, at.of),
  unknown: () => ({trail: [['Not found', here]], main: wrong('There is nothing at this address.'), side: [nightsList()]})}

export function draw() {
  if (dragging) return  // the drop draws it
  const was = /** @type {HTMLInputElement} */ (document.activeElement), focused = was?.id, caret = [was?.selectionStart, was?.selectionEnd], screen = SCREENS[where().screen](where())
  trail = screen.trail || []
  lines = screen.lines || {all: [], at: -1}
  document.title = trail.length ? `${trail.at(-1)[0]} \u00b7 Autopilot` : 'Autopilot'
  document.body.className = screen.full ? 'full' : screen.wide ? 'no-side' : ''
  drawTop()
  put($('menu'), menu())
  $('trail').hidden = !trail.length
  put($('trail'), trail.length ? [link('trail-home', '#', {}, 'Overview'), trail.map(([name, href], i) => [icon('go'),
    i < trail.length - 1 ? link(`trail-${i}`, href, {}, name) : el('span', {'aria-current': 'page'}, name)]),
  link('close', up(), {className: 'close'}, 'Close ', el('kbd', {}, 'Esc'))] : [])
  put($('notices'), notices())
  put($('main'), screen.main)
  put($('side'), screen.side || [])
  // What had the focus was drawn again, or is gone.
  if (focused && document.activeElement?.id !== focused) {
    ($(focused) || $('title'))?.focus({preventScroll: true})
    if (typeof caret[0] === 'number') /** @type {HTMLInputElement} */ ($(focused))?.setSelectionRange?.(caret[0], caret[1])  // or typing would go on at another place
  }
  aimed()
}

// The one switch: whether autopilot starts tasks by itself. Each task has its own buttons to run or pause it.
let switching = false
const toggle = () => el('button', {className: 'switch', id: 'auto', role: 'switch', ariaChecked: String(!!program?.auto), ariaLabel: 'Autopilot', disabled: !program?.on,
  title: program?.on ? 'Whether autopilot starts tasks by itself' : null, onclick: async () => {
    if (switching) return
    switching = true
    const on = !program.auto, problem = await post('/auto', {on})
    switching = false
    say(problem || (on ? 'Autopilot is on.' : `Autopilot is off.${running().length ? ` The running ${running().length > 1 ? 'tasks go' : 'task goes'} on.` : ''}`))
    look()
    setTimeout(look, 6000)  // by then it has looked again too
  }}, program?.auto ? 'On' : 'Off')

/** @param {Task} t */
const task = (t, name = t.name) => link(`now-${t.id}`, taskAt(t.id), {}, name)

// What the running tasks do. Three or more are only counted, with the way to all of them.
function works() {
  const at = running().filter(t => !t.pausing), ending = running().filter(t => t.pausing), its = ending.length > 1 ? 'their' : 'its'
  const all = list => link('now-tasks', '#queue', {'data-aim': 'running'}, several(list.length, 'task'))
  if (running().length > 2) return !at.length ? ['Pausing ', all(ending), ` at ${its} next step`] : ['Working on ', all(at), ending.length ? `, pausing ${ending.length}` : '']
  const verb = t => t?.conflict ? 'resolving the conflicts of ' : t?.changes ? 'making ' : 'working on '
  return [at.map((t, i) => [i ? ', and ' : '', i && verb(at[0]) === verb(t) ? '' : i ? verb(t) : upper(verb(t)), t.changes && !t.conflict ? `${several(t.changes, 'change')} to ` : '', task(t, t.changes ? t.of : t.name), `, for ${since(t.from)}`]),
    at.length && ending.length ? '. ' : '', ending.length ? ['Pausing ', ending.map((t, i) => [i ? ' and ' : '', task(t)]), ` at ${its} next step`] : '']
}

// What autopilot does now, and what comes next.
function state() {
  const {on, auto, kind, text = ''} = program || {}, next = upNext()
  if (running().length) return [works(), !on || auto ? '' : `. Nothing starts after ${running().length > 1 ? 'them' : 'it'}`]
  if (!program) return ''
  if (kind === 'running') return !queue ? 'Working on a task' : 'Starting a task'
  if (!on) return 'Not set up to start tasks by itself. For that, run \u201cpython3 autopilot.py on\u201d'
  if (kind === 'stopped') return `${text.replace('Stopped itself:', 'It switched itself off, because')}. Nothing starts by itself`
  if (!auto) return 'Nothing starts by itself'
  if (kind !== 'waiting' || !next) return text
  return ['Next: ', task(next), countdown() ? `, ${countdown()}` : `. ${text}`]
}

function drawTop() {
  put($('switch'), toggle())
  put($('now'), el('span', {}, state()))
}

const letting = new Set()  // the sessions that are being let go on
function notices() {
  const over = usage?.limits.find(l => l.warning && (l.key !== 'fable' || queue?.fable_next))?.warning
  return [updated ? el('div', {className: 'notice', role: 'status'}, el('span', {className: 'grow'}, 'Autopilot was updated. Refresh to see the new version.'),
    el('button', {className: 'key', id: 'refresh', onclick: () => location.reload()}, 'Refresh')) : null,
    trouble ? el('p', {className: 'notice bad', role: 'alert'}, trouble) : null,
    notPulled().map(text => el('p', {className: 'notice', role: 'status'}, text)),
    over && queue?.tonight.length ? el('p', {className: 'notice'}, over) : null,
    (program?.stopped_sessions || []).map(s => el('div', {className: 'notice bad', role: 'status'},
      el('span', {className: 'grow'}, el('b', {}, s.title), ` was stopped: ${s.used}.`),
      el('button', {className: 'key', id: `let-go-${s.session}`, onclick: async () => {
        if (letting.has(s.session)) return
        letting.add(s.session)
        say(await post('/let-go', {session: s.session}) || 'It can go on. Tell it to continue in that session.')
        letting.delete(s.session)
        look()
        readBrake()
      }}, 'Let it go on')))]
}
