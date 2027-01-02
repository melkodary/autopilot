// What the buttons do: each sends one change, says what came of it and reads the queue again.
import {forgetPr, changed, load, inTurn, ownPrId, prNow, programNow, queueNow, readLive, running, settingsNow, showPr, showQueue, usageNow} from './queries'
import {post} from './client'
import type {Adopted, Done, Merged, Need, OpenSession, OwnPr, Queue, Run, Sent, Stack, StackPr, Step, Task} from './server'
import {asText, mine, notMade} from '../parts/decisions'
import {activity, amend, canUndo, log, pauseAsked, pausedSince, type Line, type Undo} from '../lib/activity'
import {approves, picked} from '../parts/steps'
import {$, ask, decisionsAt, go, here, taskAt} from '../lib/place'
import {say} from '../lib/say'
import {listed, several} from '../lib/text'
import {doing, drafts, forgetTold, unfold} from '../state'
import {find, member, membersOf, sentFirst, type NeedRow} from '../tasks'

const DONE: Record<string, string> = {'/remove': 'Removed from the queue.', '/retry': 'It runs again when it’s next.',
  '/stop': 'It is being stopped, and then waits for you. Its work is kept.', '/take-back': 'Taken back. Your words are still there.', '/leave': 'It is under “Recently done” now.', '/ungroup': 'Broken up. Its tasks are back in line.', '/put-away': 'Put away. The session and its PRs stay as they are.'}

const unfoldedHere = (id: string) => !!$(`front-${id}`)
/** Whether its button is on the screen: on the task itself, in its unfolded row, or in the head of the stack that ends with it. */
const shown = (id: string) => here() === taskAt(id) || here() === decisionsAt(id) || unfoldedHere(id) || !!$(`stack-${id}`)

/** What a task is called, while the queue still has it. */
export function nameOf(id: string) {
  const q = queueNow()
  return find(q, id)?.t.name ?? member(q, id)?.m.name ?? q?.sent[id]?.name ?? q?.adopted.find(a => a.id === id)?.name ?? id
}

/** A line of the activity for something that was refused. */
export const refusal = (path: string, task: string, name: string, at: number, why: string, on?: boolean) => { log({path, task, name, at, on, text: '', refused: why}) }

/** Says it, and keeps a line of it in the activity. With `undo` both offer that. */
export function did(line: Omit<Line, 'id'>) {
  const id = log(line)
  say(line.text, line.undo ? () => void undoLine(id) : undefined)
}

const taking = new Set<string>()
/** Takes back what a line says was done, if it can still be. */
export async function undoLine(id: string) {
  const line = activity.get('lines').find(l => l.id === id), q = queueNow()
  if (!line?.undo || taking.has(id) || !canUndo(line, activity.get('lines'), q)) return
  const undo = line.undo, at = Date.now(), now = membersOf(find(q, line.task)?.t)?.map(m => m.id)
  taking.add(id)
  doing.put('busy', id, true)
  const also = undo.also && !pausedSince(line, activity.get('lines')) ? undo.also : undefined  // a later press has the say on the pause
  let problem = undo.members && now && [...now].sort().join() !== [...undo.members].sort().join() ? 'The group has changed since, so it is left as it is.' : ''
  if (!problem) ({problem} = await inTurn(() => post(undo.path, undo.body)))
  const taken = !problem
  if (taken && also) ({problem} = await post(also.path, also.body))
  taking.delete(id)
  doing.put('busy', id)
  // Refused or not, it isn't offered again, or Z would stay on this line.
  amend(id, {undo: undefined, ...taken && (line.path === '/tell' || line.path === '/pause') ? {over: 'taken back'} : {}})
  const typed = line.session && drafts.get('notes')[line.session]
  if (taken && undo.words && line.session) drafts.put('notes', line.session, typed?.trim() ? `${undo.words}\n${typed}` : undo.words)
  if (problem) {
    refusal('/undone', line.task, line.name, at, problem)
    say(problem)
  } else did({path: '/undone', task: line.task, name: line.name, at, text: undo.done})
  if (line.session) void readLive(line.session)
  void changed()
}

