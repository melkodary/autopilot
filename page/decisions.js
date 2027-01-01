// The decisions of a finished task: a card for each with what was asked about it, and what the owner wants changed.
import {ask, changesAt, decisionsAt, go, here, taskAt} from './address.js'
import {changed, checking, countdown, load, marked, marks, nights, program, queue, readMarks, running, trouble} from './data.js'
import {draw} from './deck.js'
import {chip, clock, el, icon, link, panel, post, put, reading, say, several, since, title, wrong} from './dom.js'
import {mergedNote, mergeParts} from './merge.js'
import {headId, itsNext, mine, offered} from './onward.js'
import {prLink} from './report.js'
import {rows} from './side.js'
import {alongside, beside, goOn, nextTo, pauseButton, question, refusal, sentButtons, starting} from './task.js'
/** @import {Mark, Question, Task} from './server.js' */

export const MARKS = {kept: ['Kept', 'green', 'passed'], change: ['To change', 'amber', 'edit'], changed: ['Changed', 'blue', 'passed'], task: ['In a new task', 'blue', 'go'], open: ['Open', 'soft', 'undecided'], not: ['Not changed', 'red', 'failed']}
const OPEN = ['open', 'not']  // what wasn't changed is still to be looked at
export const markOf = (session, n) => marks?.[session]?.[n] || {mark: 'open'}
// The decisions with one of these marks, each with its number.
/** @param {Task} t */
export const those = (t, ...which) => t.decisions.map((d, i) => ({d, n: i + 1, ...markOf(t.cards, i + 1)})).filter(x => which.includes(x.mark))

// What was asked about a decision, and what came of it.
/** @param {Question} q */
const waits = q => q.a === undefined && !q.failed
/** @param {Mark} m */
const answers = m => (m.thread || []).filter(q => q.a !== undefined)
const talks = session => Object.values(marks?.[session] || {}).flatMap(m => m.thread || [])
const everyone = () => Object.keys(marks || {}).flatMap(talks)
const waiting = session => talks(session).some(waits)

// The finished task: from the queue, or from a night when it is long gone there.
function finished(id) {
  const {needs, ready, done} = queue ? rows(queue) : {needs: [], ready: [], done: []}, ran = () => (nights || []).flatMap(n => n.tasks).find(t => t.task === id && t.cards)
  return queue?.sent?.[id] || [...needs, ...ready, ...done].find(t => t.id === id) || ran() && {...ran(), id}
}

// While changes are sent, their cards can only be read. After a run that failed they can be marked again.
/** @param {Task} t */
const held = t => !!t.sent && !t.sent.failed
/** @param {Task} t */
const undone = t => !!t.sent?.failed && !t.sent.conflict  // whether changes were sent and not made
/** @param {Task} t */
export const failed = t => t.sent?.failed && t.sent.conflict ? `The conflicts were not resolved. ${t.sent.error}${/[.!?]$/.test(t.sent.error) ? '' : '.'}` : undone(t) ? `Your ${several(t.sent.n, 'change')} ${t.sent.n === 1 ? 'was' : 'were'} not made. ${t.sent.error}${/[.!?]$/.test(t.sent.error) ? '' : '.'}${t.pr ? ' The PR may have a part of them.' : ''}` : ''

// How far the owner is with them, and where to go on. With `numbers`, only with these.
/** @param {Task} t @param {number[]} [numbers] */
export function progress(t, numbers) {
  if (!marks) return null
  const these = (...which) => those(t, ...which).filter(c => !numbers || numbers.includes(c.n))
  if (!numbers && held(t) && t.sent.conflict) return {text: 'Only to read while its conflicts are being resolved', to: decisionsAt(t.id ?? t.task), label: 'Look at them'}
  if (!numbers && (held(t) || undone(t))) return {text: `${several(t.sent.n, 'change')} ${t.sent.failed ? 'not made' : 'sent'}`, to: decisionsAt(t.id ?? t.task), label: t.sent.failed ? 'See what went wrong' : 'Look at them'}
  const counts = Object.keys(MARKS).filter(k => k !== 'not').map(k => [these(...k === 'open' ? OPEN : [k]).length, k]).filter(c => c[0]), [next] = these(...OPEN)
  return {text: counts.map(([n, k]) => `${n} ${MARKS[k][0].toLowerCase()}`).join(', '), open: !!next, to: decisionsAt(t.id ?? t.task, next?.n ?? numbers?.[0]),
    label: !next ? 'Look at them' : counts.length > 1 ? 'Go on' : 'Go through them'}
}

