// The "Merge" button of a task whose PR waits for review, and what became of it. Or "Resolve conflicts", if it has any.
import {ask, decisionsAt, here, taskAt} from './address.js'
import {changed, load, program, queue, running} from './data.js'
import {notMade} from './decisions.js'
import {itsNext} from './onward.js'
import {draw} from './deck.js'
import {$, el, icon, post, say, upper} from './dom.js'
import {find} from './side.js'
import {alongside, beside, byHand, question, refusal, starting} from './task.js'
import {unfoldedHere} from './unfold.js'
/** @import {Merged, Pr, Task} from './server.js' */

const AGAIN = 50000  // the page draws itself every minute, and then reads the PR again
const HOW = {squash: 'It is squashed into one commit on GitHub.', merge: 'It gets a merge commit on GitHub.', rebase: 'Its commits are put on top of main on GitHub.'}
const prs = {}, reading = new Set(), merging = new Set()  // {task: what GitHub said of its PR, and when}
const seen = {}  // the commit it was at when the screen opened: a later one is not what the owner looked at
const seenIn = {}  // the same of each PR in the stack of a task
const refused = {}, merged = {}  // why it wasn't merged, and [colour, text, its name] for one that just was

const own = id => here === taskAt(id) || here === decisionsAt(id), drawn = id => !!$(`stack-${id}`)  // whether the head of the stack that ends with it is on the screen
const shown = id => own(id) || unfoldedHere(id) || drawn(id)  // whether its button is

export function forgetPrs(leaving) {
  for (const key of Object.keys(seenIn)) if (leaving || !drawn(key.split(' ')[0])) delete seenIn[key]
  for (const kept of [prs, seen, refused, leaving ? merged : {}]) for (const id of Object.keys(kept)) if (leaving || !drawn(id)) delete kept[id]
}