const PAUSES = (on?: boolean) => on ? 'It pauses at its next step, and waits for you.' : 'You took the pause back.'
const MERGES = (on?: boolean) => on ? 'It will merge by itself.' : 'It will wait for you to merge it.'
/** What takes back a pause, a switch or a removal. `said` is what the server answered. */
function undoOf(path: string, id: string, name: string, on: boolean | undefined, said: string): Undo | undefined {
  if (path === '/pause') return {path, body: {task: id, on: !on}, done: PAUSES(!on)}
  if (path === '/merge-by-itself') return {path, body: {task: id, on: !on}, done: MERGES(!on)}
  // Nothing of a task with sent changes was removed, so the answer names no file.
  if (path === '/remove' && said.endsWith('.toml')) return {path: '/restore', body: {file: said}, done: `${name} is back in the queue`}
}

/** Returns whether it was done. `said` is what to say then, if not the usual. */
export async function act(path: string, id: string, on?: boolean, said?: string) {
  if (doing.get('busy')[id]) return false
  doing.put('busy', id, true)
  doing.put('refused', id)
  const name = nameOf(id), at = Date.now()
  const {problem, said: answer} = await post(path, {task: id, on})
  doing.put('busy', id)
  if (problem) {
    if (path !== '/open') refusal(path, id, name, at, problem, on)
    doing.put('refused', id, problem)
    say(here() === taskAt(id) || unfoldedHere(id) ? '' : problem)  // else nothing here says it
  } else if (path !== '/open') {
    if (path === '/retry' || path === '/remove') forgetTold(id)
    const q = queueNow(), next = alongside(id)
    const text = said || (path === '/pause' ? PAUSES(on) : path === '/merge-by-itself' ? MERGES(on)
      : path === '/run' ? `It ${next ? 'runs' : 'is running'} now${next}.`
        : path === '/take-back' && (q?.sent[id] ?? q?.needs.find(n => n.task === id))?.sent?.conflict ? 'Taken back.' : DONE[path])
    did({path, task: id, name, at, on, text, undo: undoOf(path, id, name, on, answer)})
    const gone = path === '/remove' || path === '/put-away' || path === '/ungroup' && !said, read = changed(gone ? id : undefined)
    if (said || ['/run', '/take-back', '/leave'].includes(path)) {  // until then its button would look as if it can be pressed again
      if (said || path === '/take-back') doing.put('busy', id, true)
      await read
      doing.put('busy', id)
    }
    if (gone && here() === taskAt(id)) go('/queue')
  }
  return !problem
}

// A running task

export async function stopNow(t: Run) {
  if (await act('/stop', t.id)) void readLive(t.session)
}

/** Sends the note that is typed for it, or takes back the one that waits. Returns whether it was done. */
async function note(t: Run, path: string, sent: object, done: string) {
  if (doing.get('telling')[t.session]) return false
  doing.put('telling', t.session, true)
  doing.put('notTold', t.session)
  const at = Date.now(), line = {path, task: t.id, session: t.session, name: t.name, at}
  const asked = t.asked || pauseAsked(t, activity.get('lines'))  // a pause from before is not the note's to take back
  const {problem} = await post(path, {task: t.id, ...sent})
  if (problem) {
    refusal(path, t.id, t.name, at, problem)
    doing.put('notTold', t.session, problem)
  } else if (path === '/tell') {
    const {words, pause} = sent as {words: string, pause: boolean}
    did({...line, text: done, undo: {path: '/untell', body: {task: t.id}, done: 'Taken back. The note is not sent.', words, ...pause && !asked ? {also: {path: '/pause', body: {task: t.id, on: false}}} : {}}})
  } else {
    const told = activity.get('lines').findLast(l => l.path === '/tell' && l.session === t.session && !l.refused)
    if (told) amend(told.id, {undo: undefined, over: 'taken back'})
    did({...line, text: done})
  }
  await readLive(t.session)
  doing.put('telling', t.session)
  return !problem
}
export async function tell(t: Run, words: string, pause: boolean) {
  const done = await note(t, '/tell', {words, pause}, pause ? 'Sent. It pauses at its next step, and reads it when you run it again.' : 'Sent. It reads it before its next step.')
  if (done && drafts.get('notes')[t.session] === words) drafts.put('notes', t.session)
  if (done && pause) void changed()
  return done
}
export async function untell(t: Run, words: string) {
  const done = await note(t, '/untell', {}, 'Taken back. Your words are in the field again.'), typed = drafts.get('notes')[t.session]
  if (done) drafts.put('notes', t.session, typed?.trim() ? `${words}\n${typed}` : words)
  return done
}