// What to ask before this PR is merged: another task may have worked on it too, and has decisions of its own.
/** @param {Task} t */
export function notMade(t) {
  if (!marks) return 'What you said of its decisions can\u2019t be read now. Merge anyway?'
  const all = queue.needs.filter(n => n.cards && n.pr?.toLowerCase() === t.pr.toLowerCase()), left = all.reduce((sum, n) => sum + those(n, 'change').length, 0)
  const waits = all.flatMap(n => those(n, 'task')).filter(c => !c.task.done), names = [...new Set(waits.map(c => `\u201c${c.task.name}\u201d`))]
  // Changes to research or a spec aren't lost with the merge.
  const next = all.map(n => ({n, steps: (n.next || []).filter(s => s.state === 'open' && mine(n, s, 'change').length)})).filter(x => x.steps.length)
  const go = next.reduce((sum, x) => sum + x.steps.reduce((sum, s) => sum + mine(x.n, s, 'change').length, 0), 0)
  const still = go ? ` ${go < left ? `${go} of them` : left === 1 ? 'It' : 'They'} can still go into ${next.length > 1 ? 'what comes next' : itsNext(next[0].n, next[0].steps)}.` : ''
  return [left ? `${several(left, 'change')} ${left === 1 ? 'isn\u2019t' : 'aren\u2019t'} sent. Merge without ${left === 1 ? 'it' : 'them'}?${still}` : '',
    waits.length ? `${several(waits.length, 'change')} ${waits.length === 1 ? 'is' : 'are'} in ${names.join(' and ')}, which ${names.length === 1 ? 'isn\u2019t' : 'aren\u2019t'} done. Merge without ${waits.length === 1 ? 'it' : 'them'}?` : ''].filter(Boolean).join('\n')
}

// Whether only a new task can make the changes: the session can't go on. Else what stands in the way is for the owner to solve.
/** @param {Task} t */
const anew = t => !!t.hindered && t.hindered.kind !== 'switch'
/** @param {Task} t */
const canSend = t => queue?.became?.[t.id] === 'open' && !anew(t)

// Where the changes can still go: what the overview says of it, and how the new task begins.
/** @param {Task} t */
function place(t) {
  const became = {merged: 'merged', closed: 'closed'}[t.hindered?.kind] || queue?.became?.[t.id]
  if (!became) return ['Reading the queue\u2026', '']
  if (t.only_report) return ['A new task makes these changes.', 'An earlier task answered with a report only, and changed no files. Make these changes to its answer.']
  if (anew(t) && became === 'open') return [`${t.hindered.text}. A new task can still make these changes${t.pr ? ' in the same PR' : ''}.`, t.pr ? 'Make these changes in this PR, on its own branch.' : `Make these changes on the branch ${t.branch}, which has no PR.`]
  if (t.pr) return {merged: ['The PR is merged, so these need a PR of their own.', 'This PR is merged. Make these changes in a new PR.'],
    closed: ['The PR was closed without a merge. A new task can start from its branch, and open a new PR.', 'This PR was closed. Start from its branch, make these changes, and open a new PR.'],
    open: ['A new task makes these changes in the same PR.', 'Make these changes in this PR, on its own branch.']}[became]
  return became === 'open' && t.branch ? ['A new task makes these changes on the same branch.', `Make these changes on the branch ${t.branch}, which has no PR.`]
    : ['A new task makes these changes.', became === 'merged' ? 'The work this is about is merged. Make these changes on top of it.' : 'Make these changes.']
}

// The changes as a task's text has them, each with what was asked about it.
export const asText = (list, before = '') => list.map((c, i) => [`${i + 1}. ${before}${c.late && c.d.was || c.d.what}`, `I want: ${c.want}`, ...answers(c).flatMap(q => [`I asked: ${q.q}`, `The session said: ${q.a}`])].join('\n   ')).join('\n\n')
/** @param {Task} t */
const goesOn = t => { const numbers = offered(t).flatMap(s => s.numbers); return c => numbers.includes(c.n) }  // whether a change is to something that has a next step

// What the form of a new task is filled in with, or nothing if there is nothing to change. Of a group, `part` tells the changes that
// can go into a next step from the rest.
export function filled(id, part) {
  const t = queue?.became?.[id] && finished(id), list = (t?.cards ? those(t, 'change') : []).filter(c => part === 'next' ? goesOn(t)(c) : part === 'rest' ? !goesOn(t)(c) : true)
  // Changes to an open PR are a review of it. Anything else is custom.
  return list.length ? {repo: t.repo, name: `${t.name.slice(0, 42).trim()} changes`, sources: t.pr || '', type: t.pr && queue?.became?.[t.id] === 'open' ? 'review' : 'custom',
    task: `${place(t)[1]} They are about decisions its worker made.\n\n${asText(list)}`,
    changes: {task: id, session: t.cards, asked: Object.fromEntries(list.map(c => [c.n, c.want]))}} : null
}

const cards = {}  // each is made once, and keeps what is typed in it until that is sent
export const typedWords = () => Object.values(cards).some(c => {
  const {mark, want} = markOf(c.session, c.n)  // in a new task it can't be sent any more, and what was only put back is no news
  return c.sending && c.sending.again === undefined || mark !== 'task' && c.field.value.trim() && c.field.value !== c.back || mark === 'change' && c.editing && c.editor.value !== want
})
export function forgetRefused() {
  for (const c of Object.values(cards)) c.refused = c.unasked = ''
  for (const id of Object.keys(unsent)) delete unsent[id]
}
let busy = false

