// What the cards and the list of changes have in common: which finished task it is, and all of its decisions at the side.
import {useParams} from 'react-router'
import {useChecking, useMarks, useNights, useQueue, useTrouble} from '../../api/queries'
import {decisionsAt, taskAt, type Crumb} from '../../lib/place'
import {Head, Panel, Reading, To, Wrong} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {Screen, type Lines} from '../../parts/Screen'
import type {SentTask} from '../../parts/Sent'
import {MARKS, OPEN, answers, finished, markOf, those, waits} from '../../parts/decisions'
import {doing} from '../../state'
import {at} from './cards'
import s from './Decisions.module.css'

export type Found = {t: SentTask, crumbs: Crumb[], lines: (n: number) => Lines}
/** The finished task of this address, or the screen that says why there is none. */
export function useFinished(): Found | {other: React.ReactElement} {
  const id = useParams().id!, queue = useQueue(), nights = useNights(), marks = useMarks(), checking = useChecking(), trouble = useTrouble(), t = finished(queue, nights, id) as SentTask | undefined
  const crumbs: Crumb[] = [['Queue', '/queue'], [t?.name || 'A task', taskAt(id)], ['Decisions', decisionsAt(id)]]
  const other = (main: React.ReactNode) => ({other: <Screen trail={crumbs}>{main}</Screen>})
  if (t?.cards) return marks ? {t, crumbs, lines: n => ({all: [decisionsAt(id), ...t.decisions.map((_, i) => decisionsAt(id, i + 1)), decisionsAt(id)], at: n})}
    : other(<Reading what="Decisions">Reading what you said of them…</Reading>)
  if (!t && (checking || !nights && !trouble)) return other(<Reading what="Decisions">Reading the queue…</Reading>)
  return other(<Wrong more={t ? <To id="back" to={taskAt(id)} className="key">See the task</To> : null}>{t ? 'Only a finished task that reported decisions has cards for them.' : 'That task isn’t here any more, or isn’t finished.'}</Wrong>)
}

/** Whether a follow-up made this decision, and nothing was said of it yet. */
export const isNew = (t: SentTask, n: number) => !!t.decisions[n - 1].new && markOf(t.cards, n).mark === 'open'

/** What stands beside a decision at the side. */
function News({t, n}: {t: SentTask, n: number}) {
  const m = markOf(t.cards, n), asking = doing.use('asked')[at(t, n).key]
  if (asking || m.thread?.some(waits)) return <span className="small soft">Asking</span>
  return answers(m).some(q => !q.seen) ? <span className="small blue">Answer</span> : isNew(t, n) ? <span className="small blue">New</span> : null
}

/** All decisions, and which one is open. Without `open` that is the list of changes. */
export function All({t, open}: {t: SentTask, open?: number}) {
  const change = those(t, 'change').length
  return <Panel><Head name="Decisions"><span className="soft push">{those(t, ...OPEN).length} open</span></Head><ul className="lines">
    {t.decisions.map((d, i) => {
      const [word, tone, what] = MARKS[markOf(t.cards, i + 1).mark]
      return <li key={i}><To id={`side-d-${i + 1}`} to={decisionsAt(t.id, i + 1)} className="line" aria-current={i + 1 === open ? 'true' : undefined}><span className={`${s.mark} ${tone}`}><Icon what={what} /><span className="sr">{word}</span></span>
        <span className="grow one-line">{d.what}</span><News t={t} n={i + 1} /></To></li>
    })}
    <li><To id="side-changes" to={decisionsAt(t.id)} className="line" aria-current={open === undefined ? 'true' : undefined}><span className="grow"><b>What you want changed</b></span><span className={`count ${change ? 'amber' : 'soft'}`}>{change}</span><Icon what="go" /></To></li></ul></Panel>
}
