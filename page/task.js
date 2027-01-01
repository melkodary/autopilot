// A task from the queue, and what can be done with it.
import {ask, editAt, go, here, nightAt, taskAt} from './address.js'
import {brakeMeter} from './brake.js'
import {asking, changed, checking, countdown, nights, program, queue, running, settings, trouble, unasked, upNext, usage} from './data.js'
import {draw} from './deck.js'
import {chip, clock, count, date, el, head, icon, link, outside, panel, post, reading, say, several, since, title, upper, wrong} from './dom.js'
import {failed, sentParts} from './decisions.js'
import {comesBack, inShort, itsTasks, mind, takeOut, thisGroup} from './group.js'
import {forgetIdeas} from './ideas.js'
import {livePanel} from './live.js'
import {became, forgetPrs, mergedNote, mergeParts, typeLines} from './merge.js'
import {mockupButton} from './mockups.js'
import {move, sentFirst} from './move.js'
import {forgetNext, nextFront, nextPanels} from './onward.js'
import {details, facts, fold, liveReport, part, prLink, report, reported, runFacts, runList, runPanels, sessionPanel, spent} from './report.js'
import {stackPanel, stackTag} from './stack.js'
import {find, member, taskLines, tasksList} from './side.js'
import {turn} from './queue.js'
import {kindTag} from './types.js'
import {unfoldedHere} from './unfold.js'
/** @import {Task} from './server.js' */

const DONE = {'/remove': 'Removed from the queue.', '/retry': 'It runs again when it\u2019s next.',
  '/take-back': 'Taken back. Your words are still there.', '/leave': 'It is under \u201cRecently done\u201d now.', '/ungroup': 'Broken up. Its tasks are back in line.', '/dont-merge': 'It will wait for you to merge it.', '/pause': on => on ? 'It pauses at its next step, and waits for you.' : 'You took the pause back.'}
const busy = new Set(), refused = {}  // the tasks something is being done with, and why something was refused
export const starting = new Map()  // the tasks that "Run now" was pressed on, until the queue shows them as running

export function forgetRefusals(leaving = true) {
  for (const id of Object.keys(refused)) delete refused[id]
  forgetPrs(leaving)
  forgetNext()
  forgetIdeas()
}
export const refusal = id => refused[id] ? el('p', {className: 'small red refusal', role: 'alert'}, refused[id]) : null

// Returns whether it was done. `said` is what to say then, if not the usual.
export async function act(path, id, on, said) {
  if (busy.has(id)) return false
  busy.add(id)
  delete refused[id]
  draw()
  const problem = await post(path, {task: id, on})
  busy.delete(id)
  if (problem) {
    refused[id] = problem
    say(here === taskAt(id) || unfoldedHere(id) ? '' : problem)  // else nothing here says it
  } else if (path !== '/open') {
    say(said || (path === '/pause' ? DONE[path](on) : path === '/run' ? `It ${alongside(id) ? 'runs' : 'is running'} now${alongside(id)}.` : path === '/take-back' && (queue.sent?.[id] || queue.needs.find(n => n.task === id))?.sent?.conflict ? 'Taken back.' : DONE[path]))
    const gone = path === '/remove' || path === '/ungroup' && !said, read = changed(gone ? id : null)
    if (said || path === '/take-back') busy.add(id)
    if (said || ['/run', '/take-back', '/leave'].includes(path)) await read  // until then its button would look as if it can be pressed again
    busy.delete(id)
    if (gone && here === taskAt(id)) go('#queue')
  }
  draw()
  return !problem
}

// Those that run next to this one, or are about to.
const others = id => [...running(), ...[...starting.values()].filter(t => !running().some(r => r.id === t.id))].filter(t => t.id !== id)
export const alongside = id => others(id).length ? `, next to ${named(others(id))}` : ''
/** @param {Task} t */
const quoted = t => `\u201c${t.name}\u201d`
const named = list => list.length > 1 ? `${list.length} other tasks` : quoted(list[0])
const and = list => list.flatMap((x, i) => [i ? i < list.length - 1 ? ', ' : ' and ' : '', x])
/** @param {Task} t */
const too = (t, list) => {  // which of them work in the same repo
  const same = list.filter(o => o.repo === t.repo)
  return same.length ? `${and(same.map(quoted)).join('')} ${same.length > 1 ? 'are' : 'is'} in ${t.repo} too.` : ''
}

