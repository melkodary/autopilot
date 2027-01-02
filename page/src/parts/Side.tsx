// The panels at the side that list tasks and nights.
import type {ReactNode} from 'react'
import {useNights, useQueue} from '../api/queries'
import type {Night, Queue, Ran, Try} from '../api/server'
import {nightAt, sessionAt, taskAt} from '../lib/place'
import {TONE, day, lasted, moment, several} from '../lib/text'
import {doing} from '../state'
import {KINDS, placed, rows, type Placed} from '../tasks'
import {Count, Line, List, To} from './Basics'
import {AutoTag, TypeMark} from './Chip'
import {word} from './steps'

/** What was merged, closed or put away lately. */
export function DonePanel() {
  const done = useQueue()?.recent ?? []
  return done.length ? <List name="Recently done" more={<><Count>{done.length}</Count><To id="open-done" to="/queue" aim="done" className="push">In the queue</To></>}>
    {done.slice(0, 3).map(t => <Line key={t.id} id={`side-done-${t.id}`} to={taskAt(t.id)}><span className="grow">{t.name}</span><AutoTag on={t.auto_merge} /><span className="mono soft">{day(t.at)}</span></Line>)}</List> : null
}

// The nights

const SAID: Record<string, string> = {Running: 'running', Question: 'question', Failed: 'failed', 'Too fast': 'too fast', 'Partly done': 'partly done', 'Hit a usage limit': 'over a limit', Stopped: 'stopped', Paused: 'paused', Done: 'done'}
/** How each task ended. One that was paused and went on counts once. */
function counts(night: Night, follow = false) {
  const last = Object.values(Object.fromEntries(night.tasks.filter(t => !t.round === !follow).flatMap(t => Object.entries(t.each || {'': t.status}).map(([task, s]) => [`${t.repo} ${t.name} ${t.round} ${task}`, s]))))
  return Object.keys(SAID).map(s => [s, last.filter(x => x === s).length] as const).filter(c => c[1])
}
function tally(night: Night) {
  const all = counts(night), said = ([status, n]: readonly [string, number]) => status === 'Question' ? several(n, 'question') : `${n} ${SAID[status]}`
  return [...[...all.filter(c => c[0] === 'Done'), ...all.filter(c => c[0] !== 'Done')].map(said), ...counts(night, true).map(([status, n]) => `${several(n, 'follow-up')} ${SAID[status]}`)].join(', ') || 'Nothing ran'
}

/** The lines around the open one, when there are too many. */
function around(list: unknown[], at: number, most: number) {
  if (list.length <= most) return [0, list.length]
  const from = Math.min(Math.max(0, at - Math.floor(most / 2)), list.length - most)
  return [from, from + most]
}

const Segment = ({t}: {t?: Ran}) => <i style={t && {background: `var(--${TONE[t.status]})`}} />
/** A night in one link: its label, a mark for each task, and how they ended. */
export const NightLine = ({n, id, className, on}: {n: Night, id: string, className: string, on: boolean}) => <To id={id} to={nightAt(n)} className={className} aria-current={on ? 'true' : undefined}><span className="grow">{n.label}</span>
  <span className="mini" aria-hidden="true">{n.tasks.length ? n.tasks.map((t, i) => <Segment key={i} t={t} />) : <Segment />}</span><span className="under soft">{tally(n)}</span></To>
/** `at` is the place of the open one. */
export function NightsList({at = -1}: {at?: number}) {
  const nights = useNights()
  if (!nights?.length) return null
  const [from, to] = around(nights, at, at < 0 ? 5 : 7)
  return <List name="Nights">{nights.slice(from, to).map((n, i) => <li key={n.id}><NightLine n={n} id={`side-night-${n.id}`} className="line night" on={from + i === at} /></li>)}</List>
}
/** What ran in this night. */
export const RanList = ({night, at}: {night: Night, at: number}) => <List name={night.label} more={<Count>{night.tasks.length}</Count>}>{night.tasks.map((t, i) => <Line key={i} id={`side-ran-${i + 1}`} to={nightAt(night, i + 1)} on={i === at}>
  <span className="n">{i + 1}</span><span className="grow">{t.name}</span><span className="mini" title={t.status}><Segment t={t} /><span className="sr">{t.status}</span></span></Line>)}</List>

