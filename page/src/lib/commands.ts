// What can be found and done from the field at the top. Each command calls what the button of that name calls, and none sends anything by itself.
import {act, mergeByItself, mergeStack, merge, runNow, stopNow, switchAuto, upTo} from '../api/actions'
import {look, prNow} from '../api/queries'
import type {Night, Program, Queue, Run, Setting, Task} from '../api/server'
import {asNow, saveSetting} from '../api/settings'
import {progress} from '../parts/decisions'
import {became} from '../parts/Merge'
import {PLACES} from '../shell/Menu'
import {chooseTab, doing, drafts} from '../state'
import {canChangeMade, find as findTask, member, membersOf, placed, rows, runsOf, type Placed} from '../tasks'
import {FEATURES, isOn, setFeature, type Feature} from './features'
import {$, ask, decisionsAt, editAt, go, here as at, nightAt, sessionAt, taskAt, usedAt} from './place'
import {themeNow, switchTheme} from './theme'
import {upper} from './text'

export interface Command {
  id: string, text: string, hint: string, run: () => void
  group: 'here' | 'anywhere' | 'task' | 'command' | 'other'  // 'task' is the line of a task, which opens it, and 'command' is what can be done with one
  task?: string  // whose it is
  name?: string  // of the task, for the line of a task
}
export const MOST = 8

/** Goes to a screen and gives the focus to what is named there, once that is on it. */
function reach(address: string, id: string) {
  go(address, id)
  let left = 100  // what a session says takes a moment
  const look = () => {
    if (at() !== address || !left--) return
    const to = $(id)
    if (!to) return void setTimeout(look, 100)
    to.focus({preventScroll: true})
    to.scrollIntoView({block: 'nearest'})
  }
  setTimeout(look)
}

const STATE = (p: Placed) => p.kind === 'needs' ? p.t.kind : p.kind === 'running' ? 'Running' : p.kind === 'done' || p.kind === 'ready' ? became(p.t) : upper(p.kind)

/** What can be done with a task in the queue, what its screen offers first before all. */
function ofTask(p: Placed, queue: Queue, settings: Setting[] | null): [id: string, text: string, run: () => void][] {
  const {kind, t} = p, {id, name} = t, out: [string, string, () => void][] = []
  const add = (what: string, text: string, run: () => void) => { out.push([`${what}-${id}`, text, run]) }
  const sent = !!(t as Task & {changes?: number}).changes && !!queue.sent[id]  // changes that were sent: it has only what the screen of those has
  const busy = !!doing.get('starting')[id]
  if (kind === 'running') {
    if (!t.stopping) {
      add('pause', t.asked ? `Don’t pause ${name}` : t.pausing ? `Keep ${name} paused` : `Pause ${name}`, () => void act('/pause', id, !t.asked))
      add('stop', `Stop ${name} now`, () => { if (ask(`Stop ${name} now? A step in the middle and its agents are lost.`)) void stopNow(t as Run) })
      const notes = settings?.find(s => s.key === 'features.notes')
      if (t.session && (!notes || asNow(notes.key, settings, doing.get('saving'), drafts.get('settings'))?.value !== false))
        add('tell', `Tell it: ${name}`, () => { chooseTab(id, 'now'); reach(taskAt(id), 'note') })
    }
  } else if (kind === 'next' || kind === 'waiting' || kind === 'paused') {
    if (t.able && !busy) add('run', `Run ${name} now`, () => void runNow(t))
    if (kind !== 'paused' && !sent) {
      if (queue.edit[id]) add('edit', `Edit ${name}`, () => go(editAt(id)))
      if (!t.group) add('remove', `Remove ${name}`, () => void act('/remove', id))
      if (t.can_merge) add('auto', `Merge by itself: ${name} · ${t.auto_merge ? 'on' : 'off'}`, () => void mergeByItself(t, !t.auto_merge))
    }
  } else if (kind === 'needs') {
    const n = t, asks = n.kind === 'Question'
    if (n.stuck && n.group) add('retry', `Try again: ${name}`, () => void act('/retry', id))
    else if (asks && n.go_on?.can) add('answer', `Answer: ${name}`, () => reach(taskAt(id), `reply-${id}`))
    else if (n.stuck && n.go_on) add('go-on', `Go on from there: ${name}`, () => reach(taskAt(id), 'go-on'))
    else if (n.stuck && asks && queue.edit[id]) add('edit', `Edit ${name}`, () => go(editAt(id)))
    else if (n.stuck) add('retry', `Try again: ${name}`, () => void act('/retry', id))
    else if (n.kind === 'To read') add('passed', `Got it: ${name}`, () => void act('/leave', id))
    else if (n.decisions.length && n.cards) add('decisions', `Decisions: ${name}`, () => go(progress(n)?.to ?? decisionsAt(id)))
    // Only a task that was opened or unfolded has its PR read, and "merge" does nothing without that.
    const pr = prNow(id)
    if (n.kind === 'Review' && n.pr && pr?.can && !pr.conflict && !doing.get('merging')[id] && !doing.get('both')[id]) {
      const stack = pr.stack
      if (!stack?.prs.length) add('merge', `Merge ${name}`, () => void merge(n))
      else if (upTo(stack, id).length) add('merge', `Merge ${name}`, () => void mergeStack(id, id))
    }
  }
  return out
}

/** The links to what a session wrote and ran, and what it used. */
function ofSession(id: string, name: string, session: string | undefined | null): [string, string, () => void][] {
  return session ? [[`whole-${id}`, `Everything ${name} wrote and ran`, () => go(sessionAt(session))],
    [`used-${id}`, `What ${name} used`, () => go(usedAt(session))]] : []
}