// Returns whether it was done.
async function decide(c, mark, want = '', suggested = false) {
  if (busy) return false
  busy = true
  const before = markOf(c.session, c.n), at = here
  let now
  c.refused = await post('/decide', {task: c.id, session: c.session, number: c.n, mark, want}, said => { now = JSON.parse(said) })
  busy = false
  if (c.refused) {
    if (here !== at) say(c.refused)
    load()  // it may have changed elsewhere
    draw()
    return false
  }
  c.editing = false
  const theirs = before.mark === 'change' && before.want !== c.d.other_way && !answers(before).some(q => q.change === before.want)
  if ((mark !== 'change' || suggested) && theirs && !c.field.value) c.field.value = c.back = before.want  // their own words aren't lost
  marked(c.session, now)
  return true
}

/** @param {Task} t */
async function keep(c, t) {
  const kept = markOf(c.session, c.n).mark === 'kept', at = here
  if (!await decide(c, kept ? 'open' : 'kept') || kept || here !== at) return
  const open = those(t, ...OPEN), next = open.find(x => x.n > c.n) || open[0]
  go(decisionsAt(c.id, next?.n), next ? 'keep' : 'title')
}

async function own(c) {
  const words = c.field.value
  if (!words.trim()) return c.field.focus()
  if (await decide(c, 'change', words) && c.field.value === words) c.field.value = ''
}

// Puts what was typed to the session, or an earlier question once more.
async function askSession(c, again) {
  const words = c.field.value, at = here
  if (c.sending) return
  if (again === undefined && !words.trim()) return c.field.focus()
  c.sending = {q: words, at: Date.now() / 1000, again}  // shown at once: looking at the usage takes seconds
  c.unasked = ''
  if (again === undefined) c.field.value = ''
  draw()
  let now
  const problem = await post('/ask', {task: c.id, session: c.session, number: c.n, ...again === undefined ? {words} : {again}}, said => { now = JSON.parse(said) })
  c.sending = null
  if (!problem) return marked(c.session, now)
  c.unasked = problem
  if (again === undefined) c.field.value = [words, c.field.value].filter(Boolean).join('\n\n')
  if (here !== at) say(problem)
  draw()
}

async function stopAsking(c, place) {
  const problem = await post('/stop-asking', {task: c.id, session: c.session, number: c.n, place}, said => marked(c.session, JSON.parse(said)))
  if (!problem) return
  c.unasked = problem
  draw()
}

// The owner has the card in front of them, so its answers are no news any more.
/** @param {Mark} m */
async function saw(c, m) {
  if (c.seeing || document.hidden || !answers(m).some(q => !q.seen)) return
  c.seeing = true
  await post('/saw', {task: c.id, session: c.session, number: c.n}, said => marked(c.session, JSON.parse(said)))
  c.seeing = false
}

// While a question is open, its seconds count up, and the server is asked for the answer every other second.
let ticks = 0
setInterval(async () => {
  const open = Object.keys(marks || {}).filter(waiting)
  if (document.hidden || !open.length && !Object.values(cards).some(c => c.sending)) return
  draw()
  if (ticks++ % 2) return
  for (const session of open) {
    const before = talks(session).filter(waits).map(q => q.place)
    await readMarks(session)
    const there = talks(session).find(q => before.includes(q.place) && q.a !== undefined)
    if (there && !cards[`${session}/${there.number}`]?.article.isConnected) say(`The session answered what you asked about decision ${there.number}.`)  // else it is on the screen
  }
}, 1000)

function edit(c, on) {
  c.editing = on
  c.editor.value = markOf(c.session, c.n).want
  draw();
  (on ? c.editor : document.getElementById('edit-want'))?.focus()
}

function make(t, n) {
  const c = {id: t.id, session: t.cards, n, d: t.decisions[n - 1], editing: false, refused: '', unasked: '', sending: null, waits: {}}
  c.field = el('textarea', {id: 'want', rows: 2, dir: 'auto', ariaLabel: 'How you want it'})
  c.editor = el('textarea', {id: 'editor', rows: 3, dir: 'auto', ariaLabel: 'What will be sent'})
  c.edit = el('div', {className: 'way on'}, el('span', {className: 'label amber'}, 'What will be sent'), c.editor, el('div', {className: 'row'},
    el('button', {className: 'key', id: 'save-want', onclick: () => decide(c, 'change', c.editor.value)}, 'Save'), el('button', {className: 'key', id: 'cancel-want', onclick: () => edit(c, false)}, 'Cancel')))
  // These parts stay, so that what has the focus or is being pressed isn't drawn again every second.
  c.head = el('h2', {className: 'label'})
  c.said = el('div')
  c.list = el('ol')
  c.note = el('div')
  c.foot = el('div')
  c.ask = el('button', {className: 'key', id: 'ask', onclick: () => askSession(c)}, 'Ask the session')
  c.row = el('div', {className: 'row'}, c.ask, el('button', {className: 'key', id: 'own', onclick: () => own(c)}, 'Do it like this'))
  c.talk = el('div', {className: 'talk body stack'}, c.head, c.said, c.field, c.note, c.row, c.foot)
  c.top = el('div', {className: 'card stack'})
  c.article = el('article', {className: 'panel'})
  return c
}

