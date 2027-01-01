// The "Merge" button of a task whose PR waits for review, and what became of it. Or "Resolve conflicts", if it has any.
import {ask, decisionsAt, here, taskAt} from './address.js'
import {changed, program, queue, running} from './data.js'
import {notMade} from './decisions.js'
import {itsNext} from './onward.js'
import {draw} from './deck.js'
import {el, icon, post, say, upper} from './dom.js'
import {act, alongside, beside, question, refusal, starting} from './task.js'
import {unfoldedHere} from './unfold.js'
/** @import {Pr, Task} from './server.js' */

const AGAIN = 50000  // the page draws itself every minute, and then reads the PR again
const HOW = {squash: 'It is squashed into one commit on GitHub.', merge: 'It gets a merge commit on GitHub.', rebase: 'Its commits are put on top of main on GitHub.'}
const prs = {}, reading = new Set(), merging = new Set()  // {task: what GitHub said of its PR, and when}
const seen = {}  // the commit it was at when the screen opened: a later one is not what the owner looked at
const refused = {}, merged = {}  // why it wasn't merged, and [colour, text, its name] for one that just was

const own = id => here === taskAt(id) || here === decisionsAt(id), shown = id => own(id) || unfoldedHere(id)  // whether its button is on the screen

export function forgetPrs(leaving) { for (const kept of [prs, seen, refused, leaving ? merged : {}]) for (const id of Object.keys(kept)) delete kept[id] }

async function read(id) {
  if (reading.has(id)) return
  reading.add(id)
  let said
  try {
    const r = await fetch(`/pr?task=${encodeURIComponent(id)}`)
    said = r.ok ? await r.json() : null
  } catch {}
  reading.delete(id)
  prs[id] = {at: Date.now(), ...said || {can: false, again: true, tone: 'amber', text: 'The PR can\u2019t be read now.'}}
  if (said?.can && (seen[id] ??= said.head) !== said.head) prs[id] = {at: Date.now(), can: false, again: true, tone: 'amber', text: 'Something was pushed to it since you opened this. Look at it again first.'}
  if (shown(id)) draw()
}

/** @param {Task} t */
async function merge(t) {
  const pr = prs[t.id]
  if (!pr?.can || merging.has(t.id)) return
  const first = notMade(t)
  if (!ask(`${first && `${first}\n\n`}Merge \u201c${t.name}\u201d (#${pr.number}) into main?\n\n${pr.text}\n\n${pr.way ? `${pr.way.text}\n\n` : ''}${HOW[pr.how]} Then main is pulled in your ${t.repo} checkout.`)) return
  merging.add(t.id)
  delete refused[t.id]
  draw()
  let left = ''
  const problem = await post('/merge', {task: t.id, head: pr.head, failed: pr.failed, how: pr.how}, said => { left = said })
  merging.delete(t.id)
  const open = shown(t.id)
  if (problem) {
    if (open) refused[t.id] = problem
    else say(`${t.name}: ${problem}`)
    delete prs[t.id]  // drawing it reads the PR again
    delete seen[t.id]
    changed()
    return draw()
  }
  const text = left ? `Merged, but main was not pulled: ${left}` : 'Merged, and main is up to date in your checkout.'
  if (open || left && here === '#') merged[t.id] = [left ? 'amber' : 'green', text, t.name]
  say(own(t.id) ? left ? '' : text : `${t.name}: ${text}`)  // an unfolded row goes to another group, or out of sight
  // Shown as merged at once: reading the queue again takes seconds.
  if (queue.needs.some(n => n.task === t.id)) {
    queue.needs = queue.needs.filter(n => n.task !== t.id)
    if (queue.became) queue.became[t.id] = 'merged'  // the server from before an update doesn't say it
    queue.recent.unshift(/** @type {any} */ ({...t, built: t.text, how: 'merged', at: Date.now()}))
  }
  changed()
  draw()
}

const line = (colour, text, role) => text ? el('p', {className: `small ${colour}`, role}, text) : null

// What the result's type has to say before a merge. Only a merge approves research or a spec.
/** @param {Task} t */
const then = t => { const next = (t.next || []).filter(s => s.state === 'open'); return next.length ? ` After that you can queue ${itsNext(t, next)} here.` : '' }
/** @param {Task} t */
export const typeLines = t => t.kind !== 'Review' ? [] : [line('amber', t.misfit ? `${t.misfit} Look at that before you merge.` : ''),
  line('soft', [t, ...(t.sections || []).filter(s => s.word === 'Done' || s.word === 'Partly done')].some(x => x.type === 'research' || x.type === 'spec') ? `Merging it means that you approve it.${then(t)}` : '')]

// What one that merges by itself waits for. Why it can't be merged now stands here, and not under the button too.
/** @param {Pr} pr */
const byItself = pr => pr.auto === 'failed' ? el('p', {}, el('b', {className: 'amber'}, 'Didn\u2019t merge by itself: '), pr.text)
  : pr.auto === 'now' ? el('p', {}, el('b', {className: 'amber'}, 'Doesn\u2019t merge by itself now: '), pr.text || 'It goes into another PR.')
    : pr.auto ? el('p', {}, program?.auto ? 'Merges by itself once CI passes.' : 'It would merge by itself, but autopilot is switched off.') : null