// Starting one

// Those that run next to this one, or are about to.
const others = (id: string): Task[] => {
  const now = running(queueNow())
  return [...now, ...Object.values(doing.get('starting')).filter(t => !now.some(r => r.id === t.id))].filter(t => t.id !== id)
}
const quoted = (t: {name: string}) => `“${t.name}”`
const named = (list: Task[]) => list.length > 1 ? `${list.length} other tasks` : quoted(list[0])
export const alongside = (id: string) => others(id).length ? `, next to ${named(others(id))}` : ''
/** Which of them work in the same repo. */
const too = (t: {repo: string}, list: {name: string, repo: string}[]) => {
  const same = list.filter(o => o.repo === t.repo)
  return same.length ? `${listed(same.map(quoted))} ${same.length > 1 ? 'are' : 'is'} in ${t.repo} too.` : ''
}
/** What runs now, next to which this one can. */
export const beside = (t: {repo: string}, list: {name: string, repo: string}[], can = 'You can run this one') => !list.length ? ''
  : `${list.length > 1 ? `${list.length} other tasks run` : `${quoted(list[0])} runs`} now. ${can} next to ${list.length > 1 ? 'them' : 'it'}. ${too(t, list)}`.trim()

/** What is asked before a task starts. `what` is what it does, and `alone` what to know of it when nothing else runs. */
export function question(t: Task, what: string, alone = 'It starts a worker, which uses your Claude usage.') {
  const list = others(t.id), pause = settingsNow()?.find(s => s.key === 'limits.pause_at_5_hour_percent')?.value, usage = usageNow(), five = usage?.limits.find(l => l.key === 'five_hour')
  if (!list.length) return `${what} ${quoted(t)} now?\n\n${alone} You can pause it from this page.`
  return [`${what} ${quoted(t)} now, next to ${named(list)}?`,
    `That makes ${list.length + 1} tasks at once, so your Claude usage goes up faster.${five && pause ? ` The 5-hour limit ${usage?.live ? `is ${five.used}% used now` : `was ${five.used}% used at the last reading`}, and tasks pause at ${pause}%.` : ''}`,
    too(t, list) ? `${too(t, list)} They share ports and the simulator, and their PRs may conflict.` : 'They share this Mac’s ports and simulator.',
    'Nothing else starts by itself while any of them runs. You can pause each one from this page.'].join('\n\n')
}

export async function runNow(t: Task) {
  if (doing.get('starting')[t.id] || doing.get('busy')[t.id]) return
  if (!ask(question(t, t.sent?.conflict ? 'Resolve the conflicts of' : t.sent ? `Make ${several(t.sent.n, 'change')} to` : 'Run'))) return
  say('Starting it…')
  doing.put('starting', t.id, t)
  await act('/run', t.id)
  doing.put('starting', t.id)
}

// Going on after it failed, was partly done or asked something

/** What a task's session is told next, or a new one without a `session`. With `now` it starts at once. */
export async function resume(t: NeedRow, {session, words, now, said}: {session: string | null, words: string, now: boolean, said?: string}) {
  const id = t.id, same = !!session
  if (doing.get('busy')[id] || now && !ask(question(t, same ? 'Go on with' : 'Start', same ? 'It goes on in its session, which uses your Claude usage.' : undefined))) return false
  doing.put('busy', id, true)
  doing.put('refused', id)
  if (now) doing.put('starting', id, t)
  const at = Date.now(), {problem} = await post('/retry', {task: id, session, words}), late = !problem && now ? (await post('/run', {task: id})).problem : ''
  if (!problem) forgetTold(id)
  const why = late ? `${late} ${same ? 'It is queued, and goes on when it can.' : 'It is queued, and starts when it can.'}` : problem
  if (why) doing.put('refused', id, why)
  const done = said || (now ? `It ${same ? 'goes on' : 'is running'} now${alongside(id)}.` : same ? 'Queued. It goes on in its session when it’s next.' : 'Queued. It starts over when it’s next.')
  if (problem) refusal('/retry', id, t.name, at, problem)
  else log({path: '/retry', task: id, name: t.name, at, text: late ? why : done})
  say(why ? here() === taskAt(id) || unfoldedHere(id) ? '' : `${t.name}: ${why}` : done)
  await changed()  // until then its buttons would look as if they can be pressed again
  doing.put('busy', id)
  doing.put('starting', id)
  return !problem
}
/** How its session is told the owner's answer to its question. */
export const answered = (t: NeedRow, text: string) => `The owner answers your question${t.ask ? ` “${t.ask}”` : ''}: ${text.trim()}\nGo on with your task and report.`
export const answer = (t: NeedRow, text: string) => resume(t, {session: t.go_on!.session, words: answered(t, text), now: false, said: 'Answered. It goes on in its session when it’s next.'})

