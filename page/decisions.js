// The decisions of a finished task: a card for each, and what the owner wants changed.
import {changesAt, decisionsAt, go, here, taskAt} from './address.js'
import {checking, load, marked, marks, nights, queue, trouble} from './data.js'
import {draw} from './deck.js'
import {chip, el, icon, link, panel, post, put, reading, say, several, title, wrong} from './dom.js'
import {mergedNote, mergeParts} from './merge.js'
import {prLink} from './report.js'
import {rows, tiles} from './side.js'

const MARKS = {kept: ['Kept', 'green', 'passed'], change: ['To change', 'amber', 'edit'], task: ['In a new task', 'blue', 'go'], open: ['Open', 'soft', 'undecided']}
const markOf = (session, n) => marks?.[session]?.[n] || {mark: 'open'}
// The decisions with one of these marks, each with its number.
const those = (t, ...which) => t.decisions.map((d, i) => ({d, n: i + 1, ...markOf(t.cards, i + 1)})).filter(x => which.includes(x.mark))

// The finished task: from the queue, or from a night when it is long gone there.
function finished(id) {
  const {needs, done} = queue ? rows(queue) : {needs: [], done: []}, ran = () => (nights || []).flatMap(n => n.tasks).find(t => t.task === id && t.cards)
  return [...needs, ...done].find(t => t.id === id) || ran() && {...ran(), id}
}

// How far the owner is with them, and where to go on.
export function progress(t) {
  if (!marks) return null
  const counts = Object.keys(MARKS).map(k => [those(t, k).length, k]).filter(c => c[0]), [next] = those(t, 'open')
  return {text: counts.map(([n, k]) => `${n} ${MARKS[k][0].toLowerCase()}`).join(', '), to: decisionsAt(t.id ?? t.task, next?.n),
    label: !next ? 'Look at them' : counts.length > 1 ? 'Go on' : 'Go through them'}
}

// What to ask before this PR is merged: another task may have worked on it too, and has decisions of its own.
export function notMade(t) {
  if (!marks) return 'What you said of its decisions can\u2019t be read now. Merge anyway?'
  const all = queue.needs.filter(n => n.cards && n.pr?.toLowerCase() === t.pr.toLowerCase()), left = all.reduce((sum, n) => sum + those(n, 'change').length, 0)
  const waits = all.flatMap(n => those(n, 'task')).filter(c => !c.task.done), names = [...new Set(waits.map(c => `\u201c${c.task.name}\u201d`))]
  return [left ? `${several(left, 'change')} ${left === 1 ? 'isn\u2019t' : 'aren\u2019t'} sent. Merge without ${left === 1 ? 'it' : 'them'}?` : '',
    waits.length ? `${several(waits.length, 'change')} ${waits.length === 1 ? 'is' : 'are'} in ${names.join(' and ')}, which ${names.length === 1 ? 'isn\u2019t' : 'aren\u2019t'} done. Merge without ${waits.length === 1 ? 'it' : 'them'}?` : ''].filter(Boolean).join('\n')
}

// Where the changes can still go: what the overview says of it, and how the new task begins.
function place(t) {
  const became = queue?.became?.[t.id]
  if (!became) return ['Checking GitHub\u2026', '']
  if (t.pr) return {merged: ['The PR is merged, so these need a PR of their own.', 'This PR is merged. Make these changes in a new PR.'],
    closed: ['The PR was closed without a merge. A new task can start from its branch, and open a new PR.', 'This PR was closed. Start from its branch, make these changes, and open a new PR.'],
    open: ['A new task makes these changes in the same PR.', 'Make these changes in this PR, on its own branch.']}[became]
  return became === 'open' && t.branch ? ['A new task makes these changes on the same branch.', `Make these changes on the branch ${t.branch}, which has no PR.`]
    : ['A new task makes these changes.', became === 'merged' ? 'The work this is about is merged. Make these changes on top of it.' : 'Make these changes.']
}