// What is asked before a task starts. `what` is what it does, and `alone` what to know of it when nothing else runs.
/** @param {Task} t */
export function question(t, what, alone = 'It starts a worker, which uses your Claude usage.') {
  const list = others(t.id), pause = settings?.find(s => s.key === 'limits.pause_at_5_hour_percent')?.value, five = usage?.limits.find(l => l.key === 'five_hour')
  if (!list.length) return `${what} ${quoted(t)} now?\n\n${alone} You can pause it from this page.`
  return [`${what} ${quoted(t)} now, next to ${named(list)}?`,
    `That makes ${list.length + 1} tasks at once, so your Claude usage goes up faster.${five && pause ? ` The 5-hour limit ${usage.live ? `is ${five.used}% used now` : `was ${five.used}% used at the last reading`}, and tasks pause at ${pause}%.` : ''}`,
    too(t, list) ? `${too(t, list)} They share ports and the simulator, and their PRs may conflict.` : 'They share this Mac\u2019s ports and simulator.',
    'Nothing else starts by itself while any of them runs. You can pause each one from this page.'].join('\n\n')
}

/** @param {Task} t */
async function runNow(t) {
  if (starting.has(t.id) || busy.has(t.id)) return
  if (!ask(question(t, t.sent?.conflict ? 'Resolve the conflicts of' : t.sent ? `Make ${several(t.sent.n, 'change')} to` : 'Run'))) return
  say('Starting it\u2026')
  starting.set(t.id, t)
  await act('/run', t.id)
  starting.delete(t.id)
  draw()
}

/** @param {Task} t */
export const button = (what, t, label, onclick, className = 'key', ariaLabel = null) => el('button', {className, id: `${what}-${t.id}`, ariaLabel, ariaDisabled: busy.has(t.id) ? 'true' : null, onclick}, icon(what), label)
/** @param {Task} t */
export const pauseButton = t => {
  const label = t.asked ? 'Don\u2019t pause' : t.pausing ? 'Keep it paused' : 'Pause'
  return button('pause', t, label, () => act('/pause', t.id, !t.asked), 'key', `${label}: ${t.name}`)
}
// Turns off that it merges by itself. Before a task runs, its form does that.
/** @param {Task} t @param {() => void} [then] */
export const byHand = (t, then) => t.auto_merge ? el('button', {className: 'key', id: `dont-${t.id}`, ariaDisabled: busy.has(t.id) ? 'true' : null, onclick: async () => { if (await act('/dont-merge', t.id)) then?.() }}, 'Don\u2019t merge by itself') : null
/** @param {Task} t */
const runButton = (t, label = 'Run now', className = 'act') => starting.has(t.id) ? spinning(t, 'Starting\u2026')
  : el('button', {className, id: `run-${t.id}`, ariaDisabled: busy.has(t.id) ? 'true' : null, onclick: () => runNow(t)}, icon('run'), label)
/** @param {Task} t */
const spinning = (t, label) => el('button', {className: 'act', id: `run-${t.id}`, ariaDisabled: 'true'}, icon('spin', 'spin'), label)
// Of changes that were sent, also on the decisions' own screen.
export const sentButtons = {back: t => button('back', t, t.sent?.conflict ? 'Take it back' : 'Take them back', () => act('/take-back', t.id)),
  now: (t, label) => runButton(t, label)}
/** @param {Task} t */
const breakUp = t => button('apart', t, 'Break up', () => {
  if (t.by_owner !== undefined && !ask(`Break up \u201c${t.name}\u201d?\n\nIt gives up the paused session. Its branch stays, and the tasks start again on their own.`)) return
  act('/ungroup', t.id)
})
/** @param {Task} t */
const editLink = (t, label, className) => queue.edit[t.id] ? link(`edit-${t.id}`, editAt(t.id), {className}, icon('edit'), label) : null