// The order

let moves = 0
/** `to` is its place among the other tasks that are ready. */
export function move(id: string, to: number) {
  const q = queueNow(), at = q?.tonight.findIndex(t => t.id === id) ?? -1
  if (!q || at < 0) return
  to = Math.max(to, sentFirst(q))
  if (at === to) return
  const line = [...q.tonight], [t] = line.splice(at, 1)
  line.splice(to, 0, t)
  const text = `${t.name} is now number ${to + 1}.`, before = q.tonight.filter(x => !x.changes).map(x => x.id)
  say(text)
  sendOrder('/order', now => ({...now, tonight: line}), {tasks: line.filter(x => !x.changes).map(x => x.id)}, {path: '/order', task: id, name: t.name, at: Date.now(), text,
    undo: {path: '/order', body: {tasks: before}, done: 'The order is as it was before.'}})
}

/** The same for a task in a group. */
export function arrange(group: string, id: string, to: number) {
  const q = queueNow(), t = find(q, group)?.t, list = Array.isArray(t?.group) ? [...t.group] : [], at = list.findIndex(m => m.id === id)
  if (at < 0 || at === to) return
  const [m] = list.splice(at, 1)
  list.splice(to, 0, m)
  const tasks = list.map(x => x.id), put = <T extends {id?: string, task?: string}>(all: T[]) => all.map(x => x.id === group || x.task === group ? {...x, group: list} : x)
  const text = `${m.name} is now number ${to + 1} of ${list.length}.`
  say(text)
  sendOrder('/arrange', now => ({...now, tonight: put(now.tonight), waiting: put(now.waiting), paused: put(now.paused), needs: put(now.needs)}), {task: group, tasks}, {path: '/arrange', task: id, name: m.name, at: Date.now(), text}, said => {
    const got: string[] = JSON.parse(said)
    if (got.join() !== tasks.join()) say(`What one of them runs after goes first, so the order is: ${got.map(x => list.find(m => m.id === x)?.name || x).join(', ')}.`)
  })
}

// Shown at once: working out the queue again takes seconds. What is being read still has the old order, so nothing comes of it.
function sendOrder(path: string, change: (q: Queue) => Queue, body: object, line: Omit<Line, 'id'>, done: (said: string) => void = () => {}) {
  const mine = ++moves
  const sent = inTurn(async () => {
    const {problem, said} = await post(path, body)
    if (problem) {
      refusal(path, line.task, line.name, line.at, problem)
      return say(problem)
    }
    // Only the newest one is said again, now with "Undo".
    if (mine === moves) {
      did(line)
      done(said)
    } else log(line)
  })
  void load()  // it waits for its turn, and what was asked for before is dropped
  showQueue(change)
  void sent
}

// Merging

const HOW = {squash: 'It is squashed into one commit on GitHub.', merge: 'It gets a merge commit on GitHub.', rebase: 'Its commits are put on top of main on GitHub.'}
const EACH = {squash: 'Each is squashed into its own commit on main.', merge: 'Each gets a merge commit on GitHub.', rebase: 'The commits of each are put on top of main on GitHub.'}

/** Shown as merged at once: reading the queue again takes seconds. */
const asMerged = (ids: string[]) => showQueue(q => {
  const gone = q.needs.filter(n => ids.includes(n.task))
  return {...q, needs: q.needs.filter(n => !ids.includes(n.task)), became: {...q.became, ...Object.fromEntries(gone.map(n => [n.task, 'merged']))},
    recent: [...gone.map(n => ({...n, id: n.task, built: n.text, how: 'merged', at: Date.now(), next: n.next ?? []}) as unknown as Done).reverse(), ...q.recent]}
})

