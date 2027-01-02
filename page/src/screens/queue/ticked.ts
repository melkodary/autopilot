// Making a group: the tasks that are ticked for it.
import {did, nameOf, refusal} from '../../api/actions'
import {changed} from '../../api/queries'
import {post} from '../../api/client'
import type {Queue} from '../../api/server'
import {$, go, hasDialog, here, taskAt} from '../../lib/place'
import {say} from '../../lib/say'
import {Store} from '../../lib/store'

export const grouping = new Store({ticking: false, ticked: [] as string[], making: false, refused: ''})
/** What the list of the queue is filtered by, and the groups of it that show all their rows. */
export const list = new Store({repo: '', words: '', all: {} as Record<string, boolean>})

export const offered = (q: Queue) => [...q.tonight, ...q.waiting]
/** Those that are ticked, in the order of the queue. */
export const chosen = (q: Queue, ticked = grouping.get('ticked')) => offered(q).filter(t => ticked.includes(t.id))

export function startTicking(ids: string[] = []) {
  grouping.set({ticking: true, ticked: ids, refused: ''})
  if (ids.length) list.set({repo: '', words: ''})  // or what is ticked may be out of sight
  if (here() !== '/queue') return go('/queue', `tick-${ids[0]}`)
  setTimeout(() => document.querySelector<HTMLElement>('#main .box:enabled')?.focus())
}
export function stopTicking() {
  grouping.set({ticking: false, ticked: [], refused: ''})
  setTimeout(() => $('group-tasks')?.focus())
}
addEventListener('keydown', e => {  // before the page goes a level up
  if (e.key !== 'Escape' || hasDialog() || $('activity-list') || !grouping.get('ticking') || grouping.get('making') || here() !== '/queue' || (e.target as Element).closest?.('input[type=search], select')) return
  e.preventDefault()
  stopTicking()
}, true)

export async function makeGroup(ids: string[], n: number) {
  if (grouping.get('making')) return
  grouping.set({making: true, refused: ''})
  const at = Date.now(), called = `${nameOf(ids[0])}, and ${ids.length - 1} more`
  const {problem, said: name} = await post('/group', {tasks: ids})
  if (problem) {
    refusal('/group', ids[0], called, at, problem)
    grouping.set({making: false, refused: problem})
    if (here() !== '/queue') say(`Not grouped. ${problem}`)
    return void changed()
  }
  grouping.set({ticking: false, ticked: [], making: false})
  void changed()
  // One that joined a group that was there has its name, and then it isn't broken up.
  did({path: '/group', task: name, name: called, at, text: `${n} tasks are one group now.`,
    undo: ids.includes(name) ? undefined : {path: '/ungroup', body: {task: name}, members: ids, done: 'The group is broken up. Its tasks are back in line.'}})
  if (here() === '/queue') go(taskAt(name))
}
/** How a task is ticked, or not any more. */
export const tick = (id: string) => { const ticked = grouping.get('ticked'); grouping.set({ticked: ticked.includes(id) ? ticked.filter(x => x !== id) : [...ticked, id], refused: ''}) }