// When a paused task goes on: what the program waits for now.
/** @param {Task} t */
const goesOn = t => t.by_owner ? 'When you press \u201cRun now\u201d' : program?.auto ? running().length > 1 ? 'After the tasks that run now' : running().length || program.kind === 'running' ? 'After the task that runs now' : (!countdown() ? upper(program.text) : upNext()?.id === t.id ? upper(countdown()) : t.waits ? null : `After \u201c${upNext()?.name}\u201d`)
  : program?.on ? 'When you press \u201cRun now\u201d, or switch autopilot on' : 'When you press \u201cRun now\u201d'

// In the row of a group, opening it comes first.
/** @param {Task} t */
const tools = (t, ...links) => el('div', {className: 'row'}, t.group ? links : null,
  t.able || starting.has(t.id) ? runButton(t, 'Run now', t.group && links.length ? 'key' : 'act') : null, editLink(t, 'Edit', 'key'),
  t.ready && queue.tonight.findIndex(x => x.id === t.id) > sentFirst() ? button('top', t, 'Move to the top', () => move(t.id, 0)) : null,
  t.group ? breakUp(t) : button('remove', t, 'Remove', () => act('/remove', t.id), 'key danger'), t.group ? null : links, queue.paused.some(p => p.id === t.id) ? byHand(t) : null, refusal(t.id))
// What runs now, next to which this one can.
/** @param {Task} t */
export const beside = (t, can = 'You can run this one') => {
  const list = running(), many = list.length > 1
  return !list.length || refused[t.id] || starting.has(t.id) ? '' : `${many ? `${list.length} other tasks run` : `${quoted(list[0])} runs`} now. ${can} next to ${many ? 'them' : 'it'}. ${too(t, list)}`.trim()
}
/** @param {Task} t */
export const nextTo = t => and(running().filter(o => o.id !== t.id).map(o => link(`beside-${o.id}`, taskAt(o.id), {className: 'link'}, o.name)))
/** @param {Task} t */
export const goOn = t => nextTo(t).length ? ` The other ${running().length > 2 ? 'tasks go' : 'task goes'} on.` : ''
const note = text => text ? el('p', {className: 'small soft'}, text) : null
// What a group's screen has under its head. `fixed` is while it can't be changed.
/** @param {Task} t @param {boolean} [fixed] */
const inside = (t, fixed) => t.group ? [itsTasks(t, fixed, !fixed && !t.unfit), comesBack(t)] : null
/** @param {Task} t */
const apart = t => t.group ? note(`Breaking up puts the ${t.group.length} tasks back in line, where the group is. Nothing is removed.`) : null

// The phases in the spec of a build, and the agents that work on each.
/** @param {Task} t */
function phases(t) {
  if (!t.plan) return null
  const list = t.plan.phases, numbered = list.filter(p => p.number !== null).length
  return panel('', head('Phases', numbered ? count(numbered) : null), list.length
    ? el('ol', {className: 'lines'}, list.map(p => el('li', {className: 'phase'},
      el('h3', {}, numbered ? el('span', {className: 'n'}, p.number === null ? '' : String(p.number)) : null, el('span', {dir: 'auto'}, p.name)),
      el('ul', {className: numbered ? 'agents indented' : 'agents'}, p.agents.map(a => el('li', {},
        el('span', {className: 'grow', dir: 'auto'}, a.work), el('span', {className: `mono ${a.wrong ? 'red' : 'soft'}`}, a.on),
        a.wrong ? el('span', {className: 'warn small red'}, 'Fable 5.2 must not build. Change this in the spec.') : null))))))
    : el('p', {className: 'body soft'}, t.plan.says))
}

/** @param {Task} t @param {any} [state] @param {any} [next] */
const about = (t, state, next) => panel('body', facts([['State', state], ['Goes on', next], ...(t.group ? [] : [['Repo', t.repo], ['Led by', t.led]]), ...written(t)]))
// What only the task says of itself.
/** @param {Task} t @returns {any[][]} */
const written = t => [['Runs after', t.after?.length ? t.after.join(', ') + (t.stack ? ', without waiting for the merge' : '') : null], ['Sources', sources(t)]]
/** @param {Task} t */
const sources = t => t.sources?.length ? t.sources.map((s, i) => el('div', {className: 'mono'}, /^https?:/.test(s) ? outside(`source-${i}`, s, 'link', s) : s)) : null
/** @param {Task} t */
const id = t => t.id ?? t.task
// Whether this is what was opened: by a group's address, or by that of one of its tasks.
/** @param {Task} t */
const opened = (asked, t) => asked === id(t) || !!asked && queue.inside?.[asked] === id(t)
/** @param {Task} t */
const lead = (t, word, tone, ...more) => panel('lead stack',
  el('div', {className: 'row'}, chip(word, tone), kindTag(t), stackTag(t), el('span', {className: 'mono soft'}, [t.repo, t.group ? '' : t.led].filter(Boolean).join(' \u00b7 ')), opened(asking, t) ? el('span', {className: 'small soft'}, 'Checking GitHub\u2026') : opened(unasked, t) ? el('span', {className: 'small amber'}, 'GitHub can\u2019t be read now, so this is how it was last seen') : null),
  title(t.name), ...more)