export async function merge(t: Need & {id: string}) {
  const pr = prNow(t.id)
  if (!pr?.can || doing.get('merging')[t.id]) return
  const first = notMade(t, queueNow())
  if (!ask(`${first && `${first}\n\n`}Merge “${t.name}” (#${pr.number}) into main?\n\n${pr.text}\n\n${pr.way ? `${pr.way.text}\n\n` : ''}${HOW[pr.how!]} Then main is pulled in your ${t.repo} checkout.`)) return
  doing.put('merging', t.id, true)
  doing.put('notMerged', t.id)
  const at = Date.now(), {problem, said: left} = await post('/merge', {task: t.id, head: pr.head, failed: pr.failed, how: pr.how}), open = shown(t.id)
  if (problem) {
    refusal('/merge', t.id, t.name, at, problem)
    if (open) doing.put('notMerged', t.id, problem)
    else say(`${t.name}: ${problem}`)
    forgetPr(t.id)
    doing.put('merging', t.id)
    void changed()
    return
  }
  const text = left ? `Merged, but main was not pulled: ${left}` : 'Merged, and main is up to date in your checkout.'
  log({path: '/merge', task: t.id, name: t.name, at, text})
  if (open || left && here() === '/') doing.put('merged', t.id, [left ? 'amber' : 'green', text, t.name])
  say(here() === taskAt(t.id) || here() === decisionsAt(t.id) ? left ? '' : text : `${t.name}: ${text}`)  // an unfolded row goes to another group, or out of sight
  void changed()
  asMerged([t.id])
  doing.put('merging', t.id)
}

// The owner's own sessions

/** Makes a task of this session, and unfolds its row. */
export async function adopt(s: OpenSession) {
  const id = s.id!
  if (doing.get('busy')[id]) return
  doing.put('busy', id, true)
  doing.put('refused', id)
  const at = Date.now(), {problem, said: task} = await post('/adopt', {session: id})
  if (problem) {
    refusal('/adopt', '', s.name, at, problem)
    doing.put('busy', id)
    return doing.put('refused', id, problem)
  }
  did({path: '/adopt', task, name: s.name, at, text: 'Adopted. It is in the queue too, and the session goes on as it was.'})
  const focused = document.activeElement?.id === `adopt-${id}`
  unfold(task)
  await changed()
  doing.put('busy', id)
  requestAnimationFrame(() => { if (focused && [document.body, $('title')].includes(document.activeElement as HTMLElement)) $(`row-${task}`)?.focus() })  // its button is gone
}

/** Merges one PR of an adopted session. `working` is whether that is at work now. */
export async function mergeOwn(t: Adopted, {number, pr: link}: OwnPr, working: boolean) {
  const id = ownPrId(t.id, link), pr = prNow(id)
  if (!pr?.can || doing.get('merging')[id]) return
  if (!ask(`${working ? 'Its session is still working.\n\n' : ''}Merge PR ${number} of “${t.name}” into main?\n\n${pr.text}\n\n${HOW[pr.how!]} Then main is pulled in your ${t.repo} checkout.`)) return
  doing.put('merging', id, true)
  doing.put('notMerged', id)
  const at = Date.now(), {problem, said: left} = await post('/merge', {task: t.id, pr: link, head: pr.head, failed: pr.failed, how: pr.how}), open = here() === taskAt(t.id) || unfoldedHere(t.id)
  const text = problem || (left ? `Merged, but main was not pulled: ${left}` : 'Merged, and main is up to date in your checkout.')
  if (problem) refusal('/merge', t.id, t.name, at, problem)
  else log({path: '/merge', task: t.id, name: t.name, at, text})
  if (open && problem) doing.put('notMerged', id, problem)
  else if (open) doing.put('merged', id, [left ? 'amber' : 'green', text, t.name])
  say(open ? '' : `${t.name}: ${text}`)
  if (problem) forgetPr(id)
  void changed()
  // Shown as merged at once: reading the queue again takes seconds.
  if (!problem) showQueue(q => ({...q, adopted: q.adopted.map(a => a.id === t.id ? {...a, prs: a.prs.map(p => p.pr === link ? {...p, state: 'merged'} : p)} : a)}))
  doing.put('merging', id)
}