/** @param {Task} t @param {Pr} pr */
const notByItself = (t, pr) => pr?.auto ? el('button', {className: 'key', id: `dont-${t.id}`, onclick: async () => {
  if (await act('/dont-merge', t.id)) delete prs[t.id]?.auto
  draw()
}}, 'Don\u2019t merge by itself') : null

const solving = new Set()  // the tasks whose conflicts are being sent to their sessions, until the queue shows them
const words = {}  // {task: what the owner typed about a conflict that was left to them}
export const typedAnswers = () => Object.values(words).some(w => w.trim())

/** @param {Task} t */
async function solve(t, now) {
  if (solving.has(t.id) || now && !ask(question(t, 'Resolve the conflicts of', 'It goes on in the session that made this PR, which uses your Claude usage.'))) return
  solving.add(t.id)
  if (now) starting.set(t.id, t)
  delete refused[t.id]
  draw()
  const said = words[t.id] ?? t.answer ?? '', problem = await post('/solve', {task: t.id, session: t.session, words: said, now})
  delete prs[t.id]  // either way it is different by now
  delete seen[t.id]
  if (!problem) {
    delete words[t.id]
    say(now ? `Its session is resolving the conflicts now${alongside(t.id)}.` : 'Queued. It goes before new tasks.')
  } else if (shown(t.id)) refused[t.id] = problem
  else say(`${t.name}: ${problem}`)
  await changed()  // until then its buttons would look as if they can be pressed again
  solving.delete(t.id)
  starting.delete(t.id)
  draw()
}

// What can be done about the conflicts of a PR: its session solves them, or a new task if that can't go on.
/** @param {Task} t @param {Pr} pr */
function solveParts(t, pr, links) {
  const list = running(), busy = solving.has(t.id), why = t.hindered, off = busy || why
  if (why && why.kind !== 'switch') return [el('div', {className: 'row'}, links), line('red', refused[t.id], 'alert'), line('amber', `${pr.text} ${why.text}. Queue a task that links this PR to resolve it.`.trim())]
  const field = t.conflicts?.some(c => c.yours) ? el('textarea', {id: 'answer', rows: 2, dir: 'auto', ariaLabel: 'Which way you want it', value: words[t.id] ?? t.answer ?? '', oninput: e => { words[t.id] = e.currentTarget.value }}) : null
  return [field ? el('div', {className: 'stack'}, el('span', {className: 'label amber'}, 'Which way do you want it?'), field) : null,
    el('div', {className: 'row'}, el('button', {className: 'act', id: `solve-${t.id}`, ariaDisabled: off ? 'true' : null, onclick: () => off ? null : solve(t, true)}, icon(busy ? 'spin' : 'run', busy ? 'spin' : ''), busy ? 'Sending\u2026' : 'Resolve conflicts'),
      el('button', {className: 'key', id: `queue-${t.id}`, ariaDisabled: busy ? 'true' : null, onclick: () => solve(t, false)}, 'Queue it'), links),
    line('red', refused[t.id], 'alert'), line('amber', pr.text), why ? line('amber', `${why.text}.`) : null,
    line('soft', `The session that made this PR resolves that, and adds a merge commit to it. First it reads the whole session again${t.reading ? `, about $${t.reading.toFixed(2)} at API prices` : ''}.`),
    list.length ? line('soft', `${why ? '' : beside(t, 'You can resolve these conflicts')} Queued, this goes after ${list.length > 1 ? 'the running tasks' : `\u201c${list[0].name}\u201d`}, once autopilot may start a task.`.trim()) : null]
}

// The buttons, and under them what GitHub says of the PR.
/** @param {Task} t */
export function mergeParts(t, ...links) {
  const pr = prs[t.id], busy = merging.has(t.id)
  if (!busy && (!pr || Date.now() - pr.at > AGAIN)) read(t.id)
  if (pr?.conflict && !busy) return [byItself(pr), ...solveParts(t, pr.auto ? {...pr, text: ''} : pr, [notByItself(t, pr), links]), refusal(t.id), ...typeLines(t)]
  return [pr && !busy ? byItself(pr) : null, el('div', {className: 'row'},
    busy || pr?.can ? el('button', {className: 'act', id: `merge-${t.id}`, ariaDisabled: busy ? 'true' : null, onclick: () => merge(t)}, busy ? 'Merging\u2026' : 'Merge')
      : pr?.again ? el('button', {className: 'key', id: `check-${t.id}`, onclick: () => { delete prs[t.id]; delete seen[t.id]; draw() }}, 'Check again') : null, busy ? null : notByItself(t, pr), links),
  line('red', refused[t.id], 'alert'), refusal(t.id),
  busy ? line('soft', 'Merging it, then pulling main.') : pr ? [pr.auto === 'failed' || pr.auto === 'now' ? null : line(pr.tone, pr.text), pr.way ? line(pr.way.tone, pr.way.text) : null] : line('soft', 'Checking the PR\u2026'), ...typeLines(t)]
}
// The ones merged from the overview whose main was not pulled: their rows are gone from there.
export const notPulled = () => here === '#' ? Object.values(merged).filter(m => m[0] === 'amber').map(([, text, name]) => `${name}: ${text}`) : []
/** @param {Task} t */
export const mergedNote = t => merged[t.id] ? line(merged[t.id][0], merged[t.id][1], 'status') : line('amber', t.not_pulled ? `Merged by itself, but main was not pulled: ${t.not_pulled}` : '')
// What became of a task that is over.
/** @param {Task} t */
export const became = t => t.by_itself ? 'Merged by itself' : upper(t.how)
