// What comes after research or a spec: the words for it, for every place that says something of it.
import {marksNow, queueNow} from '../api/queries'
import type {Done, Need, Queue, Step, Task} from '../api/server'
import {several} from '../lib/text'
import {drafts, mayBeUnsent} from '../state'
import {progress, type Decided} from './decisions'

type WithNext = {next?: Step[], group?: Task['group'] | Need['group']}
export const offered = (t: WithNext) => (t.next ?? []).filter(s => s.state === 'offered')
/** Those that wait for the owner. */
export const waiting = (t: WithNext) => offered(t).filter(s => !s.left)
/** The phases that are ticked. */
export const picked = (s: Step, off: Record<string, number[]>) => s.phases.map((_, i) => i + 1).filter(n => !off[s.task]?.includes(n))
/** Whether what the owner said of its decisions can't be read. */
export const isUnread = (s: Step) => s.unread || !!s.numbers.length && !marksNow()
/** What the next task is called from a place that may have several of them. */
export const itsNext = (t: WithNext, steps: Step[]) => t.group || steps.length > 1 ? 'what comes next' : `its ${steps[0].type}`
/** The finished task that this step comes after. */
export const holder = (q: Queue | null, step: string) => [...q?.onward ?? [], ...q?.recent ?? []].find(t => t.next?.some(s => s.task === step))
export const stepName = (q: Queue | null, step: string) => holder(q, step)?.next.find(s => s.task === step)?.name || 'A finished task'
export const headId = (s: Step) => `next-${s.task}`

/** Before the name of a row in the queue, and under it. */
export const word = (t: WithNext) => waiting(t)[0]?.type === 'build' ? 'Build it' : 'Spec it'
export function under(t: Done) {
  const all = waiting(t), [s] = all
  if (t.group) return all.map(s => s.name).join(' · ')
  return s ? [s.phases.length ? several(s.phases.length, 'phase') : '', marksNow() && s.numbers.length ? `Decisions: ${progress(t as Decided, s.numbers)!.text}` : ''].filter(Boolean).join(' · ') : ''
}

/** Whether merging it approves something: only that approves research or a spec. */
export const approves = (t: Pick<Task, 'type' | 'sections'>) => [t, ...(t.sections ?? []).filter(s => s.word === 'Done' || s.word === 'Partly done')].some(x => x.type === 'research' || x.type === 'spec')

// Once it is queued or gone there is no field for what was typed.
mayBeUnsent(() => Object.entries(drafts.get('next')).some(([id, words]) => words.trim() && !['queued', 'gone'].includes(holder(queueNow(), id)?.next.find(s => s.task === id)?.state ?? '')))