// What the form of a new task is filled in with, or nothing if there is nothing to change.
export function filled(id) {
  const t = finished(id), list = t?.cards ? those(t, 'change') : []
  return list.length ? {repo: t.repo, name: `${t.name.slice(0, 42).trim()} changes`, sources: t.pr || '',
    task: `${place(t)[1]} They are about decisions its worker made.\n\n${list.map((c, i) => `${i + 1}. ${c.d.what}\n   I want: ${c.want}`).join('\n\n')}`,
    changes: {task: id, session: t.cards, asked: Object.fromEntries(list.map(c => [c.n, c.want]))}} : null
}

const cards = {}  // each is made once, and keeps what is typed in it until that is sent
export const typedWords = () => Object.values(cards).some(c => {
  const {mark, want} = markOf(c.session, c.n)  // in a new task it can't be sent any more, and what was only put back is no news
  return mark !== 'task' && c.field.value.trim() && c.field.value !== c.back || mark === 'change' && c.editing && c.editor.value !== want
})
export function forgetRefused() { for (const c of Object.values(cards)) c.refused = '' }
let busy = false

// Returns whether it was done.
async function decide(c, mark, want = '') {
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
  if (mark !== 'change' && before.want && before.want !== c.d.other_way && !c.field.value) c.field.value = c.back = before.want  // their own words aren't lost
  marked(c.session, now)
  return true
}

async function keep(c, t) {
  const kept = markOf(c.session, c.n).mark === 'kept', at = here
  if (!await decide(c, kept ? 'open' : 'kept') || kept || here !== at) return
  const open = those(t, 'open'), next = open.find(x => x.n > c.n) || open[0]
  go(decisionsAt(c.id, next?.n), next ? 'keep' : 'title')
}

async function own(c) {
  const words = c.field.value
  if (!words.trim()) return c.field.focus()
  if (await decide(c, 'change', words) && c.field.value === words) c.field.value = ''
}

function edit(c, on) {
  c.editing = on
  c.editor.value = markOf(c.session, c.n).want
  draw();
  (on ? c.editor : document.getElementById('edit-want'))?.focus()
}

function make(t, n) {
  const c = {id: t.id, session: t.cards, n, d: t.decisions[n - 1], editing: false, refused: ''}
  c.field = el('textarea', {id: 'want', rows: 2, dir: 'auto', ariaLabel: 'How you want it', placeholder: 'Such as: only show it to the owner'})
  c.editor = el('textarea', {id: 'editor', rows: 3, dir: 'auto', ariaLabel: 'What will be sent'})
  c.edit = el('div', {className: 'way on'}, el('span', {className: 'label amber'}, 'What will be sent'), c.editor, el('div', {className: 'row'},
    el('button', {className: 'key', id: 'save-want', onclick: () => decide(c, 'change', c.editor.value)}, 'Save'), el('button', {className: 'key', id: 'cancel-want', onclick: () => edit(c, false)}, 'Cancel')))
  c.talk = el('div', {className: 'talk body stack'}, el('h2', {className: 'label'}, 'Say how you want it'), c.field,
    el('div', {className: 'row'}, el('button', {className: 'key', id: 'own', onclick: () => own(c)}, 'Do it like this')))
  c.top = el('div', {className: 'card stack'})
  c.article = el('article', {className: 'panel wide'})
  return c
}

const way = (tone, name, ...inside) => el('div', {className: `way ${tone}`}, el('span', {className: `label ${{on: 'amber', is: 'blue'}[tone] || ''}`}, name), inside)
const soft = (...text) => el('p', {className: 'small soft'}, text)

function answer(c, m) {  // what else it could be, or what will be
  const d = c.d
  if (m.mark === 'task') return way('is', 'In a new task', el('p', {className: 'text', dir: 'auto'}, m.want), el('p', {className: 'small'}, link('new-task', taskAt(m.task.id), {className: 'link'}, m.task.name)))
  if (m.mark === 'change') return c.editing ? c.edit : way('on', 'What will be sent', el('p', {className: 'text', dir: 'auto'}, m.want), el('p', {className: 'row'},
    el('button', {className: 'link', id: 'edit-want', onclick: () => edit(c, true)}, 'Edit'), el('button', {className: 'link', id: 'undo', onclick: () => decide(c, 'open')}, 'Undo')))
  if (d.other_way) return way('', 'The other way', el('p', {}, d.other_way), soft(d.if_you_disagree))
  return way('', 'If you disagree', el('p', {}, d.if_you_disagree), soft('This report doesn\u2019t say what else it could be. Write how you want it.'))
}