const way = (tone, name, ...inside) => el('div', {className: `way ${tone}`}, el('span', {className: `label ${{on: 'amber', is: 'blue'}[tone] || ''}`}, name), inside)
const soft = (...text) => el('p', {className: 'small soft'}, text)

// A question that isn't answered yet. It is made once, or pressing "Stop" could miss.
/** @param {Task} t @param {Question} q */
function waitsFor(c, t, q) {
  const w = c.waits[q.place ?? 'new'] ??= (() => {
    const clock = el('span')
    return {clock, line: el('li', {}, el('span', {className: 'waits'}, icon('spin', 'spin'), clock), el('p', {className: 'small soft'}, 'You can go on to the next card. The answer is marked at the side. ',
      q.place === undefined ? null : el('button', {className: 'link', id: `stop-${q.place}`, onclick: () => stopAsking(c, q.place)}, 'Stop')))}
  })()
  const inFront = !q.began && everyone().some(o => o.began && waits(o) && o !== q), from = q.began - q.at > 15 ? q.began : q.at  // it may have waited for another one
  const text = inFront ? 'Waits for the question before it' : `${first(t) ? 'Reading the session' : 'Answering'}, ${Math.max(0, Math.round(Date.now() / 1000 - from))} s`
  if (w.clock.textContent !== text) w.clock.textContent = text
  return w.line
}

// Whether the next question reads the whole session again: Claude keeps it for an hour, and a follow-up needs a new copy.
/** @param {Task} t */
function first(t) {
  const last = Math.max(0, ...talks(t.cards).map(q => q.answered || 0)) * 1000
  return Date.now() - last > 36e5 || t.came?.at > last
}

// What was said about this decision: the questions, and what a follow-up couldn't change.
/** @param {Mark} m @param {Task} t */
function thread(c, m, t, locked) {
  const you = text => el('li', {}, el('b', {}, 'You'), el('span', {className: 'text', dir: 'auto'}, text)), it = (...inside) => el('li', {}, el('b', {}, 'The session'), inside)
  const again = c.sending?.again, all = (m.thread || []).map(q => q.place === again ? {...q, failed: '', began: 0, at: c.sending.at} : q)
  if (c.sending && again === undefined) all.push(c.sending)
  const lines = all.map(q => [q.at * 1000, [you(q.q), waits(q) ? waitsFor(c, t, q) : q.failed ? el('li', {}, el('p', {className: 'red text'}, q.failed), locked || t.forgotten ? null : el('button', {className: 'link', id: `again-${q.place}`, onclick: () => askSession(c, q.place)}, 'Ask again'))
    : it(el('span', {className: 'text', dir: 'auto'}, q.a), q.change ? el('div', {className: 'way sug'}, el('span', {className: 'label'}, 'It suggests'), el('span', {className: 'text', dir: 'auto'}, q.change),
      locked || m.mark === 'change' && m.want === q.change ? null : el('p', {className: 'row'}, el('button', {className: 'key', id: `suggested-${q.place}`, onclick: () => decide(c, 'change', q.change, true)}, 'Do what it suggests'))) : null)]])
  if (c.d.tried) lines.push([Date.parse(c.d.tried.at) || 0, [you(c.d.tried.want), it(`Not changed. ${c.d.tried.why}`)]])
  return lines.sort((a, b) => +a[0] - +b[0]).flatMap(l => l[1])
}

// The thread, and the field under it while something can be said.
/** @param {Mark} m @param {Task} t */
function talk(c, m, t, locked) {
  const asks = !locked && !t.forgotten, said = thread(c, m, t, locked)
  if (locked && !said.length) return null
  put(c.list, said)
  put(c.said, said.length ? c.list : null)
  c.head.textContent = locked ? 'What was said' : asks ? 'Ask, or say how you want it' : 'Say how you want it'
  c.field.hidden = c.row.hidden = locked
  c.ask.hidden = !asks
  c.ask.ariaDisabled = c.sending ? 'true' : null
  c.field.placeholder = asks ? 'Such as: what if two people edit it at once?' : 'Such as: only show it to the owner'
  c.field.ariaLabel = asks ? 'Your question, or how you want it' : 'How you want it'
  put(c.note, c.unasked ? el('p', {className: 'small red', role: 'alert'}, c.unasked) : null)
  put(c.foot, locked ? null : t.forgotten ? soft('You can\u2019t ask about this any more. Claude Code deleted the session, as it does after 30 days unless you set another time. You can still say how you want it, and queue that as a new task.') : [
    t.hindered?.kind !== 'branch' && answers(m).at(-1)?.blind ? soft('Its worktree and its branch are gone. The session still knows what it did, but can only look at the files in your checkout.') : null,
    t.hindered?.kind === 'branch' ? soft('Its branch is gone, here and on GitHub. The session still knows what it did, but can\u2019t look at the PR\u2019s files.') : null,
    first(t) && !waiting(c.session) && !c.sending ? soft(`The first question reads the whole session again${t.reading ? `, about $${t.reading.toFixed(2)} at API prices` : ''}. More within an hour cost a few cents.`) : null])
  return c.talk
}