/** @param {Task} t */
const said = (t, text = t.task) => text ? el('p', {className: 'text', dir: 'auto'}, text) : null
// The runs of this task that the nights still hold, the latest first.
export const runs = id => (nights || []).flatMap(n => n.tasks).filter(t => t.task === id || t.tasks_of?.includes(id)).sort((a, b) => b.from - a.from)
function ran(id) {
  const all = runs(id)
  return details(all.length > 1 ? all.map(folded) : all.map(t => runFacts(t, ['Changes', t.changed])), all.length)
}
/** @param {Task} t */
const folded = t => fold({...t, id: t.from}, 'clock', `Run of ${date(t.from)}, ${clock(t.from)}`, spent(t), [runFacts(t, ['Ended', t.status === 'Running' ? '' : t.status], ['Changes', t.changed])])

// A running task's two tabs: what it does now, and everything about it, each thing said once. Earlier runs are folded under that.
/** @param {Task} t */
function tabs(t) {
  const all = runs(t.id), now = all.find(r => r.status === 'Running'), earlier = all.filter(r => r !== now), by = nextTo(t)
  // The queue knows the run as soon as it starts. The nights add what it cost, how it was split and who it started.
  const run = {...now, repo: t.repo, from: t.from, type: now?.type || t.type, lead: now?.lead || t.led}
  const list = facts([['Started', `${date(t.from)}, ${clock(t.from)}, ${since(t.from)} ago${now?.by_hand ? ', by hand' : ''}`], ['Runs next to', by.length ? by : null],
    ...runList(run).filter(([name]) => name !== 'Ran'), ...written(t)])
  const live = livePanel(t)
  return liveReport(t, live && part('now', 'Now', '', [live]), part('details', 'Details', '', [list, ...earlier.map(folded)]))
}

// What a task needs the owner for, and what can be done about it. `links` go beside its buttons.
/** @param {Task} n */
const needed = (n, ...links) => [n.ask ? [el('p', {className: 'label amber'}, 'It asks'), el('p', {className: 'mid', dir: 'auto'}, n.ask)] : null, n.text ? el('p', {className: n.ask ? 'soft' : ''}, n.text) : null,
  n.came ? el('p', {className: 'small'}, el('b', {className: 'blue'}, n.came.text), el('span', {className: 'soft'}, ` \u00b7 ${since(n.came.at)} ago`)) : null, failed(n) ? el('div', {className: 'row'}, el('p', {className: 'small red'}, failed(n)), n.sent.conflict ? sentButtons.back(n) : null) : null,
  n.recommend ? el('p', {}, el('b', {className: 'amber'}, 'It recommends: '), n.recommend) : null,
  n.kind === 'Review' && n.pr ? mergeParts(n, prLink(n, 'key'), mockupButton(n), links) : el('div', {className: 'row'}, n.kind === 'To read' ? button('passed', n, 'Got it', () => act('/leave', n.id), 'act') : null, prLink(n), mockupButton(n), n.stuck ? [n.group ? null : editLink(n, 'Edit the task', 'act'), button('retry', n, 'Try again', () => act('/retry', n.id), n.group ? 'act' : 'key'), n.group ? editLink(n, 'Edit', 'key') : null, button('open', n, 'Open its files', () => act('/open', n.id)), n.group ? breakUp(n) : null] : null, links, refusal(n.id)),
  n.kind === 'Review' && n.pr ? null : typeLines(n), note(n.hint)]