function buttons(c, m, t) {
  if (m.mark === 'task') return soft(m.task.done ? 'That task is done.' : 'The new task makes this change. To change your mind, edit or remove that task.')
  const kept = m.mark === 'kept', change = m.mark === 'change'
  return el('div', {className: 'row'}, el('button', {className: `key ${kept ? 'on' : ''}`, id: 'keep', ariaPressed: String(kept), onclick: () => keep(c, t)}, icon('passed'), kept ? 'Kept' : 'Keep it'),
    c.d.other_way ? el('button', {className: `key ${change ? 'on change' : ''}`, id: 'other', ariaPressed: String(change), onclick: () => change ? decide(c, 'open') : decide(c, 'change', c.d.other_way)}, icon('edit'), change ? 'To change' : 'Do it the other way') : null)
}

// What both screens need: the finished task, or the screen that says why there is none.
function chosen(id) {
  const t = finished(id), crumbs = [['Queue', '#queue'], [t?.name || 'A task', taskAt(id)], ['Decisions', decisionsAt(id)]], other = main => ({other: {trail: crumbs, main, side: [tiles()]}})
  if (t?.cards) return marks ? {t, crumbs, lines: [decisionsAt(id), ...t.decisions.map((_, i) => decisionsAt(id, i + 1)), decisionsAt(id)]} : other(reading('Decisions', 'Reading what you said of them\u2026'))
  if (!t && (checking() || !nights && !trouble)) return other(reading('Decisions', 'Checking GitHub\u2026'))
  return other(wrong(t ? 'Only a finished task that reported decisions has cards for them.' : 'That task isn\u2019t here any more, or isn\u2019t finished.', t ? link('back', taskAt(id), {className: 'key'}, 'See the task') : null))
}

function list(t, at) {
  const change = those(t, 'change').length, current = on => on ? 'true' : null
  return [panel('', el('div', {className: 'head'}, el('h2', {}, 'Decisions'), el('span', {className: 'small soft'}, `${those(t, 'open').length} open`)), el('ul', {className: 'lines'},
    t.decisions.map((d, i) => {
      const [word, tone, what] = MARKS[markOf(t.cards, i + 1).mark]
      return el('li', {}, link(`side-d-${i + 1}`, decisionsAt(t.id, i + 1), {className: 'line', 'aria-current': current(i + 1 === at)}, el('span', {className: `mark ${tone}`}, icon(what), el('span', {className: 'sr'}, word)), el('span', {className: 'grow one-line'}, d.what)))
    }),
    el('li', {}, link('side-changes', decisionsAt(t.id), {className: 'line', 'aria-current': current(!at)}, el('span', {className: 'grow'}, el('b', {}, 'What you want changed')), el('span', {className: `count ${change ? 'amber' : 'soft'}`}, change), icon('go')))))]
}

