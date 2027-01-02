// Queueing one of the ready-made tasks, and taking it back.
import {$, here} from '../lib/place'
import {say} from '../lib/say'
import {Store} from '../lib/store'
import {doing} from '../state'
import {find} from '../tasks'
import {post} from './client'
import {changed, load, queueNow, showQueue} from './queries'
import type {Made, Queue} from './server'

const KEY = 'ready-made-repo'
const remembered = () => { try { return localStorage.getItem(KEY) ?? '' } catch { return '' } }  // also once the tab is closed, unlike what kept() has
const chosen = new Store({repo: remembered()})

/** The repo they are queued for, or nothing while none is chosen. */
const repoOf = (q: Queue, repo: string) => q.form.repos.length === 1 ? q.form.repos[0] : q.form.repos.includes(repo) ? repo : ''
export const useRepo = (q: Queue) => repoOf(q, chosen.use('repo'))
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
  const q = queueNow(), repo = q && repoOf(q, chosen.get('repo')), at = `${repo} ${m.id}`
  if (!repo) {
    say('Choose a repo first.')
    return $('made-repo')?.focus()
  }
  if (doing.get('making')[at]) return
  doing.put('making', at, true)
  doing.set({made: null, notMade: ''})
  const {problem, said: id} = await post('/add', {ready_made: m.id, repo}), still = here() === '/' && repoOf(q, chosen.get('repo')) === repo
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