// The runs of one task

const TryLine = ({t}: {t: Try}) => <><span className="grow"><span className="name"><b>{t.n} · {moment(t.at)}</b></span><span className="under small"><span className={TONE[t.how] ?? 'soft'}>{t.how}</span>
  <span className="soft">{[t.why, t.went_on && 'went on in its session', t.by_itself && 'started by itself'].filter(Boolean).map(x => ` · ${x}`).join('')}</span></span></span>
  <span className="mono soft took">{[t.took === null ? '' : lasted(t.took), t.cost === null ? '' : `$${t.cost.toFixed(2)}`].filter(Boolean).join(' · ')}</span></>
/** Every run it had, the latest first. Each leads to what that wrote and ran, as long as that is there. */
export const TriesPanel = ({tries}: {tries: Try[] | undefined}) => !tries?.length ? null : <List name="Tries" more={<Count>{tries.length}</Count>}>{tries.map(t => t.there
  ? <Line key={t.n} id={`try-${t.n}`} to={sessionAt(t.session)}><TryLine t={t} /></Line> : <li key={t.n} className="line"><TryLine t={t} /></li>)}</List>

// The queue

/** How a task in the queue is, in one word or number, and its colour. */
export function markOfTask(q: Queue, {kind, t}: Placed, starting = doing.get('starting')): [word: string | number, tone: string] {
  if (kind !== 'running' && starting[t.id]) return ['Starting', 'soft']
  return kind === 'needs' ? [t.kind, TONE[t.kind]] : kind === 'running' ? ['Running', 'green'] : kind === 'paused' ? ['Paused', 'soft'] : kind === 'next' ? [q.tonight.findIndex(x => x.id === t.id) + 1, 'soft'] : kind === 'waiting' ? ['Waiting', 'soft'] : [word(t as {next?: []}), 'soft']
}
/** All that isn't done, in the order of the queue. */
export const taskLines = (q: Queue) => placed(rows(q), KINDS.slice(0, -1))
export function TasksList({id}: {id: string}) {
  const queue = useQueue(), starting = doing.use('starting'), all = queue ? taskLines(queue) : [], [from, to] = around(all, all.findIndex(l => l.t.id === id), 12)
  return !queue || !all.length ? null : <List name="Around it in the queue" more={<To id="side-queue" to="/queue" className="push">All {all.length}</To>}>{all.slice(from, to).map(l => {
    const [word, tone] = markOfTask(queue, l, starting)
    return <Line key={`${l.kind} ${l.t.id}`} id={`side-${l.t.id}`} to={taskAt(l.t.id)} on={l.t.id === id}><span className={`kind ${tone}`}>{word}</span><span className="grow">{l.t.name}</span><AutoTag on={l.t.auto_merge} /><TypeMark type={l.t.type} /></Line>
  })}</List>
}

/** What is next. `after` stands at its end, such as the task that is being written. */
export function NextLines({name, n, at, children}: {name: string, n: number, at: number, children?: ReactNode}) {
  const all = useQueue()?.tonight ?? [], [from, to] = around(all, at, 7)
  return <List name={name} more={<><Count>{n}</Count>{all.length > 7 ? <To id="side-queue" to="/queue" aim="next" className="push">All {all.length}</To> : null}</>}>
    {all.slice(from, to).map((t, i) => <Line key={t.id} id={`side-${t.id}`} to={taskAt(t.id)} on={from + i === at}><span className="n">{from + i + 1}</span><span className="grow">{t.name}</span><AutoTag on={t.auto_merge} /><TypeMark type={t.type} /></Line>)}{children}</List>
}