/** Every line there is. `here` is the task that is open, or whose row has the focus. */
export function commands(queue: Queue | null, nights: Night[] | null, settings: Setting[] | null, program: Program | null, here: string | null): Command[] {
  const lines: Command[] = []
  const add = (group: Command['group'], id: string, text: string, run: () => void, hint = '', more: Partial<Command> = {}) => { lines.push({group, id, text, hint, run, ...more}) }
  const tasks: {id: string, name: string, hint: string, open: () => void, own: [string, string, () => void][]}[] = []

  if (queue) {
    const all = rows(queue)
    for (const p of placed(all, ['running', 'needs', 'paused', 'next', 'waiting', 'ready', 'done'])) {
      const {id, name} = p.t, run = p.kind === 'running' ? p.t : null
      const session = run?.session || runsOf(nights ?? [], id).find(r => r.session)?.session || (p.kind === 'needs' ? p.t.session : '') || ('tries' in p.t ? p.t.tries?.find(x => x.there)?.session : '')
      tasks.push({id, name, hint: STATE(p), open: () => go(taskAt(id)), own: [...ofTask(p, queue, settings), ...ofSession(id, name, session)]})
      // A task in a group is found by its name, and opened.
      for (const m of membersOf(p.t as {group?: never}) ?? []) tasks.push({id: m.id, name: m.name, hint: `In ${name}`, open: () => go(taskAt(m.id)), own: []})
    }
    for (const a of queue.adopted ?? []) tasks.push({id: a.id, name: a.name, hint: 'Adopted', open: () => go(taskAt(a.id)), own: []})
    // What was done in the last nights and has left the queue.
    const seen = new Set(tasks.map(t => t.id))
    for (const night of nights ?? []) night.tasks.forEach((r, i) => {
      if (r.status !== 'Done' || seen.has(r.task) || findTask(queue, r.task) || member(queue, r.task) || queue.inside[r.task]) return
      seen.add(r.task)
      tasks.push({id: r.task, name: r.name, hint: 'Done', open: () => go(nightAt(night, i + 1)), own: ofSession(r.task, r.name, r.session)})
    })
  }

  const opened = tasks.find(t => t.id === here)
  for (const t of tasks) {
    const group = t === opened ? 'here' as const : 'command' as const
    for (const [id, text, run] of t.own) add(group, id, text, run, t.hint, {task: t.id})
    add(group, `open-${t.id}`, `Open ${t.name}`, t.open, t.hint, {task: t.id})
    add('task', `task-${t.id}`, t.name, t.open, t.hint, {task: t.id, name: t.name})
  }

  // Anywhere: also what "Here" holds already is left out of it when nothing is typed.
  add('anywhere', 'add-task', 'Add a task', () => go('/add'))
  if (program?.on) add('anywhere', 'switch-auto', `Switch autopilot ${program.auto ? 'off' : 'on'}`, () => void switchAuto().then(look))
  for (const t of tasks) {
    const pause = t.own.find(([id]) => id === `pause-${t.id}`)
    if (pause && t !== opened) {
      const i = lines.findIndex(l => l.id === pause[0])
      lines.push(...lines.splice(i, 1).map(l => ({...l, group: 'anywhere' as const})))
    }
  }
  const need = queue?.needs[0]
  if (need) add('anywhere', 'go-needs', `Go to ${need.name}`, () => go(taskAt(need.task)), 'Needs you')

  for (const [place, to, name] of PLACES) if (place !== 'ready' || !queue || canChangeMade(queue)) add('other', `screen-${place}`, `Go to ${name}`, () => go(to))
  add('other', 'theme', themeNow() === 'dark' ? 'Light' : 'Dark', switchTheme)
  for (const s of settings?.filter(s => s.kind === 'tick') ?? []) {
    const on = !!asNow(s.key, settings, doing.get('saving'), drafts.get('settings'))?.value
    add('other', `feature-${s.key}`, `Feature: ${s.label} · ${on ? 'on' : 'off'}`, () => saveSetting(s.key, !on))
  }
  for (const name of Object.keys(FEATURES) as Feature[]) {
    const on = isOn(name)
    add('other', `feature-${name}`, `Feature: ${FEATURES[name].label} · ${on ? 'on' : 'off'}`, () => setFeature(name, !on))
  }
  add('other', 'show-activity', 'Activity', () => { if (!$('activity-list')) $('activity')?.click() })
  return lines
}

const plain = (text: string) => text.toLowerCase().replaceAll('’', "'")
const has = (line: Command, words: string[]) => words.every(w => plain(line.text).includes(w))
const wordsOf = (typed: string) => plain(typed).split(' ').filter(Boolean)

/** What the list shows. With nothing typed that is "Here" and "Anywhere", else at most 8 lines that hold every word. */
export function find(lines: Command[], typed: string): Command[] {
  const words = wordsOf(typed)
  if (!words.length) return [...lines.filter(l => l.group === 'here'), ...lines.filter(l => l.group === 'anywhere')]
  // Typed on after the name of a task: its commands.
  const q = plain(typed), named = lines.filter(l => l.name && q.startsWith(`${plain(l.name)} `)).sort((a, b) => b.name!.length - a.name!.length)[0]
  if (named) {
    const rest = wordsOf(q.slice(plain(named.name!).length)), own = lines.filter(l => l.task === named.task && !l.name && has(l, rest))
    if (own.length) return own.slice(0, MOST)
  }
  const all = lines.filter(l => has(l, words)), opens = new Set(all.filter(l => l.name).map(l => l.task))
  const found = all.filter(l => !(l.id.startsWith('open-') && opens.has(l.task)))  // the line of its task opens it already
  const start = (l: Command) => l.group === 'here' ? 0 : l.name && plain(l.name).startsWith(q.trim()) ? 1 : 2
  return found.sort((a, b) => start(a) - start(b)).slice(0, MOST)
}