/** The open ones of this stack up to this task, if they can be merged now. */
export function upTo(stack: Stack, id: string) {
  const open = stack.prs.filter(p => p.state !== 'merged'), n = open.findIndex(p => p.task === id) + 1
  return stack.can.includes(id) ? open.slice(0, n) : []
}
// What the owner is asked first: everything that is asked for one PR, for each.
function asks(stack: Stack, list: StackPr[]) {
  const q = queueNow(), many = list.length > 1, tasks = list.map(p => ({p, t: find(q, p.task)?.t as Task | undefined}))
  const each = tasks.flatMap(({p, t}) => [t?.kind === 'Review' ? notMade(t as Need & {id: string}, q) : '', t?.misfit ? `${t.misfit} Look at that before you merge.` : '', t && approves(t) ? 'Merging it means that you approve it.' : '']
    .filter(Boolean).map(x => many ? `${p.name}: ${x}` : x))
  return [many ? `Merge these ${list.length} PRs into main, in this order?` : `Merge “${list[0].name}” (#${list[0].number}) into main?`,
    many ? list.map((p, i) => `${i + 1}. ${p.name} (#${p.number}). ${p.text}`).join('\n') : list[0].text, each.join('\n'), stack.way?.text,
    `${(many ? EACH : HOW)[stack.how!]} Then main is pulled in your ${tasks[0].t?.repo || ''} checkout.`.replace('  ', ' ')].filter(Boolean).join('\n\n')
}

/** Merges this task's PR with the open ones below it. `at` is the task that the page read the stack for. */
export async function mergeStack(at: string, id: string) {
  const stack = prNow(at)?.stack, list = stack ? upTo(stack, id) : []
  if (!stack || !list.length || stack.prs.some(p => doing.get('both')[p.task]) || !ask(asks(stack, list))) return
  const all = stack.prs.map(p => p.task)
  for (const task of all) doing.put('both', task, true)
  doing.put('merging', at, true)
  doing.put('notMerged', at)
  const pressed = Date.now(), called = listed(list.map(p => p.name)), {problem, said} = await post('/merge-stack', {task: id, heads: Object.fromEntries(list.map(p => [p.task, p.head])), failed: Object.fromEntries(list.map(p => [p.task, p.failed])), how: stack.how}), open = shown(at)
  for (const task of all) {
    doing.put('both', task)
    forgetPr(task)
  }
  doing.put('merging', at)
  let gone: string[] = []
  if (problem) {
    refusal('/merge-stack', id, called, pressed, problem)
    if (open) doing.put('notMerged', at, problem)
    else say(problem)
  } else {
    const made: Merged = JSON.parse(said)
    log({path: '/merge-stack', task: id, name: called, at: pressed, text: made.text})
    gone = made.merged
    if (made.left || gone.includes(at)) doing.put('merged', at, [made.left || made.rest.length ? 'amber' : 'green', made.text, listed(list.slice(0, gone.length).map(p => p.name))])
    say(made.text)
  }
  void changed()
  if (gone.length) asMerged(gone)
}

/** The conflicts of its PR go to the session that made it, now or when it's next. */
export async function solve(t: Need & {id: string}, now: boolean) {
  if (doing.get('solving')[t.id] || now && !ask(question(t, 'Resolve the conflicts of', 'It goes on in the session that made this PR, which uses your Claude usage.'))) return
  doing.put('solving', t.id, true)
  if (now) doing.put('starting', t.id, t)
  doing.put('notMerged', t.id)
  const words = drafts.get('answers')[t.id] ?? t.answer ?? '', at = Date.now(), {problem} = await post('/solve', {task: t.id, session: t.session, words, now})
  if (problem) refusal('/solve', t.id, t.name, at, problem)
  forgetPr(t.id)  // either way it is different by now
  if (!problem) {
    drafts.put('answers', t.id)
    did({path: '/solve', task: t.id, name: t.name, at, text: now ? `Its session is resolving the conflicts now${alongside(t.id)}.` : 'Queued. It goes before new tasks.'})
  } else if (shown(t.id)) doing.put('notMerged', t.id, problem)
  else say(`${t.name}: ${problem}`)
  await changed()  // until then its buttons would look as if they can be pressed again
  doing.put('solving', t.id)
  doing.put('starting', t.id)
}

