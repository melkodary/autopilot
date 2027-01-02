// A task from the queue, and what can be done with it.
import type {ReactNode} from 'react'
import {useParams} from 'react-router'
import {countdown, known, running, upNext, useChecking, useLive, useNights, useProgram, useQueue, useRunning, useTrouble} from '../../api/queries'
import type {Adopted, Item, Paused, Plan, Program, Queue, Ran, Run} from '../../api/server'
import {nightAt, taskAt, type Crumb} from '../../lib/place'
import {clock, date, since, upper} from '../../lib/text'
import {AdoptedState, OwnFacts, OwnParts} from '../../parts/Adopted'
import {BrakeMeter} from '../../parts/Brake'
import {Count, Facts, Head, Outside, Panel, Reading, Small, Title, To, Wrong} from '../../parts/Basics'
import {Chip, KindTag} from '../../parts/Chip'
import {Beside, Gone, Needed} from '../../parts/Front'
import {GoOnPanel} from '../../parts/GoOn'
import {ComesBack, ItsTasks, ThisGroup, takeOut, type Group} from '../../parts/Group'
import {Live} from '../../parts/Live'
import {MergedNote, became} from '../../parts/Merge'
import {NextPanels} from '../../parts/Next'
import {Fold, MockupButton, PrLink, Report, RunPanels, SessionPanel, details, reported, runList, spent, type Part} from '../../parts/Report'
import {turn} from '../../parts/Running'
import {RoomPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {SentOn, useSent, type SentTask} from '../../parts/Sent'
import {TasksList, TriesPanel, taskLines} from '../../parts/Side'
import {StackPanel, StackTag} from '../../parts/Stack'
import {EditLink, MergeSwitch, PauseButton, Remove, Spinning, TaskButton, TaskRefusal, Tools, goOn, runWord, useNextTo} from '../../parts/TaskButtons'
import {doing, view} from '../../state'
import {find, member, membersOf, runsOf, type NeedRow, type Placed} from '../../tasks'
import {startTicking} from '../queue/ticked'

/** When a paused task goes on: what the program waits for now. */
function goesOn(t: Paused, queue: Queue, program: Program | null) {
  const list = running(queue), next = upNext(queue), soon = countdown(program)
  if (t.by_owner) return 'When you press “Run now”'
  if (!program?.auto) return program?.on ? 'When you press “Run now”, or switch autopilot on' : 'When you press “Run now”'
  if (list.length > 1) return 'After the tasks that run now'
  if (list.length || program.kind === 'running') return 'After the task that runs now'
  return !soon ? upper(program.text) : next?.id === t.id ? upper(soon) : t.waits ? null : `After “${next?.name}”`
}

const Sources = ({of}: {of: string[]}) => of.map((s, i) => <div key={i} className="mono">{/^https?:/.test(s) ? <Outside id={`source-${i}`} to={s} className="link">{s}</Outside> : s}</div>)
type Written = {after?: string[], stack?: boolean, sources?: string[], made_from?: string}
/** What only the task says of itself. */
const written = (t: Written): [string, ReactNode][] => [['Runs after', t.after?.length ? t.after.join(', ') + (t.stack ? ', without waiting for the merge' : '') : null], ['Sources', t.sources?.length ? <Sources of={t.sources} /> : null], ['Made from', t.made_from]]
const About = ({t, state, next}: {t: Item, state: ReactNode, next?: ReactNode}) => <Panel className="body"><Facts of={[['State', state], ['Goes on', next], ...(t.group ? [] : [['Repo', t.repo], ['Led by', t.led]] as [string, ReactNode][]), ...written(t)]} /></Panel>

/** What GitHub is asked about the task that was opened: by its own address, or by that of a task in it. */
function Asked({id}: {id: string}) {
  const asking = known.use('asking'), unasked = known.use('unasked'), inside = useQueue()?.inside, is = (asked: string) => !!asked && (asked === id || inside?.[asked] === id)
  return is(asking) ? <span className="small soft">Checking GitHub…</span> : is(unasked) ? <span className="small amber">GitHub can’t be read now, so this is how it was last seen</span> : null
}
type Leading = Parameters<typeof KindTag>[0]['t'] & {id: string, name: string, repo: string, led?: string, stacked?: string[]}
const Lead = ({t, word, tone, children}: {t: Leading, word: string, tone?: string, children?: ReactNode}) => <Panel className="lead stack">
  <div className="row"><Chip tone={tone}>{word}</Chip><KindTag t={t} /><StackTag t={t} /><span className="mono soft">{[t.repo, t.group ? '' : t.led].filter(Boolean).join(' · ')}</span><Asked id={t.id} /></div>
  <Title>{t.name}</Title>{children}</Panel>
const Said = ({text}: {text: string | undefined}) => text ? <p className="text" dir="auto">{text}</p> : null

/** The phases in the spec of a build, and the agents that work on each. */
function Phases({plan}: {plan: Plan | null | undefined}) {
  if (!plan) return null
  const numbered = plan.phases.filter(p => p.number !== null).length
  return <Panel><Head name="Phases">{numbered ? <Count>{numbered}</Count> : null}</Head>{plan.phases.length ? <ol className="lines">{plan.phases.map((p, i) => <li key={i} className="phase">
    <h3>{numbered ? <span className="n">{p.number}</span> : null}<span dir="auto">{p.name}</span></h3>
    <ul className={numbered ? 'agents indented' : 'agents'}>{p.agents.map((a, i) => <li key={i}><span className="grow" dir="auto">{a.work}</span><span className={`mono ${a.wrong ? 'red' : 'soft'}`}>{a.on}</span>
      {a.wrong ? <span className="warn small red">Fable 5.2 must not build. Change this in the spec.</span> : null}</li>)}</ul></li>)}</ol>
    : <p className="body soft">{plan.says}</p>}</Panel>
}

const Folded = ({t}: {t: Ran}) => <Fold of={t.from} name={t.name} what="clock" title={`Run of ${date(t.from)}, ${clock(t.from)}`} note={spent(t)}><Facts of={[['Ended', t.status === 'Running' ? '' : t.status], ['Changes', t.changed], ...runList(t)]} /></Fold>
/** Its runs that the nights still hold. Nothing without one. */
function useRan(id: string): Part | null {
  const all = runsOf(useNights(), id)
  return !all.length ? null : details(all.length > 1 ? all.map(t => <Folded key={`${t.from} ${t.task}`} t={t} />) : <Facts of={[['Changes', all[0].changed], ...runList(all[0])]} />, all.length)
}
function RanReport({id}: {id: string}) {
  return <Report of={id} parts={[useRan(id)]} />
}

/** A running task's two tabs: what it does now, and everything about it, each thing said once. Earlier runs are folded under that. */
function Tabs({t}: {t: Run}) {
  const all = runsOf(useNights(), t.id), now = all.find(r => r.status === 'Running'), nextTo = useNextTo(t), shown = view.use('tabs')[t.id] !== 'details'
  const said = useLive(t.session, shown)  // asked only while it is on the screen
  // The queue knows the run as soon as it starts. The nights add what it cost, how it was split and who it started.
  const run = {...now, repo: t.repo, from: t.from, to: now?.to ?? 0, status: 'Running', type: now?.type || t.type || '', lead: now?.lead || t.led || ''}
  return <Report of={t.id} parts={[t.session ? {what: 'now', name: 'Now', inside: <Live key={t.session} t={t} said={said} />} : null, {what: 'details', name: 'Details', inside: <>
    <Facts of={[['Started', `${date(t.from)}, ${clock(t.from)}, ${since(t.from)} ago${now?.by_hand ? ', by hand' : ''}`], ['Runs next to', nextTo], ...runList(run).filter(([name]) => name !== 'Ran'), ...written(t)]} />
    {all.filter(r => r !== now).map(r => <Folded key={`${r.from} ${r.task}`} t={r} />)}</>}]} />
}

/** What a group's screen has under its head. `fixed` is while it can't be changed. */
const Inside = ({t, fixed}: {t: Item | Run, fixed?: boolean}) => t.group ? <><ItsTasks t={t as Group} fixed={fixed} join={fixed || 'unfit' in t && t.unfit ? undefined : () => startTicking([t.id])} /><ComesBack t={t as Group} /></> : null
const Apart = ({t}: {t: Item}) => t.group ? <Small>Breaking up puts the {t.group.length} tasks back in line, where the group is. Nothing is removed.</Small> : null

/** Changes to it were sent: it is done, and its report is the one from before. */
function SentScreen({t}: {t: SentTask & Leading}) {
  const {state} = useSent(t), run = useRunning().find(r => r.id === t.id), ran = useRan(t.id)
  return <><Lead t={t} word={state} tone={state === 'Running' ? 'green' : 'soft'}><SentOn t={t} /><BrakeMeter session={run?.session} /></Lead><StackPanel t={t} /><Report of={t.id} parts={[...reported(t), ran]} /></>
}
function NeedScreen({t}: {t: NeedRow}) {
  const group = membersOf(t) ? t as unknown as Group : null, ran = useRan(t.id)
  return <><Lead t={t} word={t.kind}>{group ? <Said text={t.task_text} /> : null}</Lead><Panel className="alert body stack"><Needed n={t} own /></Panel><GoOnPanel t={t} /><StackPanel t={t} />
    {group ? <><ItsTasks t={group} stuck /><ComesBack t={group} /></> : null}<Report of={t.id} parts={[...reported(t), ran]} /></>
}
function RunScreen({t}: {t: Run}) {
  const list = useRunning()
  return <><Lead t={t} word={runWord(t)} tone="green"><Said text={t.task} /><div className="row">{t.pausing || t.stopping ? null : <Spinning id={t.id}>Running</Spinning>}<PauseButton t={t} /><MergeSwitch t={t} /><TaskRefusal id={t.id} /></div><BrakeMeter session={t.session} />
    <Small>{t.stopping ? 'It is being ended. Its work and its session are kept, and it then waits until you run it again.'
      : t.pausing ? `It pauses at its next step${t.group ? ', once the task it is on is done' : ''}. Agents it started finish first. ${t.asked ? 'It then waits until you run it again.' : 'It goes on by itself later, unless you keep it paused.'}`
      : `It can’t be changed while it runs. Pausing keeps its work, and it stays paused until you run it again.${goOn(list, t.id)}`}</Small></Lead>
    <Tabs t={t} /><Inside t={t} fixed /><Phases plan={t.plan} /></>
}
function PausedScreen({t, queue}: {t: Paused, queue: Queue}) {
  const program = useProgram()
  return <><Lead t={t} word="Paused" tone="soft"><Said text={t.task} /><Tools t={t} /><Beside t={t} /><Gone t={t} /></Lead><Inside t={t} fixed /><Phases plan={t.plan} /><About t={t} state={t.note} next={goesOn(t, queue, program)} /><RanReport id={t.id} /></>
}
function NextScreen({t, queue}: {t: Item, queue: Queue}) {
  const program = useProgram(), starting = !!doing.use('starting')[t.id], n = queue.tonight.findIndex(x => x.id === t.id) + 1, its = t.group ? turn(t, queue, program) : ''
  return <><Lead t={t} word={starting ? 'Starting' : `Next · number ${n}`} tone="soft"><Said text={t.task} /><Tools t={t} /><Beside t={t} /><Apart t={t} /></Lead><Inside t={t} /><Phases plan={t.plan} />
    <About t={t} state={starting ? 'Starting' : `Number ${n} in line${its ? `, ${its}` : ''}`} next={t.note ? 'In the session of its last run' : null} /><RanReport id={t.id} /></>
}
const WaitingScreen = ({t}: {t: Item}) => <><Lead t={t} word="Waiting" tone="soft"><Said text={t.task} /><Tools t={t} />{t.able ? <Beside t={t} /> : null}<Apart t={t} /></Lead><Inside t={t} /><Phases plan={t.plan} /><About t={t} state={t.note} /><RanReport id={t.id} /></>
function DoneScreen({t}: {t: (Placed & {kind: 'done'})['t']}) {
  const ran = useRan(t.id)
  return <><Lead t={t} word={became(t)} tone={{merged: 'purple', done: 'green'}[t.how] ?? 'soft'}>{t.built ? <p>{t.built}</p> : null}{t.pr ? <div className="row"><PrLink t={t} className={t.next?.length ? 'key' : 'act'} /><MockupButton t={t} /></div> : null}<MergedNote t={t} /></Lead>
    <StackPanel t={t} /><NextPanels t={t} /><Panel className="body"><Facts of={[['Repo', t.repo], ['Finished', `${date(t.at)}, ${t.by_itself ? 'merged by itself' : t.how}`]]} /></Panel><Report of={t.id} parts={[...reported(t), ran]} /></>
}

function Found({of: {kind, t}, queue}: {of: Placed, queue: Queue}) {
  const sent = queue.sent[t.id]
  if (sent && t.changes) return <SentScreen t={sent} />
  switch (kind) {
    case 'needs': return <NeedScreen t={t} />
    case 'running': return <RunScreen t={t} />
    case 'paused': return <PausedScreen t={t} queue={queue} />
    case 'next': return <NextScreen t={t} queue={queue} />
    case 'waiting': return <WaitingScreen t={t} />
    default: return <DoneScreen t={t} />
  }
}

/** A task that is in a group: it runs with that, but can be changed and taken out. */
function MemberScreen({of: {kind, t, m, n}}: {of: NonNullable<ReturnType<typeof member>>}) {
  const fixed = kind === 'running' || kind === 'paused', group = t as Group
  return <><Lead t={m} word="In a group" tone="soft"><Said text={m.task} /><div className="row"><To id="its-group" to={taskAt(t.id)} className="act">Open its group</To><EditLink t={m} className="key">Edit</EditLink>
    {fixed ? null : <><TaskButton what="out" t={m} onClick={() => takeOut(m, t)}>Take it out</TaskButton><Remove t={m} /></>}<TaskRefusal id={m.id} /></div>
    <Small>{fixed ? `It can’t be changed while its group ${kind === 'paused' ? 'is paused' : 'runs'}.` : 'It runs with its group, so it has no “Run now” of its own. Editing it gives the whole group a fresh start.'}</Small></Lead>
    <Panel className="body"><Facts of={[['State', <>Number {n + 1} of {group.group.length} in <To id="in-group" to={taskAt(t.id)} className="link">{t.name}</To></>], ['Repo', m.repo],
      ['Led by', group.led && <>{group.led}, as its group{m.led && m.led !== group.led ? <small>You set {m.led}. The worker is told, and may use that for an agent it gives this task to.</small> : null}</>],
      ['Runs after', m.after?.length ? m.after.join(', ') : null], ['Sources', m.sources?.length ? <Sources of={m.sources} /> : null], ['Made from', m.made_from]]} /></Panel></>
}

/** One of the owner's own sessions that they adopted. */
const OwnScreen = ({t}: {t: Adopted}) => <><Panel className="lead stack"><div className="row"><AdoptedState session={t.session} /><span className="chip blue">Adopted</span><span className="mono soft">{t.repo}</span><Asked id={t.id} /></div>
  <Title>{t.name}</Title><OwnFacts t={t} /></Panel><Panel className="body stack"><OwnParts t={t} /></Panel></>

const QUEUE: Crumb = ['Queue', '/queue']
export function Task() {
  const asked = useParams().id!, queue = useQueue(), nights = useNights(), checking = useChecking(), trouble = useTrouble(), part = find(queue, asked) ? null : member(queue, asked)
  if (part) return <Screen trail={[QUEUE, [part.t.name, taskAt(part.t.id)], [part.m.name, taskAt(asked)]]} side={<TasksList id={part.t.id} />}><MemberScreen of={part} /></Screen>
  const own = queue?.adopted?.find(t => t.id === asked)
  if (own) return <Screen trail={[QUEUE, [own.name, taskAt(asked)]]} side={<><TasksList id={asked} /><RoomPanel /></>}><OwnScreen t={own} /></Screen>
  // One that was done in a group is on its group's screen.
  const inside = queue?.inside[asked], id = !find(queue, asked) && inside && find(queue, inside) ? inside : asked
  const found = find(queue, id), ran = runsOf(nights, id), group = membersOf(found?.t) ? found!.t as Group : null
  const side = <>{group ? <ThisGroup t={group} fixed={['running', 'paused'].includes(found!.kind)} /> : null}<TriesPanel tries={found?.t.tries} /><RunPanels t={ran[0]} day /><SessionPanel runs={ran.length ? ran : running(queue).filter(t => t.id === id)} /><TasksList id={id} /></>
  if (queue && found) {
    const all = taskLines(queue).map(l => taskAt(l.t.id))
    return <Screen trail={[QUEUE, [found.t.name, taskAt(id)]]} lines={{all, at: all.indexOf(taskAt(id))}} side={side}><Found of={found} queue={queue} /></Screen>
  }
  if (checking) return <Screen trail={[QUEUE, ['A task', taskAt(id)]]} side={side}><Reading what="Looking for this task">Reading the queue…</Reading></Screen>
  return <Screen trail={[QUEUE, ['Not found', taskAt(id)]]} side={side}>{trouble ? <Wrong>The queue can’t be read now, so this task can’t be found.</Wrong>
    : <Wrong more={nights?.[0] ? <To id="latest" to={nightAt(nights[0])} className="key">See the latest night</To> : null}>That task isn’t in the queue any more. It was removed, or finished a while ago.</Wrong>}</Screen>
}