export function cardScreen(id, number) {
  const {t, crumbs, lines, other} = chosen(id)
  if (other) return other
  const n = /^[1-9]\d*$/.test(number) ? +number : 0, d = t.decisions[n - 1], side = list(t, n)
  if (!d) return {trail: [...crumbs, ['Not found', here]], side, main: wrong(`There is no decision ${number}.`)}
  const c = cards[`${t.cards}/${n}`] ??= make(t, n), m = markOf(t.cards, n), [word, tone] = MARKS[m.mark]
  put(c.top, el('div', {className: 'row'}, el('span', {className: 'mono small'}, `Decision ${n} of ${t.decisions.length}`), chip(word, tone), d.size ? el('span', {className: 'small soft'}, `a ${d.size} change`) : null),
    title(d.what), d.why ? el('p', {className: 'why'}, d.why) : null, answer(c, m), buttons(c, m, t), c.refused ? el('p', {className: 'small red', role: 'alert'}, c.refused) : null)
  put(c.article, c.top, m.mark === 'task' ? null : c.talk,
    el('div', {className: 'ends'}, link('previous', lines[n - 1], {className: 'key'}, icon('back'), 'Previous'), link('next', lines[n + 1], {className: 'key'}, 'Next', icon('go'))))
  return {trail: [...crumbs, [`Decision ${n}`, here]], side, lines: {all: lines, at: n}, main: [
    el('nav', {className: 'wide strip', ariaLabel: 'All decisions'}, t.decisions.map((x, i) => {
      const {mark} = markOf(t.cards, i + 1)
      return link(`strip-${i + 1}`, lines[i + 1], {title: x.what, 'aria-current': i + 1 === n ? 'true' : null}, el('i', {className: mark}), el('span', {className: 'sr'}, `Decision ${i + 1}: ${MARKS[mark][0]}`))
    })), c.article]}
}

const change = (t, c) => el('li', {}, el('span', {className: 'mono small soft'}, c.n), el('span', {className: 'grow'}, el('b', {className: 'text', dir: 'auto'}, c.want), el('span', {className: 'under small soft'}, `Instead of: ${c.d.what}`)),
  link(`change-${c.n}`, decisionsAt(t.id, c.n), {className: 'link', ariaLabel: `Open decision ${c.n}`}, 'Open'))
const changes = (t, name, tone, list, ...foot) => panel('wide', el('div', {className: 'head'}, el('h2', {}, name), el('span', {className: `count ${tone}`}, list.length)),
  el('ul', {className: 'lines send'}, list.map(c => change(t, c))), el('div', {className: 'body stack'}, foot))

// What you see after the last card.
export function changesScreen(id) {
  const {t, crumbs, lines, other} = chosen(id)
  if (other) return other
  const left = those(t, 'change'), open = those(t, 'open').length, sent = those(t, 'task'), became = queue?.became?.[id]
  const still = open ? `${several(open, 'decision')} ${open === 1 ? 'is still open. It stays as it is.' : 'are still open. They stay as they are.'}` : ''
  const screen = (...main) => ({trail: crumbs, side: list(t), lines: {all: lines, at: lines.length - 1}, main})
  if (!left.length && !sent.length) return screen(el('div', {className: 'wide stack'}, title('Nothing to change'), el('p', {className: 'soft'}, still || (t.decisions.length === 1 ? 'You kept its one decision.' : `You kept all ${t.decisions.length} decisions.`)), mergedNote(id)),
    t.kind === 'Review' && t.pr ? panel('alert wide body stack', mergeParts(t, prLink(t, 'key')), t.hint ? soft(t.hint) : null) : t.pr ? el('div', {className: 'wide row'}, prLink(t, 'key')) : null)
  const news = [...new Set(sent.map(c => c.task.id))].map(id => sent.filter(c => c.task.id === id))
  return screen(
    el('div', {className: 'wide stack'}, title(left.length ? 'What you want changed' : `Your changes are in ${news.length === 1 ? 'a new task' : 'new tasks'}`), left.length ? el('p', {className: 'soft'}, place(t)[0]) : null),
    left.length ? changes(t, 'Changes', 'amber', left, still ? soft(still) : null, el('div', {className: 'row'}, link('queue-changes', changesAt(id), {className: 'act'}, 'Queue as a new task')), soft('You can read and change the task before you add it.')) : null,
    news.map(list => changes(t, `In ${list[0].task.name}`, 'blue', list, left.length || !still ? null : soft(still), el('div', {className: 'row'}, link(`open-${list[0].task.id}`, taskAt(list[0].task.id), {className: 'key'}, 'Open the task')),
      soft(list[0].task.done ? 'That task is done.' : became === 'open' && t.pr ? 'If you merge the PR before that task is done, the page asks first.' : 'That task isn\u2019t done yet.'))))
}