// Changes to it were sent: what becomes of them.
/** @param {Task} t @param {boolean} [pausing] @param {any[]} links */
const sentOn = (t, pausing, ...links) => {  // `pausing` is whether its Pause is beside it already
  const s = sentParts(t)
  return [el('p', {}, `${t.sent.conflict ? 'Its session was asked to resolve the conflicts of its PR' : `Making ${several(t.sent.n, 'change')} ${t.pr ? 'to its PR' : 'on its branch'}`}. ${s.text}`), el('div', {className: 'row'}, pausing ? null : s.tools, prLink(t, 'key'), mockupButton(t), links), note(s.foot)]
}
/** @param {Task} t */
const gone = t => note(`It can\u2019t be changed while it is paused. ${t.group ? 'Breaking it up' : 'Removing it'} gives up the session, and leaves its branch.`)

// What an unfolded row shows: what its task's screen shows first, with the main buttons and the way to the rest.
/** @param {Task} t */
const words = t => [t.task ? el('p', {className: 'text clamp', dir: 'auto'}, t.task) : t.sources?.length ? el('p', {className: 'mono soft'}, t.sources.join(', ')) : null,
  t.group ? inShort(t) : null, t.warnings?.map(mind)]
/** @type {{[kind: string]: (t: Task, open: any) => any}} */
const FRONTS = {
  needs: needed,
  running: (t, open) => [words(t), el('div', {className: 'row'}, open)],  // its Pause is beside the row
  paused: (t, open) => [words(t), tools(t, open), note(beside(t)), gone(t)],
  next: (t, open) => [words(t), tools(t, open), note(beside(t))],
  waiting: (t, open) => [words(t), tools(t, open), note(t.able ? beside(t) : '')],
  done: (t, open) => [t.built ? el('p', {}, t.built) : null, el('div', {className: 'row'}, prLink(t, 'key'), mockupButton(t), open), mergedNote(t)],
  ready: (t, open) => [t.built ? el('p', {}, t.built) : null, nextFront(t), el('div', {className: 'row'}, prLink(t, 'key'), mockupButton(t), open), mergedNote(t)]}
/** @param {Task} t */
export function front(kind, t) {
  const first = Array.isArray(t.group) && ['next', 'waiting', 'paused'].includes(kind)
  const open = link(`go-${t.id}`, taskAt(t.id), {className: first ? 'act' : 'key', ariaLabel: `Open ${t.name}`}, first ? 'Open the group' : 'Open', icon('go')), sent = t.changes && queue.sent[t.id]
  return sent ? sentOn(sent, kind === 'running', open) : FRONTS[kind](t, open)
}

/** @type {{[kind: string]: (t: Task) => any}} */
const SCREENS = {
  // Changes to it were sent: it is done, and its report is the one from before.
  sent: t => {
    const {state} = sentParts(t)
    return [lead(t, state, state === 'Running' ? 'green' : 'soft', sentOn(t, false), brakeMeter(running().find(r => r.id === id(t)))), stackPanel(t), report(t, reported(t), ran(t.id))]
  },
  needs: n => [lead(n, n.kind, undefined, Array.isArray(n.group) ? said(n, n.task_text) : null), panel('alert body stack', needed(n)), stackPanel(n), Array.isArray(n.group) ? [itsTasks(n, false, false, true), comesBack(n)] : null, report(n, reported(n), ran(n.id))],
  running: t => [lead(t, t.pausing ? 'Pausing' : 'Running', 'green', said(t), el('div', {className: 'row'}, t.pausing ? null : spinning(t, 'Running'), pauseButton(t), byHand(t), refusal(t.id)), brakeMeter(t),
    note(t.pausing ? `It pauses at its next step${t.group ? ', once the task it is on is done' : ''}. Agents it started finish first. ${t.asked ? 'It then waits until you run it again.' : 'It goes on by itself later, unless you keep it paused.'}` : 'It can\u2019t be changed while it runs. Pausing keeps its work, and it stays paused until you run it again.' + goOn(t))),
  tabs(t), inside(t, true), phases(t)],
  paused: t => [lead(t, 'Paused', 'soft', said(t), tools(t), note(beside(t)), gone(t)), inside(t, true), phases(t), about(t, t.note, goesOn(t)), report(t, ran(t.id))],
  next: t => {
    const n = queue.tonight.findIndex(x => x.id === t.id) + 1
    return [lead(t, starting.has(t.id) ? 'Starting' : `Next \u00b7 number ${n}`, 'soft', said(t), tools(t), note(beside(t)), apart(t)), inside(t), phases(t), about(t, starting.has(t.id) ? 'Starting' : `Number ${n} in line${t.group && turn(t) ? `, ${turn(t)}` : ''}`), report(t, ran(t.id))]
  },
  waiting: t => [lead(t, 'Waiting', 'soft', said(t), tools(t), note(t.able ? beside(t) : ''), apart(t)), inside(t), phases(t), about(t, t.note), report(t, ran(t.id))],
  done: t => [lead(t, became(t), {merged: 'purple', done: 'green'}[t.how] || 'soft', t.built ? el('p', {}, t.built) : null, t.pr ? el('div', {className: 'row'}, prLink(t, t.next?.length ? 'key' : 'act'), mockupButton(t)) : null, mergedNote(t)), stackPanel(t), nextPanels(t),
    panel('body', facts([['Repo', t.repo], ['Finished', `${date(t.at)}, ${t.by_itself ? 'merged by itself' : t.how}`]])), report(t, reported(t), ran(t.id))]}
