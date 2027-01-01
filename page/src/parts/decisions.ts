// What the owner said of the decisions of a finished task. The functions that only read it, for every place that shows something of it.
import {marksNow, useMarks} from '../api/queries'
import type {Decision, Done, Mark, Need, Night, Queue, Question, Ran, Sent, Step} from '../api/server'
import {decisionsAt} from '../lib/place'
import {several} from '../lib/text'
import {rows} from '../tasks'
import type {IconName} from './Icon'
import {itsNext, offered} from './steps'

export const MARKS: Record<string, [word: string, tone: string, icon: IconName]> = {kept: ['Kept', 'green', 'passed'], change: ['To change', 'amber', 'edit'], changed: ['Changed', 'blue', 'passed'], task: ['In a new task', 'blue', 'go'], open: ['Open', 'soft', 'undecided'], not: ['Not changed', 'red', 'failed']}
export const OPEN = ['open', 'not']  // what wasn't changed is still to be looked at

/** A task that may have cards for its decisions. */
export type Decided = (Need & {id: string}) | Done | Sent | (Ran & {id: string})
/** One decision, with its number and what was said of it. */
export type Card = Mark & {d: Decision, n: number}

export const markOf = (session: string | null | undefined, n: number, marks = marksNow()): Mark => marks?.[session ?? '']?.[n] ?? {mark: 'open'}
/** The decisions with one of these marks. A component that uses this has `useMarks()` too, to be drawn again. */
export const those = (t: Pick<Decided, 'decisions' | 'cards'>, ...which: string[]): Card[] => t.decisions.map((d, i) => ({d, n: i + 1, ...markOf(t.cards, i + 1)})).filter(x => which.includes(x.mark))
/** Those that go into this step. */
export const mine = (t: Decided, s: Step, ...which: string[]) => those(t, ...which).filter(c => s.numbers.includes(c.n))

export const waits = (q: Question) => q.a === undefined && !q.failed
export const answers = (m: Mark) => (m.thread ?? []).filter(q => q.a !== undefined)

type WithSent = Decided & {sent?: Sent['sent']}
/** While changes are sent, their cards can only be read. After a run that failed they can be marked again. */
export const isHeld = (t: WithSent) => !!t.sent && !t.sent.failed
/** Whether changes were sent and not made. */
export const isUndone = (t: WithSent) => !!t.sent?.failed && !t.sent.conflict
const ended = (text: string) => `${text}${/[.!?]$/.test(text) ? '' : '.'}`
export const failedText = (t: WithSent) => t.sent?.failed && t.sent.conflict ? `The conflicts were not resolved. ${ended(t.sent.error)}`
  : t.sent && isUndone(t) ? `Your ${several(t.sent.n, 'change')} ${t.sent.n === 1 ? 'was' : 'were'} not made. ${ended(t.sent.error)}${t.pr ? ' The PR may have a part of them.' : ''}` : ''

/** How far the owner is with them, and where to go on. With `numbers`, only with these. */
export function progress(t: WithSent, numbers?: number[]) {
  if (!marksNow()) return null
  const these = (...which: string[]) => those(t, ...which).filter(c => !numbers || numbers.includes(c.n))
  if (!numbers && isHeld(t) && t.sent!.conflict) return {text: 'Only to read while its conflicts are being resolved', open: false, to: decisionsAt(t.id), label: 'Look at them'}
  if (!numbers && (isHeld(t) || isUndone(t))) return {text: `${several(t.sent!.n, 'change')} ${t.sent!.failed ? 'not made' : 'sent'}`, open: false, to: decisionsAt(t.id), label: t.sent!.failed ? 'See what went wrong' : 'Look at them'}
  const counts = Object.keys(MARKS).filter(k => k !== 'not').map(k => [these(...k === 'open' ? OPEN : [k]).length, k] as const).filter(c => c[0]), [next] = these(...OPEN)
  return {text: counts.map(([n, k]) => `${n} ${MARKS[k][0].toLowerCase()}`).join(', '), open: !!next, to: decisionsAt(t.id, next?.n ?? numbers?.[0]),
    label: !next ? 'Look at them' : counts.length > 1 ? 'Go on' : 'Go through them'}
}
export const useProgress = (t: WithSent, numbers?: number[]) => { useMarks(); return progress(t, numbers) }

/** What to ask before this PR is merged: another task may have worked on it too, and has decisions of its own. */
export function notMade(t: {pr: string | null}, queue: Queue | null) {
  if (!marksNow()) return 'What you said of its decisions can’t be read now. Merge anyway?'
  const all = (queue?.needs ?? []).filter(n => n.cards && n.pr?.toLowerCase() === t.pr?.toLowerCase()).map(n => ({...n, id: n.task})), left = all.reduce((sum, n) => sum + those(n, 'change').length, 0)
  const waits = all.flatMap(n => those(n, 'task')).filter(c => !c.task!.done), names = [...new Set(waits.map(c => `“${c.task!.name}”`))]
  // Changes to research or a spec aren't lost with the merge.
  const next = all.map(n => ({n, steps: (n.next ?? []).filter(s => s.state === 'open' && mine(n, s, 'change').length)})).filter(x => x.steps.length)
  const go = next.reduce((sum, x) => sum + x.steps.reduce((sum, s) => sum + mine(x.n, s, 'change').length, 0), 0)
  const still = go ? ` ${go < left ? `${go} of them` : left === 1 ? 'It' : 'They'} can still go into ${next.length > 1 ? 'what comes next' : itsNext(next[0].n, next[0].steps)}.` : ''
  return [left ? `${several(left, 'change')} ${left === 1 ? 'isn’t' : 'aren’t'} sent. Merge without ${left === 1 ? 'it' : 'them'}?${still}` : '',
    waits.length ? `${several(waits.length, 'change')} ${waits.length === 1 ? 'is' : 'are'} in ${names.join(' and ')}, which ${names.length === 1 ? 'isn’t' : 'aren’t'} done. Merge without ${waits.length === 1 ? 'it' : 'them'}?` : ''].filter(Boolean).join('\n')
}

/** The changes as a task's text has them, each with what was asked about it. */
export const asText = (list: Card[], before = '') => list.map((c, i) => [`${i + 1}. ${before}${c.late && c.d.was || c.d.what}`, `I want: ${c.want}`, ...answers(c).flatMap(q => [`I asked: ${q.q}`, `The session said: ${q.a}`])].join('\n   ')).join('\n\n')

/** The finished task: from the queue, or from a night when it is long gone there. */
export function finished(q: Queue | null, nights: Night[] | null, id: string): WithSent | undefined {
  const now = q && rows(q), ran = () => (nights ?? []).flatMap(n => n.tasks).find(t => t.task === id && t.cards), old = () => { const t = ran(); return t && {...t, id} }
  return q?.sent[id] ?? (now ? [...now.needs, ...now.ready, ...now.done].find(t => t.id === id) : undefined) ?? old()
}
/** Whether a change is to something that has a next step. */
export function goesOn(t: WithSent) {
  const numbers = 'next' in t ? offered(t).flatMap(s => s.numbers) : []
  return (c: {n: number}) => numbers.includes(c.n)
}