/** Switches on or off that it merges by itself. */
export async function mergeByItself(t: {id: string}, on: boolean) {
  if (!await act('/merge-by-itself', t.id, on)) return
  if (!on) showPr(t.id, pr => ({...pr, auto: undefined, why: undefined}))
  else forgetPr(t.id)  // what it waits for is looked up
}

// What comes after research or a spec

/** From the ideas: what the task says `also`, and what else can be done with the file. */
export type FromIdea = {also: string, more: React.ReactNode}
type Merges = Done | Sent | (Need & {id: string})

/** The text of the new task, which the owner can still edit. */
export function nextText(t: Merges, s: Step, phase: number) {
  const spec = s.from === 'spec', list = mine(t, s, 'change'), more = (drafts.get('next')[s.task] || '').trim(), part = phase ? s.phases[phase - 1] : ''
  return [part ? `Build this spec. ${part}${/[.!?]$/.test(part) ? '' : '.'} I approved the spec by merging it.` : `${spec ? 'Build this spec' : 'Write a spec for the idea in this research'}. I approved it by merging it.`,
    list.length ? `I want some of what it decided changed. My words win over the file${spec ? '. Where the file still says otherwise, change it too' : ''}:\n\n${asText(list, 'It says: ')}` : '',
    more ? `Also: ${more}` : ''].filter(Boolean).join('\n\n')
}
export const askedOf = (t: Merges, s: Step) => Object.fromEntries(mine(t, s, 'change').map(c => [c.n, c.want!]))
/** Forgets what was typed for it. What was typed while it was on its way to the queue stays. */
export function nextAdded(task: string, sent = drafts.get('next')[task]) {
  if (drafts.get('next')[task] === sent) drafts.put('next', task)
  drafts.put('off', task)
  doing.put('notAdded', task)
}

export async function addNext(t: Merges, s: Step, idea?: FromIdea) {
  if (doing.get('adding')[s.task]) return
  const at = here(), typed = drafts.get('next')[s.task], phases = s.phases.length ? picked(s, drafts.get('off')) : [0]
  doing.put('adding', s.task, true)
  doing.put('notAdded', s.task)
  const pressed = Date.now(), {problem, said: id} = await post('/next', {task: s.task, session: s.session, asked: askedOf(t, s), tasks: phases.map(phase => ({phase, text: [nextText(t, s, phase), idea?.also].filter(Boolean).join('\n\n')}))})
  if (problem) {
    refusal('/next', s.task, s.name, pressed, problem)
    doing.put('adding', s.task)
    if (here() === at) doing.put('notAdded', s.task, problem)
    else say(`${s.name}: ${problem}`)
    void load()  // it may have changed elsewhere
    return
  }
  nextAdded(s.task, typed)
  did({path: '/next', task: id, name: s.name, at: pressed, text: phases.length > 1 ? 'Added to the queue, one task for each phase.' : 'Added to the queue.'})
  const read = changed()
  if (here() === at && !idea) go(taskAt(id))
  await read  // until then the button would look as if it can be pressed again
  doing.put('adding', s.task)
}

export async function leaveNext(s: Step, last: boolean, idea?: FromIdea) {
  if (doing.get('adding')[s.task]) return
  const at = here()
  doing.put('adding', s.task, true)
  doing.put('notAdded', s.task)
  const pressed = Date.now(), {problem} = await post('/leave', {task: s.task})
  const text = idea ? 'It is under “Built or left” now.' : last ? 'It is under “Recently done” now.' : 'Left. The rest of the group is still offered.'
  if (problem) refusal('/leave', s.task, s.name, pressed, problem)
  else log({path: '/leave', task: s.task, name: s.name, at: pressed, text})
  if (problem && here() === at) doing.put('notAdded', s.task, problem)
  else say(problem || text)
  await changed()
  doing.put('adding', s.task)
}

/** The switch: whether it starts tasks by itself. */
export async function switchAuto() {
  const program = programNow(), on = !program?.auto, at = Date.now(), {problem} = await post('/auto', {on}), n = running(queueNow()).length
  const text = on ? 'Autopilot is on.' : `Autopilot is off.${n ? ` The running ${n > 1 ? 'tasks go' : 'task goes'} on.` : ''}`
  if (problem) refusal('/auto', '', 'Autopilot', at, problem)
  else log({path: '/auto', task: '', name: 'Autopilot', at, text})
  say(problem || text)
}