/** @param {Mark} m @param {Task} t */
function answer(c, m, t) {  // what else it could be, or what will be
  const d = c.d
  if (m.mark === 'task') return way('is', 'In a new task', el('p', {className: 'text', dir: 'auto'}, m.want), el('p', {className: 'small'}, link('new-task', taskAt(m.task.id), {className: 'link'}, m.task.name)))
  if (m.mark === 'change' && held(t)) return way('on', t.sent.conflict ? 'What you want' : 'What was sent', el('p', {className: 'text', dir: 'auto'}, m.want))
  if (m.mark === 'change') return c.editing ? c.edit : way('on', 'What will be sent', el('p', {className: 'text', dir: 'auto'}, m.want), el('p', {className: 'row'},
    el('button', {className: 'link', id: 'edit-want', onclick: () => edit(c, true)}, 'Edit'), el('button', {className: 'link', id: 'undo', onclick: () => decide(c, 'open')}, 'Undo')))
  if (d.was) return way('is', 'It was', el('p', {}, d.was))
  if (d.other_way) return way('', 'The other way', el('p', {}, d.other_way), soft(d.if_you_disagree))
  return way('', 'If you disagree', el('p', {}, d.if_you_disagree), soft(`This report doesn\u2019t say what else it could be. Write how you want it${t.forgotten || held(t) ? '' : ', or ask'}.`))
}

/** @param {Mark} m @param {Task} t */
function buttons(c, m, t) {
  if (m.mark === 'task') return soft(m.task.done ? 'That task is done.' : 'The new task makes this change. To change your mind, edit or remove that task.')
  if (held(t) && t.sent.conflict) return soft('Its session was asked to resolve the conflicts of the PR, so this can only be read until that is done.')
  if (held(t)) return soft(running().some(r => r.id === t.id) ? 'Your changes are being made now, so this can only be read. It can be marked and asked about again after that.' : 'Your changes are sent, so this can only be read. Take them back to change your mind.')
  const kept = m.mark === 'kept', change = m.mark === 'change'
  return el('div', {className: 'row'}, el('button', {className: `key ${kept ? 'on' : ''}`, id: 'keep', ariaPressed: String(kept), onclick: () => keep(c, t)}, icon('passed'), kept ? 'Kept' : 'Keep it'),
    c.d.other_way ? el('button', {className: `key ${change ? 'on change' : ''}`, id: 'other', ariaPressed: String(change), onclick: () => change ? decide(c, 'open') : decide(c, 'change', c.d.other_way)}, icon('edit'), change ? 'To change' : c.d.was ? 'Put it back' : 'Do it the other way') : null)
}

// What both screens need: the finished task, or the screen that says why there is none.
function chosen(id) {
  const t = finished(id), crumbs = [['Queue', '#queue'], [t?.name || 'A task', taskAt(id)], ['Decisions', decisionsAt(id)]], other = main => ({other: {trail: crumbs, main, side: []}})
  if (t?.cards) return marks ? {t, crumbs, lines: [decisionsAt(id), ...t.decisions.map((_, i) => decisionsAt(id, i + 1)), decisionsAt(id)]} : other(reading('Decisions', 'Reading what you said of them\u2026'))
  if (!t && (checking() || !nights && !trouble)) return other(reading('Decisions', 'Reading the queue\u2026'))
  return other(wrong(t ? 'Only a finished task that reported decisions has cards for them.' : 'That task isn\u2019t here any more, or isn\u2019t finished.', t ? link('back', taskAt(id), {className: 'key'}, 'See the task') : null))
}

/** @param {Task} t */
const fresh = (t, n) => t.decisions[n - 1].new && markOf(t.cards, n).mark === 'open'
/** @param {Task} t */
function news(t, n) {  // what stands beside a decision at the side
  const m = markOf(t.cards, n)
  if (cards[`${t.cards}/${n}`]?.sending || m.thread?.some(waits)) return el('span', {className: 'small soft'}, 'Asking')
  return answers(m).some(q => !q.seen) ? el('span', {className: 'small blue'}, 'Answer') : fresh(t, n) ? el('span', {className: 'small blue'}, 'New') : null
}

/** @param {Task} t @param {number} [at] */
function list(t, at) {
  const change = those(t, 'change').length, current = on => on ? 'true' : null
  return [panel('', el('div', {className: 'head'}, el('h2', {}, 'Decisions'), el('span', {className: 'soft push'}, `${those(t, ...OPEN).length} open`)), el('ul', {className: 'lines'},
    t.decisions.map((d, i) => {
      const [word, tone, what] = MARKS[markOf(t.cards, i + 1).mark]
      return el('li', {}, link(`side-d-${i + 1}`, decisionsAt(t.id, i + 1), {className: 'line', 'aria-current': current(i + 1 === at)}, el('span', {className: `mark ${tone}`}, icon(what), el('span', {className: 'sr'}, word)), el('span', {className: 'grow one-line'}, d.what), news(t, i + 1)))
    }),
    el('li', {}, link('side-changes', decisionsAt(t.id), {className: 'line', 'aria-current': current(!at)}, el('span', {className: 'grow'}, el('b', {}, 'What you want changed')), el('span', {className: `count ${change ? 'amber' : 'soft'}`}, change), icon('go')))))]
}