SCREENS.ready = SCREENS.done

// A task that is in a group: it runs with that, but can be changed and taken out.
function memberScreen({kind, t, m, n}) {
  const fixed = kind === 'running' || kind === 'paused', all = t.group.length
  return [lead(m, 'In a group', 'soft', said(m), el('div', {className: 'row'}, link('its-group', taskAt(t.id), {className: 'act'}, 'Open its group'), editLink(m, 'Edit', 'key'),
    fixed ? null : [button('out', m, 'Take it out', () => takeOut(m, t)), button('remove', m, 'Remove', () => act('/remove', m.id), 'key danger')], refusal(m.id)),
  note(fixed ? `It can\u2019t be changed while its group ${kind === 'paused' ? 'is paused' : 'runs'}.` : 'It runs with its group, so it has no \u201cRun now\u201d of its own. Editing it gives the whole group a fresh start.')),
  panel('body', facts([['State', [`Number ${n + 1} of ${all} in `, link('in-group', taskAt(t.id), {className: 'link'}, t.name)]], ['Repo', m.repo],
    ['Led by', t.led && [`${t.led}, as its group`, m.led && m.led !== t.led ? el('small', {}, `You set ${m.led}. The worker is told, and may use that for an agent it gives this task to.`) : null]],
    ['Runs after', m.after?.length ? m.after.join(', ') : null], ['Sources', sources(m)]]))]
}

export function taskScreen(id) {
  const queueLevel = ['Queue', '#queue'], part = !find(id) && member(id)
  if (part) return {trail: [queueLevel, [part.t.name, taskAt(part.t.id)], [part.m.name, taskAt(id)]], main: memberScreen(part), side: tasksList(part.t.id)}
  // One that was done in a group is on its group's screen.
  if (!find(id) && queue?.inside?.[id] && find(queue.inside[id])) id = queue.inside[id]
  const found = find(id), its = Array.isArray(found?.t.group) ? thisGroup(found.t, ['running', 'paused'].includes(found.kind)) : null
  const ran = runs(id), side = [its, runPanels(ran[0], true), sessionPanel(ran.length ? ran : running().filter(t => t.id === id)), queue ? tasksList(id) : null]
  if (found) {
    const all = taskLines().map(l => taskAt(l.t.id))
    return {trail: [queueLevel, [found.t.name, taskAt(id)]], main: found.t.changes && queue.sent[id] ? SCREENS.sent(queue.sent[id]) : SCREENS[found.kind](found.t), side, lines: {all, at: all.indexOf(taskAt(id))}}
  }
  if (checking()) return {trail: [queueLevel, ['A task', taskAt(id)]], main: reading('Looking for this task', 'Reading the queue\u2026'), side}
  const latest = nights?.[0]
  return {trail: [queueLevel, ['Not found', taskAt(id)]], side, main: trouble ? wrong('The queue can\u2019t be read now, so this task can\u2019t be found.')
    : wrong('That task isn\u2019t in the queue any more. It was removed, or finished a while ago.', latest ? link('latest', nightAt(latest), {className: 'key'}, 'See the latest night') : null)}
}