async function read(id) {
  if (reading.has(id)) return
  reading.add(id)
  let said
  try {
    const r = await fetch(`/pr?task=${encodeURIComponent(id)}`)
    said = r.ok ? await r.json() : null
  } catch {}
  reading.delete(id)
  const finished = said?.stack?.finished
  if (finished) {  // a merge that went on without this page
    say(finished)
    load()
  }
  prs[id] = {at: Date.now(), ...said || {can: false, again: true, tone: 'amber', text: 'The PR can\u2019t be read now.'}}
  if (said?.can && (seen[id] ??= said.head) !== said.head) prs[id] = {at: Date.now(), can: false, again: true, tone: 'amber', text: 'Something was pushed to it since you opened this. Look at it again first.'}
  const pushed = said?.stack?.prs.filter(p => p.head && p.state !== 'merged').find(p => (seenIn[`${id} ${p.task}`] ??= p.head) !== p.head)
  if (pushed) prs[id].stack = {...said.stack, can: [], again: true, says: {tone: 'amber', text: `Something was pushed to ${pushed.name} since you opened this. Look at it again first.`}}
  if (shown(id)) draw()
}
// It is looked at anew.
function forget(id) {
  delete prs[id]
  delete seen[id]
  for (const key of Object.keys(seenIn)) if (key.startsWith(`${id} `)) delete seenIn[key]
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

// Of the PRs in the stack of this task: what is known of them, null if they can't be read, and undefined as long as nobody knows.
const known = id => {
  if (!merging.has(id) && (!prs[id] || Date.now() - prs[id].at > AGAIN)) read(id)
  return prs[id] && (prs[id].stack || null)
}
export const stackOf = id => known(id)
const names = list => list.flatMap((x, i) => [i ? i < list.length - 1 ? ', ' : ' and ' : '', x]).join('')
const both = new Set()  // the tasks whose PRs are being merged together

// The open ones of this stack up to this task, if they can be merged now.
function upTo(stack, id) {
  const open = stack.prs.filter(p => p.state !== 'merged'), n = open.findIndex(p => p.task === id) + 1
  return stack.can.includes(id) ? open.slice(0, n) : []
}
function label(stack, list) {
  const n = list.length, all = stack.prs.filter(p => p.state !== 'merged').length
  return stack.stopped && n === all ? n > 1 ? `Try the other ${n} again` : `Try ${list[0].name} again` : n === 1 ? `Merge ${list[0].name}` : n === all ? `Merge all ${n}` : `Merge these ${n}`
}
// What the owner is asked first: everything that is asked for one PR, for each.
function asks(stack, list) {
  const many = list.length > 1, tasks = list.map(p => ({p, t: find(p.task)?.t}))
  const each = tasks.flatMap(({p, t}) => [t?.kind === 'Review' ? notMade(t) : '', t?.misfit ? `${t.misfit} Look at that before you merge.` : '', t && approves(t) ? 'Merging it means that you approve it.' : ''].filter(Boolean).map(x => many ? `${p.name}: ${x}` : x))
  const how = !many ? HOW[stack.how] : {squash: 'Each is squashed into its own commit on main.', merge: 'Each gets a merge commit on GitHub.', rebase: 'The commits of each are put on top of main on GitHub.'}[stack.how]
  return [many ? `Merge these ${list.length} PRs into main, in this order?` : `Merge \u201c${list[0].name}\u201d (#${list[0].number}) into main?`,
    many ? list.map((p, i) => `${i + 1}. ${p.name} (#${p.number}). ${p.text}`).join('\n') : list[0].text, each.join('\n'), stack.way?.text,
    `${how} Then main is pulled in your ${tasks[0].t?.repo || ''} checkout.`.replace('  ', ' ')].filter(Boolean).join('\n\n')
}

// Merges this task's PR with the open ones below it. `at` is the task that the page read the stack for.
async function mergeStack(at, id) {
  const stack = prs[at]?.stack, list = stack ? upTo(stack, id) : []
  if (!list.length || stack.prs.some(p => both.has(p.task)) || !ask(asks(stack, list))) return
  const all = stack.prs.map(p => p.task)
  for (const task of all) both.add(task)
  merging.add(at)
  delete refused[at]
  draw()
  /** @type {Merged} */
  let made = null
  const problem = await post('/merge-stack', {task: id, heads: Object.fromEntries(list.map(p => [p.task, p.head])), failed: Object.fromEntries(list.map(p => [p.task, p.failed])), how: stack.how}, said => { made = JSON.parse(said) })
  for (const task of all) {
    both.delete(task)
    forget(task)  // drawing them reads the PRs again
  }
  merging.delete(at)
  const open = shown(at)
  if (problem) {
    if (open) refused[at] = problem
    else say(problem)
  } else {
    const gone = made.merged.map(task => find(task)?.t).filter(t => t?.kind)
    if (made.left || made.merged.includes(at)) merged[at] = [made.left || made.rest.length ? 'amber' : 'green', made.text, names(list.slice(0, made.merged.length).map(p => p.name))]
    say(made.text)
    // Shown as merged at once: reading the queue again takes seconds.
    queue.needs = queue.needs.filter(n => !made.merged.includes(n.task))
    for (const t of gone) {
      if (queue.became) queue.became[t.id] = 'merged'
      queue.recent.unshift(/** @type {any} */ ({...t, built: t.text, how: 'merged', at: Date.now()}))
    }
  }
  changed()
  draw()
}

// The button that merges up to this task, and what it says while that goes on. `at` is the task that the page read the stack for.
function stackButton(at, id, className = 'act') {
  const stack = prs[at]?.stack, list = stack ? upTo(stack, id) : []
  return list.length ? el('button', {className, id: `merge-${at}-${id}`, onclick: () => mergeStack(at, id)}, label(stack, list)) : null
}
const busyButton = id => el('button', {className: 'act', id: `merge-${id}`, ariaDisabled: 'true'}, icon('spin', 'spin'), 'Merging\u2026')
const checkAgain = id => el('button', {className: 'key', id: `check-${id}`, onclick: () => { forget(id); draw() }}, 'Check again')

// Over the rows of a stack: how many there are, and on the queue also how they are and the button.
/** @param {Task[]} list @param {boolean} merges */
export function stackHead(list, merges) {
  const top = list.at(-1).id, busy = list.some(t => both.has(t.id)), stack = merges && !busy ? known(top) : null, can = stack?.can.filter(id => list.some(t => t.id === id)) || []
  const says = !merges ? ['soft', 'They are merged in this order.'] : busy ? ['soft', 'GitHub merges them in order. Then main is pulled.'] : stack ? [stack.says?.tone, stack.says?.text] : prs[top] ? ['amber', 'The PRs can\u2019t be read now.'] : ['soft', 'Checking the PRs\u2026']
  return el('div', {className: 'stack-head', id: merges ? `stack-${top}` : null}, el('div', {className: 'grow'}, el('div', {className: 'name'}, icon('stacked'), el('b', {}, `${list.length} stacked PRs`)),
    line('red', refused[top] === says[1] ? '' : refused[top], 'alert'), line(says[0], says[1])),
  !merges ? null : busy ? busyButton(top) : can.length ? stackButton(top, can.at(-1)) : prs[top] && (!stack || stack.again) ? checkAgain(top) : null)
}

// The same on the task itself, or in its row.
/** @param {Task} t */
function stackParts(t, pr, links) {
  const stack = pr.stack, at = stack.prs.findIndex(p => p.task === t.id), me = stack.prs[at], list = upTo(stack, t.id), last = stack.can.at(-1)
  const all = list.length && last !== t.id && stack.can.length === stack.prs.filter(p => p.state !== 'merged').length, lowest = stack.prs.find(p => p.state !== 'merged')
  const note = list.length > 1 ? `This also merges what it is built on: ${names(list.slice(0, -1).map(p => p.name))}.` : !list.length && me?.state === 'ready' && !stack.pending && !stack.again && lowest !== me ? `${lowest.name} has to be merged first.` : ''
  const said = pr.auto && pr.auto !== 'ci' && !pr.why  // why it can't be merged now, by byItself()
  return [byItself(pr), el('div', {className: 'row'}, stackButton(t.id, t.id), all ? stackButton(t.id, last, 'key') : null, stack.again || !list.length && !stack.pending ? checkAgain(t.id) : null, notByItself(t, pr), links), refusal(t.id),
    line('red', refused[t.id] === stack.says?.text ? '' : refused[t.id], 'alert'), line('', note), me?.text && !said ? line(me.state === 'ready' || me.state === 'stopped' ? me.tone : 'amber', me.text) : null,
    stack.says && !(me?.text && stack.says.text.includes(me.text.slice(1))) ? line(stack.says.tone, stack.says.text) : null, stack.way && list.length === 1 ? line(stack.way.tone, stack.way.text) : null, ...typeLines(t)]
}

const line = (colour, text, role) => text ? el('p', {className: `small ${colour}`, role}, text) : null

// What the result's type has to say before a merge. Only a merge approves research or a spec.
/** @param {Task} t */
const then = t => { const next = (t.next || []).filter(s => s.state === 'open'); return next.length ? ` After that you can queue ${itsNext(t, next)} here.` : '' }
/** @param {Task} t */
const approves = t => [t, ...(t.sections || []).filter(s => s.word === 'Done' || s.word === 'Partly done')].some(x => x.type === 'research' || x.type === 'spec')
/** @param {Task} t */
export const typeLines = t => t.kind !== 'Review' ? [] : [line('amber', t.misfit ? `${t.misfit} Look at that before you merge.` : ''),
  line('soft', approves(t) ? `Merging it means that you approve it.${then(t)}` : '')]

// What one that merges by itself waits for. Why it can't be merged now stands here, and not under the button too.
/** @param {Pr} pr */
const byItself = pr => pr.why ? el('p', {}, el('b', {className: 'amber'}, 'Doesn\u2019t merge by itself, and waits for you: '), pr.why) : pr.auto === 'failed' ? el('p', {}, el('b', {className: 'amber'}, 'Didn\u2019t merge by itself: '), pr.text)
  : pr.auto === 'now' ? el('p', {}, el('b', {className: 'amber'}, 'Doesn\u2019t merge by itself now: '), pr.text || 'It goes into another PR.')
    : pr.auto ? el('p', {}, program?.auto ? 'Merges by itself once CI passes.' : 'It would merge by itself, but autopilot is switched off.') : null
/** @param {Task} t @param {Pr} pr */
const notByItself = (t, pr) => pr?.auto ? byHand(t, () => { delete prs[t.id]?.auto; draw() }) : null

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
  const pr = prs[t.id], busy = merging.has(t.id) || both.has(t.id)
  if (!busy && (!pr || Date.now() - pr.at > AGAIN)) read(t.id)
  if (pr?.conflict && !busy) return [byItself(pr), ...solveParts(t, pr.auto && !pr.why ? {...pr, text: ''} : pr, [notByItself(t, pr), links]), refusal(t.id), ...typeLines(t)]
  if (pr?.stack?.prs.length && !busy) return stackParts(t, pr, links)
  return [pr && !busy ? byItself(pr) : null, el('div', {className: 'row'},
    busy || pr?.can ? el('button', {className: 'act', id: `merge-${t.id}`, ariaDisabled: busy ? 'true' : null, onclick: () => merge(t)}, busy ? 'Merging\u2026' : 'Merge')
      : pr?.again ? el('button', {className: 'key', id: `check-${t.id}`, onclick: () => { delete prs[t.id]; delete seen[t.id]; draw() }}, 'Check again') : null, busy ? null : notByItself(t, pr), links),
  line('red', refused[t.id], 'alert'), refusal(t.id),
  busy ? line('soft', 'Merging it, then pulling main.') : pr ? [pr.auto && pr.auto !== 'ci' && !pr.why ? null : line(pr.tone, pr.text), pr.way ? line(pr.way.tone, pr.way.text) : null] : line('soft', 'Checking the PR\u2026'), ...typeLines(t)]
}
// The ones merged from the overview whose main was not pulled: their rows are gone from there.
export const notPulled = () => here === '#' ? Object.values(merged).filter(m => m[0] === 'amber').map(([, text, name]) => `${name}: ${text}`) : []
/** @param {Task} t */
export const mergedNote = t => merged[t.id] ? line(merged[t.id][0], merged[t.id][1], 'status') : line('amber', t.not_pulled ? `Merged by itself, but main was not pulled: ${t.not_pulled}` : '')
// What became of a task that is over.
/** @param {Task} t */
export const became = t => t.by_itself ? 'Merged by itself' : upper(t.how)
