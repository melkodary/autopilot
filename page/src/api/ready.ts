// What can be done with the ready-made tasks: queueing one and taking it back, and removing, putting back and opening their files.
import {$, ask, here} from '../lib/place'
import {say} from '../lib/say'
import {Store} from '../lib/store'
import {doing} from '../state'
import {find} from '../tasks'
import {post} from './client'
import {changed, load, queueNow, showQueue} from './queries'
import type {Made, MadeText, Queue} from './server'

const KEY = 'ready-made-repo'
const remembered = () => { try { return localStorage.getItem(KEY) ?? '' } catch { return '' } }  // also once the tab is closed, unlike what kept() has
const chosen = new Store({repo: remembered()})

/** The repo they are queued for, or nothing while none is chosen. */
const repoOf = (q: Queue, repo: string) => q.form.repos.length === 1 ? q.form.repos[0] : q.form.repos.includes(repo) ? repo : ''
export function useRepo(q: Queue | null) {
  const repo = chosen.use('repo')
  return q ? repoOf(q, repo) : ''
}
export function chooseRepo(repo: string) {
  chosen.set({repo})
  doing.set({made: null, notMade: ''})
  try { localStorage.setItem(KEY, repo) } catch { /* it is remembered until the page is loaded again */ }
}

/** Puts the focus there, unless it was moved elsewhere since the press of `from`. */
function focus(id: string, from: string) {
  requestAnimationFrame(() => { if ([from, 'title', ''].includes(document.activeElement?.id ?? '')) $(id)?.focus() })
}

export async function queueMade(m: Made) {
  const q = queueNow(), repo = q && repoOf(q, chosen.get('repo')), at = `${repo} ${m.id}`, screen = here()
  if (!repo) {
    say('Choose a repo first.')
    return $('made-repo')?.focus()
  }
  if (doing.get('making')[at]) return
  doing.put('making', at, true)
  doing.set({made: null, notMade: ''})
  const {problem, said: id} = await post('/add', {ready_made: m.id, repo}), still = here() === screen && repoOf(q, chosen.get('repo')) === repo
  const text = problem ? `“${m.name}” wasn’t queued. ${problem}` : `Queued “${m.name}” for ${repo}.`
  if (!still) say(text)
  else if (problem) doing.set({notMade: text})
  else {
    doing.set({made: {id, of: m.id, name: m.name, repo}})
    focus('made-undo', `ready-${m.id}`)
  }
  await (problem ? load() : changed())  // until then the button would look as if it can be pressed again
  doing.put('making', at)
}

export async function undoMade() {
  const made = doing.get('made')
  if (!made || doing.get('busy')[made.id]) return
  doing.put('busy', made.id, true)
  const {problem} = await post('/undo', {task: made.id}), still = () => doing.get('made')?.id === made.id
  if (!problem) {
    const shown = still()
    if (shown) doing.set({made: null})
    say('Taken back. Nothing is queued.')
    const read = changed(made.id)
    showQueue(q => q.ready_made ? {...q, ready_made: {...q.ready_made, all: q.ready_made.all.map(m => m.in[made.repo]?.task === made.id ? {...m, in: {...m.in, [made.repo]: {}}} : m)}} : q)  // at once: reading it again takes seconds
    if (shown) focus(`ready-${made.of}`, 'made-undo')
    await read
  } else {
    await changed()
    const runs = find(queueNow(), made.id)?.kind === 'running'
    if (!still()) say(problem)
    else if (runs) doing.set({made: {...made, runs: true}})
    else doing.set({made: null, notMade: `“${made.name}” wasn’t taken back. ${problem}`})
    if (runs) focus('made-open', 'made-undo')
  }
  doing.put('busy', made.id)
}

// Their files

const byName = (a: MadeText, b: MadeText) => { const [x, y] = [a, b].map(m => `${m.name.toLowerCase()}\0${m.id}`); return x < y ? -1 : 1 }  // as the server has them
const showAll = (change: (all: Made[]) => Made[]) => showQueue(q => q.ready_made ? {...q, ready_made: {...q.ready_made, all: change(q.ready_made.all)}} : q)
/** Shows it as it was just saved: reading the queue again takes seconds. */
export const showMade = (m: MadeText) => showAll(all => [...all.filter(o => o.id !== m.id), {...m, in: all.find(o => o.id === m.id)?.in ?? {}}].sort(byName))

/** Sends one change, and returns whether it was done. Why it wasn't stands under the list while that is open. */
async function change(what: 'remove' | 'put back' | 'open', id: string, not: string) {
  if (doing.get('changing')[id]) return false
  const screen = here()
  doing.put('changing', id, true)
  doing.set({notMade: ''})
  const {problem} = await post('/ready-made', {do: what, id})
  if (problem) {
    if (here() === screen) doing.set({made: null, notMade: `${not} ${problem}`})
    else say(`${not} ${problem}`)
  }
  return !problem
}

export async function removeMade(m: Made) {
  if (!ask(`Remove “${m.name}”?\n\nTasks that are queued already keep the text they got.`)) return
  const done = await change('remove', m.id, `“${m.name}” wasn’t removed.`)
  if (done) {
    showAll(all => all.filter(o => o.id !== m.id))
    say('Removed.')
  }
  await changed()
  doing.put('changing', m.id)
}

export async function putBack() {
  const done = await change('put back', 'put back', 'The examples weren’t put back.')
  await changed()  // until then the button would look as if it can be pressed again
  if (done) say('The examples are back.')
  doing.put('changing', 'put back')
}

export async function openMade(id: string) {
  await change('open', id, `The file of ${id} wasn’t opened.`)
  doing.put('changing', id)
}