export function cardScreen(id, number) {
  const {t, crumbs, lines, other} = chosen(id)
  if (other) return other
  const n = /^[1-9]\d*$/.test(number) ? +number : 0, d = t.decisions[n - 1], side = list(t, n)
  if (!d) return {trail: [...crumbs, ['Not found', here]], side, main: wrong(`There is no decision ${number}.`)}
  const c = cards[`${t.cards}/${n}`] ??= make(t, n), m = markOf(t.cards, n), [word, tone] = MARKS[m.mark], locked = m.mark === 'task' || held(t)
  c.d = d  // a follow-up may have changed it
  saw(c, m)
  put(c.top, el('div', {className: 'row'}, el('span', {className: 'mono small'}, `Decision ${n} of ${t.decisions.length}`), chip(word, tone), fresh(t, n) ? chip('New', 'blue') : null, d.size ? el('span', {className: 'small soft'}, `a ${d.size} change`) : null),
    title(d.what), d.why ? el('p', {className: 'why'}, d.why) : null, answer(c, m, t), buttons(c, m, t), c.refused ? el('p', {className: 'small red', role: 'alert'}, c.refused) : null)
  put(c.article, c.top, talk(c, m, t, locked),
    el('div', {className: 'ends'}, link('previous', lines[n - 1], {className: 'key'}, icon('back'), 'Previous'), link('next', lines[n + 1], {className: 'key'}, 'Next', icon('go'))))
  return {trail: [...crumbs, [`Decision ${n}`, here]], side, lines: {all: lines, at: n}, main: [
    el('nav', {className: 'strip', ariaLabel: 'All decisions'}, t.decisions.map((x, i) => {
      const {mark} = markOf(t.cards, i + 1)
      return link(`strip-${i + 1}`, lines[i + 1], {title: x.what, 'aria-current': i + 1 === n ? 'true' : null}, el('i', {className: mark}), el('span', {className: 'sr'}, `Decision ${i + 1}: ${MARKS[mark][0]}`))
    })), c.article]}
}

/** @param {Task} t */
const change = (t, c) => el('li', {}, el('span', {className: 'mono small soft'}, c.n), el('span', {className: 'grow'}, el('b', {className: 'text', dir: 'auto'}, c.want), el('span', {className: 'under small soft'}, `Instead of: ${c.d.what}`),
  answers(c).length ? el('span', {className: 'under small soft'}, answers(c).length > 1 ? 'With your questions and their answers' : 'With your question and its answer') : null),
  link(`change-${c.n}`, decisionsAt(t.id, c.n), {className: 'link', ariaLabel: `Open decision ${c.n}`}, 'Open'))
/** @param {Task} t */
const changes = (t, name, tone, list, ...foot) => panel('', el('div', {className: 'head'}, el('h2', {}, name), el('span', {className: `count ${tone}`}, list.length)),
  el('ul', {className: 'lines send'}, list.map(c => change(t, c))), el('div', {className: 'body stack'}, foot))

const sending = new Set()  // the tasks whose changes are being sent, until the queue shows them

/** @param {Task} t */
async function send(t, now) {
  if (sending.has(t.id)) return
  const list = those(t, 'change'), asked = Object.fromEntries(list.map(c => [c.n, c.want]))
  if (now && !ask(question(t, `Make ${several(list.length, 'change')} to`, 'It goes on in the session that made this, which uses your Claude usage.'))) return
  sending.add(t.id)
  if (now) starting.set(t.id, t)
  delete unsent[t.id]
  draw()
  const problem = await post('/send', {task: t.id, session: t.cards, asked, now})
  if (problem) unsent[t.id] = problem
  else say(now ? `Your changes are being made now${alongside(t.id)}.` : 'Queued. They go before new tasks.')
  await changed()  // until then its buttons would look as if they can be pressed again
  sending.delete(t.id)
  starting.delete(t.id)
  draw()
}
const unsent = {}  // why the changes of a task weren't sent

// What the owner can do with changes that aren't sent.
/** @param {Task} t */
function sendParts(t) {
  const busy = sending.has(t.id), list = running(), away = 'once autopilot may start a task', cost = t.reading ? ` It reads the session again, about $${t.reading.toFixed(2)} at API prices, and then does the work.` : ' It reads the session again, and then does the work.'
  const off = busy || t.hindered
  return [unsent[t.id] ? el('p', {className: 'small red', role: 'alert'}, unsent[t.id]) : null, el('div', {className: 'row'},
    el('button', {className: 'act', id: 'send-now', ariaDisabled: off ? 'true' : null, onclick: () => off ? null : send(t, true)}, icon(busy ? 'spin' : 'run', busy ? 'spin' : ''), busy ? 'Sending\u2026' : undone(t) ? 'Try again' : 'Make them now'),
    el('button', {className: 'key', id: 'send-queue', ariaDisabled: busy ? 'true' : null, onclick: () => send(t, false)}, 'Queue them'), undone(t) ? sentButtons.back(t) : null, refusal(t.id)),
  t.hindered ? el('p', {className: 'small amber'}, `${t.hindered.text}.`) : null,
  waiting(t.cards) ? soft('This stops a question that isn\u2019t answered yet.') : null,
  soft(list.length ? `${beside(t, 'You can make these changes')} Queued, they go after ${running().length > 1 ? 'the running tasks' : `\u201c${running()[0].name}\u201d`}, ${away}.` : `Queued, they go before new tasks, ${away}.`, cost)]
}

