// Finding a task on the page, and the kinds of rows there are.
import {running} from './api/queries'
import type {Done, Item, Member, Need, Night, Paused, Queue, Ran, Run, Task} from './api/server'

export type NeedRow = Need & {id: string, ask: string}
/** A task with the kind of row it is in. Those that are ready are merged, and their next step is offered. */
export type Placed = {kind: 'needs', t: NeedRow} | {kind: 'running', t: Run} | {kind: 'paused', t: Paused} | {kind: 'next' | 'waiting', t: Item} | {kind: 'ready' | 'done', t: Done}
export type Kind = Placed['kind']
export const KINDS: Kind[] = ['needs', 'running', 'paused', 'next', 'waiting', 'ready', 'done']

export const rows = (q: Queue) => ({needs: q.needs.map((n): NeedRow => ({...n, id: n.task, ask: n.title === n.name ? '' : n.title})), running: running(q),
  paused: q.paused, next: q.tonight, waiting: q.waiting, ready: q.onward, done: q.recent})
export type Rows = ReturnType<typeof rows>

export const placed = (groups: Rows, kinds: Kind[]) => kinds.flatMap(kind => (groups[kind] as Task[]).map(t => ({kind, t}) as Placed))
export const find = (q: Queue | null, id: string | undefined) => q && id ? placed(rows(q), ['running', ...KINDS]).find(({t}) => t.id === id) ?? null : null
/** Whether the address of this task still shows it. One that is in a group, or was done in one, is found through that. */
export const isInQueue = (q: Queue, id: string) => !!(find(q, id) ?? find(q, q.inside[id]))

/** Whether the server can change the ready-made tasks. One from before an update can't. */
export const canChangeMade = (q: Queue | null) => q?.ready_made?.removed !== undefined
export const madeOf = (q: Queue | null, id: string | undefined) => canChangeMade(q) ? q!.ready_made!.all.find(m => m.id === id) : undefined

/** The tasks of a group, or nothing if it isn't one, or is done. */
export const membersOf = (t: {group?: true | Member[]} | undefined) => Array.isArray(t?.group) ? t.group : null

/** A task that is in a group now: {m: the task, n: its place in it, t: the group, kind: where that is}. */
export function member(q: Queue | null, id: string | undefined) {
  const found = id ? find(q, q?.inside[id]) : null, all = membersOf(found?.t) ?? [], n = all.findIndex(m => m.id === id)
  return found && n >= 0 ? {...found, m: {...all[n], repo: found.t.repo}, n} : null
}

/** The runs of this task that the nights still hold, the latest first. */
export const runsOf = (nights: Night[] | null, id: string): Ran[] => (nights ?? []).flatMap(n => n.tasks).filter(t => t.task === id || t.tasks_of?.includes(id)).sort((a, b) => b.from - a.from)

/** Changes that were sent go before the tasks that can be moved. */
export const sentFirst = (q: Queue) => q.tonight.filter(t => t.changes).length
