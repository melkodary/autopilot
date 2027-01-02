// The tasks that run, on the overview and over the queue.
import {flushSync} from 'react-dom'
import {countdown, running, upNext, useLive, useNights, useProgram, useRunning} from '../api/queries'
import type {Program, Queue, Run} from '../api/server'
import {useSeconds} from '../hooks/useSeconds'
import {useFeature} from '../lib/features'
import {$, taskAt} from '../lib/place'
import {brief, clock, lasted, length, several, since} from '../lib/text'
import {doing, view} from '../state'
import {Count, Figure, Panel, To} from './Basics'
import {KindTag} from './Chip'
import {Front} from './Front'
import {Icon} from './Icon'
import {Row} from './Row'
import {PauseButton, TaskRefusal, runWord} from './TaskButtons'

const State = ({t}: {t: Run}) => <span className="chip green live">{runWord(t)}</span>
/** What its worker is at, for the line under its name, and what it took so far. Each part is left out while it isn't known. */
function useAt(t: Run) {
  useSeconds()
  const said = useLive(t.session, true), now = said?.state === 'now' ? said : null, line = now ? now.line : said?.state === 'starting' ? 'It is starting' : ''
  const more = [now?.agents.length ? `${several(now.agents.length, 'agent')} at work` : '', now?.ended ? `last step ${lasted(Date.now() - now.ended)} ago` : ''].filter(Boolean)
  return {under: line || more.length ? <>{line ? <span className="green" dir="auto">{line}</span> : null}{line && more.length ? ' · ' : ''}{more.join(' · ')}</> : null,
    last: [said?.worked === undefined ? since(t.from) : length(said.worked), said?.cost, said?.left === undefined ? '' : `${brief(said.left)} left`].filter(Boolean).join(' · ')}
}
/** What the page knows of this run. Only the nights have its subagents. */
function Known({t}: {t: Run}) {
  const run = useNights()?.flatMap(n => n.tasks).find(r => r.task === t.id && r.status === 'Running')
  return <div className="facts"><Figure name="Repo">{t.repo}</Figure><Figure name="Started">{clock(t.from)} · {since(t.from)}</Figure><Figure name="Led by">{t.led}</Figure>
    <Figure name="Subagents">{run?.agents?.length ? `${run.agents.length} started` : ''}</Figure></div>
}
/** The one that runs alone is the largest thing on the overview, with its text and what is known of the run. */
function Largest({t}: {t: Run}) {
  const {under, last} = useAt(t)
  return <Panel className="running"><div className="row"><State t={t} /><span className="named"><h2 className="big">{t.name}</h2><KindTag t={t} /></span>
  <PauseButton t={t} /><To id={`row-${t.id}`} to={taskAt(t.id)} className="key">Open<Icon what="go" /></To><TaskRefusal id={t.id} /></div>
  <p className="row small soft">{under ? <span>{under}</span> : null}<span className="mono push">{last}</span></p>
  {t.task ? <p className="soft text clamp" dir="auto">{t.task}</p> : null}<Known t={t} /></Panel>
}
/** Has the panel beside the queue show this one. Where that is below the queue, it comes into sight. */
function choose(id: string) {
  flushSync(() => view.set({live: id}))
  $('now-panel')?.closest('.panel')?.scrollIntoView({block: 'nearest'})
}
/** `live` is whether its panel shows now, or nothing where there is none to choose. */
const RunningRow = ({t, full, live}: {t: Run, full: boolean, live?: boolean}) => <Row t={t} className="running" first={<State t={t} />} {...useAt(t)}
  after={<>{live === undefined ? null : <button className="key" id={`live-${t.id}`} aria-pressed={live} aria-label={`Live: ${t.name}`} onClick={() => choose(t.id)}>Live</button>}<PauseButton t={t} /></>}
  more={<><TaskRefusal id={t.id} />{full ? <Known t={t} /> : null}</>}><Front of={{kind: 'running', t}} /></Row>

/** `full` is for the overview. */
export function RunningPanel({list, full = false}: {list: Run[], full?: boolean}) {
  const auto = !!useProgram()?.auto, beside = useFeature('beside'), all = useRunning(), n = all.length, chosen = view.use('live'), shown = all.find(t => t.id === chosen) ?? all[0]
  if (!list.length) return null
  if (full && n === 1) return <Largest t={list[0]} />
  return <Panel><div className="head"><h2 id="group-running" tabIndex={-1}>Running</h2><Count>{list.length}</Count>{auto ? <span className="soft push">Nothing else starts by itself while any of them runs</span> : null}</div>
    <ul className="lines">{list.map(t => <RunningRow key={t.id} t={t} full={full} live={full || n < 2 || !beside ? undefined : t === shown} />)}</ul></Panel>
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