// When changes that wait are made, or the conflicts solved.
/** @param {Task} t */
function starts(t) {
  const it = t?.sent.conflict, now = it ? 'Resolve them now' : 'Make them now', [they, wait, go, start] = it ? ['It', 'waits', 'goes', 'starts'] : ['They', 'wait', 'go', 'start']
  if (!program?.on) return `${they} ${wait} until you press \u201c${now}\u201d: autopilot isn\u2019t set up to start tasks by itself.`
  if (!program.auto) return `Autopilot is switched off, so ${they.toLowerCase()} ${wait} until you switch it on or press \u201c${now}\u201d.`
  if (running().length) return `${they} ${go} once ${running().length > 1 ? 'the running tasks have' : `\u201c${running()[0].name}\u201d has`} ended, before new tasks.`
  return countdown() ? `${they} ${start} ${countdown()}, before new tasks.` : `${they} ${go} before new tasks.${program.kind === 'waiting' ? ` ${program.text}.` : ''}`
}

// Changes that wait, are being made or are paused, and the same for solving conflicts: what is said of them, and their buttons.
/** @param {Task} t */
export function sentParts(t) {
  const q = queue, run = running().find(r => r.id === t.id), paused = q.paused.find(p => p.id === t.id), it = t.sent.conflict
  if (run) return {state: run.pausing ? 'Pausing' : 'Running', name: it ? 'Its conflicts are being resolved' : 'Your changes are being made', text: `Started at ${clock(run.from)}, ${since(run.from)} ago. The same session${t.pr ? ', in the same PR' : ''}.`, tools: [pauseButton(run), refusal(t.id)],
    foot: nextTo(t).length ? ['Runs next to ', nextTo(t), `.${goOn(t)}`] : ''}
  if (t.hindered) return {state: 'Waiting', name: it ? 'Its conflicts wait' : 'Your changes wait', text: anew(t) ? it ? `${t.hindered.text}. Take it back.${['merged', 'closed'].includes(t.hindered.kind) ? '' : ' Then queue a task that links this PR.'}` : place(t)[0] : `${t.hindered.text}. Then ${it ? 'it goes on by itself' : 'they go on by themselves'}.`,
    tools: [anew(t) && !it ? link('queue-changes', changesAt(t.id), {className: 'act'}, 'Queue as a new task') : null, sentButtons.back(t), refusal(t.id)]}
  const back = sentButtons.back(t), now = sentButtons.now(t, paused ? 'Run now' : it ? 'Resolve them now' : 'Make them now')
  if (paused) return {state: 'Paused', name: it ? 'Resolving its conflicts is paused' : 'Your changes are paused', text: `${paused.note}. ${it ? 'It goes' : 'They go'} on ${paused.by_owner ? 'when you press \u201cRun now\u201d' : it ? 'by itself' : 'by themselves'}, in the same session.`, tools: [now, back, refusal(t.id)],
    foot: it ? 'What it has pushed already stays in the PR.' : t.pr ? 'Taking them back keeps your words. What it has pushed already stays in the PR.' : 'Taking them back keeps your words. What it has committed already stays.'}
  const waiting = q.waiting.find(p => p.id === t.id)
  return {state: 'Next', name: it ? 'Its conflicts go next' : 'Your changes go next', text: waiting ? `${waiting.note}.` : starts(t), tools: [now, back, refusal(t.id)], foot: t.pr ? 'Until then the PR can\u2019t be merged here.' : ''}
}

