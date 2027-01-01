// The tasks that run, on the overview and over the queue.
import type {ReactNode} from 'react'
import {countdown, running, upNext, useNights, useProgram, useRunning} from '../api/queries'
import type {Program, Queue, Run} from '../api/server'
import {taskAt} from '../lib/place'
import {clock, since} from '../lib/text'
import {doing} from '../state'
import {Count, Panel, To} from './Basics'
import {KindTag} from './Chip'
import {Front} from './Front'
import {Icon} from './Icon'
import {Row} from './Row'
import {PauseButton, TaskRefusal} from './TaskButtons'

const State = ({t}: {t: Run}) => <span className="chip green live">{t.pausing ? 'Pausing' : 'Running'}</span>
/** A fact with its name above it. */
const Fact = ({name, children}: {name: string, children: ReactNode}) => children ? <div><span className="small soft">{name}</span><span className="mono">{children}</span></div> : null
/** What the page knows of this run. Only the nights have its subagents and its cost. */
function Known({t}: {t: Run}) {
  const run = useNights()?.flatMap(n => n.tasks).find(r => r.task === t.id && r.status === 'Running')
  return <div className="facts"><Fact name="Repo">{t.repo}</Fact><Fact name="Started">{clock(t.from)} · {since(t.from)}</Fact><Fact name="Led by">{t.led}</Fact>
    <Fact name="Subagents">{run?.agents?.length ? `${run.agents.length} started` : ''}</Fact><Fact name="Cost so far">{run?.cost}</Fact></div>
}
/** The one that runs alone is the largest thing on the overview, with its text and what is known of the run. */
const Largest = ({t}: {t: Run}) => <Panel className="running"><div className="row"><State t={t} /><span className="named"><h2 className="big">{t.name}</h2><KindTag t={t} /></span>
  <PauseButton t={t} /><To id={`row-${t.id}`} to={taskAt(t.id)} className="key">Open<Icon what="go" /></To><TaskRefusal id={t.id} /></div>
  {t.task ? <p className="soft text clamp" dir="auto">{t.task}</p> : null}<Known t={t} /></Panel>

/** `full` is for the overview. */
export function RunningPanel({list, full = false}: {list: Run[], full?: boolean}) {
  const auto = !!useProgram()?.auto, n = useRunning().length
  if (!list.length) return null
  if (full && n === 1) return <Largest t={list[0]} />
  return <Panel><div className="head"><h2 id="group-running" tabIndex={-1}>Running</h2><Count>{list.length}</Count>{auto ? <span className="soft push">Nothing else starts by itself while any of them runs</span> : null}</div>
    <ul className="lines">{list.map(t => <Row key={t.id} t={t} className="running" first={<State t={t} />} last={`for ${since(t.from)}`} after={<PauseButton t={t} />} more={<><TaskRefusal id={t.id} />{full ? <Known t={t} /> : null}</>}><Front of={{kind: 'running', t}} /></Row>)}</ul></Panel>
}

/** When a task that is next gets its turn: after the one before it, after all that run, or the countdown for the first one.
 * Nothing while nothing starts by itself. */
export function turn(t: {id: string}, queue: Queue, program: Program | null, short = false) {
  if (doing.get('starting')[t.id]) return 'starting'
  if (!program?.auto) return ''
  const line = [...queue.paused.filter(p => !p.by_owner && !p.waits), ...queue.tonight], before = line[line.findIndex(x => x.id === t.id) - 1], now = running(queue), place = before ? queue.tonight.indexOf(before) + 1 : 0, soon = countdown(program)
  if (before) return short && !place ? 'up next' : `after ${short ? place : before.name}`
  if (now.length) return short ? 'up next' : `after ${now.length > 1 ? 'the running tasks' : now[0].name}`
  return soon ? `${short ? '' : 'starts '}${soon}` : ''
}
/** When a paused task goes on by itself, if that is soon. */
export const goesOn = (t: {id: string}, queue: Queue, program: Program | null) => countdown(program) && upNext(queue)?.id === t.id ? countdown(program) : ''

const SHORT: Record<string, string> = {'To read': 'Its answer', Question: 'Needs your answer', 'Partly done': 'Some is left', Failed: 'No attempts left', 'Too fast': 'Used too much'}
export type Needs = import('../tasks').NeedRow
const review = (n: Needs) => n.conflicts.some(c => c.yours) ? 'A conflict to decide' : n.left.length ? 'Left for you' : n.sent?.failed ? n.sent.conflict ? 'Conflicts not resolved' : 'Changes not made'
  : n.came ? n.came.conflict ? n.conflicts.length ? 'Conflicts resolved' : 'No conflict found' : 'Changes made' : n.decisions.length ? 'Decisions to check' : 'Ready to review'
/** What a row says under the name. What is already said there comes before what its PR is built on. */
export function underNeed(n: Needs) {
  const text = n.ask || SHORT[n.kind] || review(n)
  return !n.on ? text : text === 'Ready to review' ? `Built on ${n.on}` : `${text} · Built on ${n.on}`
}

/** While the queue is read for the first time. */
export const Blank = () => <Panel><p className="soft body">Reading the queue…</p><ul className="lines blank" aria-hidden="true">{[55, 40, 65, 48].map(width => <li key={width} className="line"><i style={{width: 64}} /><i style={{width: `${width}%`}} /></li>)}</ul></Panel>