// The same while the next step is offered: what goes into that, and in a group also the rest.
/** @param {Task} t */
function beforeNext(t, steps, left, still) {
  const goes = goesOn(t), into = left.filter(goes), rest = left.filter(c => !goes(c)), sent = those(t, 'task'), next = itsNext(t, steps), at = headId(steps[0]), waits = steps.flatMap(s => s.waits.map(w => w.id))
  const news = [...new Set(sent.map(c => c.task.id))].map(id => sent.filter(c => c.task.id === id))
  const on = link('go-on', taskAt(t.id), {className: 'act', onclick: e => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) go(taskAt(t.id), at) }}, `Go on to ${next}`)
  const says = t.group ? rest.length ? 'Those to research or a spec go into what comes next. The rest needs a task of its own.' : 'These go into what comes next.'
    : steps[0].from === 'spec' ? 'These go into its build, which also puts them in the spec.' : 'These go into its spec. The research stays as it is.'
  return [el('div', {className: 'stack'}, title(left.length ? 'What you want changed' : sent.length ? `Your changes are in ${news.length === 1 ? 'a new task' : 'new tasks'}` : 'Nothing to change'),
    undone(t) && left.length ? el('p', {}, failed(t)) : null,
    left.length ? el('p', {className: 'soft'}, says) : sent.length ? null : el('p', {className: 'soft'}, still || 'You have been through all decisions.'), mergedNote(t.id)),
  into.length ? changes(t, t.group ? 'For what comes next' : 'Changes', 'amber', into, still ? soft(still) : null,
    el('div', {className: 'row'}, on, link('own-task', changesAt(t.id, t.group && 'next'), {className: 'link'}, 'Queue them as a task of their own')),
    soft(t.group ? 'Nothing is queued before you press the button there.' : `Nothing is queued before you press \u201c${steps[0].type === 'build' ? 'Build' : 'Spec'} this\u201d there.`)) : el('div', {className: 'row'}, on),
  rest.length ? changes(t, 'The rest', 'amber', rest, !into.length && still ? soft(still) : null, el('div', {className: 'row'}, link('queue-changes', changesAt(t.id, 'rest'), {className: 'act'}, 'Queue as a new task')), soft('You can read and change the task before you add it.')) : null,
  news.map(list => {
    const {id, name, done} = list[0].task, waited = waits.includes(id) ? ` ${t.group ? 'What comes next' : `The ${steps[0].type}`} waits until it is merged.` : ''
    return changes(t, `In ${name}`, 'blue', list, left.length || !still ? null : soft(still), el('div', {className: 'row'}, link(`open-${id}`, taskAt(id), {className: 'key'}, 'Open the task')), soft(`That task ${done ? 'is done' : 'isn\u2019t done yet'}.${waited}`))
  })]
}

// What you see after the last card.
export function changesScreen(id) {
  const {t, crumbs, lines, other} = chosen(id)
  if (other) return other
  const left = those(t, 'change'), open = those(t, ...OPEN).length, sent = those(t, 'task'), became = queue?.became?.[id]
  const still = open ? `${several(open, 'decision')} ${open === 1 ? 'is still open. It stays as it is.' : 'are still open. They stay as they are.'}` : ''
  const screen = (...main) => ({trail: crumbs, side: list(t), lines: {all: lines, at: lines.length - 1}, main})
  if (held(t)) {
    const s = sentParts(t)
    if (t.sent.conflict) return screen(el('div', {className: 'stack'}, title(s.name), el('p', {className: 'soft'}, s.text), el('div', {className: 'row'}, s.tools, prLink(t, 'key')), s.foot ? soft(s.foot) : null,
      left.length ? soft(`${several(left.length, 'change')} of yours ${left.length === 1 ? 'isn\u2019t' : 'aren\u2019t'} sent yet. You can send ${left.length === 1 ? 'it' : 'them'} after this.`) : null))
    return screen(el('div', {className: 'stack'}, s.state === 'Next' ? null : el('div', {className: 'row'}, chip(s.state, s.state === 'Running' ? 'green' : 'soft')), title(s.name), el('p', {className: 'soft'}, s.text)),
      changes(t, 'Changes', 'amber', left, el('div', {className: 'row'}, s.tools), s.foot ? soft(s.foot) : null))
  }
  if (offered(t).length) return screen(...beforeNext(t, offered(t), left, still))
  if (!left.length && !sent.length) return screen(el('div', {className: 'stack'}, title('Nothing to change'), el('p', {className: 'soft'}, still || (t.decisions.length === 1 ? 'You kept its one decision.' : those(t, 'changed').length ? 'You have been through all decisions.' : `You kept all ${t.decisions.length} decisions.`)), mergedNote(id)),
    t.kind === 'Review' && t.pr ? panel('alert body stack', mergeParts(t, prLink(t, 'key')), t.hint ? soft(t.hint) : null) : t.pr ? el('div', {className: 'row'}, prLink(t, 'key')) : null)
  const news = [...new Set(sent.map(c => c.task.id))].map(id => sent.filter(c => c.task.id === id))
  return screen(
    el('div', {className: 'stack'}, title(left.length ? undone(t) ? 'Your changes were not made' : 'What you want changed' : `Your changes are in ${news.length === 1 ? 'a new task' : 'new tasks'}`), undone(t) && left.length ? el('p', {}, failed(t), ' The report you read is from before.') : null,
      left.length ? el('p', {className: 'soft'}, canSend(t) ? `All of it goes to the session that made this, which adds it to the same ${t.pr ? 'PR' : 'branch'}.` : place(t)[0]) : null),
    left.length ? changes(t, 'Changes', 'amber', left, still ? soft(still) : null,
      canSend(t) ? sendParts(t) : [el('div', {className: 'row'}, link('queue-changes', changesAt(id), {className: 'act'}, 'Queue as a new task')), soft('You can read and change the task before you add it.')]) : null,
    news.map(list => changes(t, `In ${list[0].task.name}`, 'blue', list, left.length || !still ? null : soft(still), el('div', {className: 'row'}, link(`open-${list[0].task.id}`, taskAt(list[0].task.id), {className: 'key'}, 'Open the task')),
      soft(list[0].task.done ? 'That task is done.' : became === 'open' && t.pr ? 'If you merge the PR before that task is done, the page asks first.' : 'That task isn\u2019t done yet.'))))
}
