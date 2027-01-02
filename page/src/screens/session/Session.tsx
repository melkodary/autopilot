// The screen of a whole session. New steps are added every 5 seconds while it works, and what you unfolded, selected or focused stays.
import {Fragment, memo, useEffect, useLayoutEffect, useRef, type ReactNode} from 'react'
import {useParams} from 'react-router'
import {running, useChecking, useNights, useQueue} from '../../api/queries'
import type {Agent, Break, Entry, Ran, Run} from '../../api/server'
import {nightAt, sessionAt, taskAt, type Crumb} from '../../lib/place'
import {SECRETS, clock, date, lasted, several} from '../../lib/text'
import {Head, Line, List, Panel, Small, Title, To, Wrong} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {copied} from '../../parts/Report'
import {Screen} from '../../parts/Screen'
import {find, member, runsOf} from '../../tasks'
import {ASK, viewOf, type Whole} from './whole'
import s from './Session.module.css'

const short = (id: string) => id.length > 12 ? `${id.slice(0, 4)}…${id.slice(-4)}` : id
const HOW = {cut: 'didn’t finish', held: 'goes on after the pause', running: '', passed: '', failed: 'failed'}
const ended = (x: Entry) => [HOW[x.how!], x.took === null ? '' : lasted(x.took!)].filter(Boolean).join(' · ')
/** How long it took, or how it ended. Nothing takes no room. */
const Took = ({children, red}: {children: string, red?: boolean}) => children ? <span className={`mono soft took ${red ? 'red' : ''}`}>{children}</span> : null
const Time = ({at}: {at: number}) => <time className="mono soft">{clock(at)}</time>

const NOTES: Partial<Record<keyof typeof HOW, string>> = {running: 'What came back shows when it ends.', held: 'It has no result yet: the task paused at it, and goes on with it.', cut: 'It has no result: it was stopped before it ended.'}

/** What is under a step once it is unfolded. */
function Inside({v, x, task}: {v: Whole, x: Entry, task: string}) {
  const one = v.inside(x.n), said = one.use('said'), parts = one.use('parts'), how = one.use('how'), trouble = one.use('trouble')
  if (said === undefined) return <Small>Reading it…</Small>
  if (!said) return <Small>This can’t be read now. Fold it and try again in a moment.</Small>
  const note = said.not_run ? 'It never ran: the task paused before it began.' : how && NOTES[how]
  return <>{said.parts.map((p, i) => {
    const shown = parts[i] ?? p
    return [shown.name ? <p key={`name-${i}`} className="label">{shown.name}</p> : null,
      shown.text ? <pre key={`text-${i}`} className="code" tabIndex={0} dir="auto" aria-label={shown.name || undefined}>{shown.text}</pre> : <p key={`none-${i}`} className="small soft">Nothing</p>,
      shown.more ? <button key={`more-${i}`} className="key pill" onClick={() => v.look(x.n, i)}>{shown.lines ? `Show the other ${several(shown.lines, 'line')}` : 'Show the rest'}</button> : null,
      shown.cut ? <p key={`cut-${i}`} className="small soft">This is as much of it as the page shows.</p> : null]
  })}{note ? <Small>{note}</Small> : null}{x.report && !v.asks.agent ? <p><To id={`report-${x.n}`} to={task} className="link">Read it on the task’s screen</To></p> : null}
  {trouble ? <p className="small red" role="alert">{trouble}</p> : null}</>
}

/** A line that unfolds: a step, or what it was told. */
function Fold({v, x, first, task}: {v: Whole, x: Entry, first: boolean, task: string}) {
  const open = v.inside(x.n).use('open')
  return <details className="entry" data-n={x.n} open={open} onToggle={e => v.unfold(x.n, e.currentTarget.open)}><summary><Icon what="go" className="turn" /><Time at={x.at} />
    <span className="grow" dir="auto">{x.kind === 'step' ? x.line : !first ? 'What it was told next' : v.asks.agent ? 'What it was asked' : 'The task it was given'}</span>
    <Took red={x.how === 'failed'}>{x.kind === 'step' ? ended(x) : ''}</Took><span className="chip green live" hidden={x.how !== 'running'}>Running</span></summary>
    <div className={s.inside}>{open || v.inside(x.n).get('said') ? <Inside v={v} x={x} task={task} /> : null}</div></details>
}

/** A step that started a subagent, which opens that one's own view. */
const Started = ({v, x, a}: {v: Whole, x: Entry, a: Agent}) => <To id={`agent-${a.id}`} to={sessionAt(v.asks.id, a.id)} className="entry" data-n={x.n}><span className={s.blank} /><Time at={x.at} />
  <span className="grow"><b dir="auto">{a.role}</b><span className="soft">{` · ${['a subagent', a.on, `${several(a.steps, 'step')}${a.how === 'working' ? ' so far' : ''}`].filter(Boolean).join(' · ')}`}</span></span>
  <Took>{a.how === 'working' ? '' : a.how === 'cut' ? HOW.cut : lasted(a.took)}</Took><span className="chip green live" hidden={a.how !== 'working'}>At work</span><Icon what="go" /></To>

/** A step. The subagent it started may be there only later. What is unfolded waits with that. */
function Step({v, x, task}: {v: Whole, x: Entry, task: string}) {
  const before = useRef<Entry>(null), agent = useRef<Agent>(null), focused = useRef(false)
  if (before.current !== x) {
    before.current = x
    if (x.agent && (agent.current || !v.inside(x.n).get('open'))) {
      if (!agent.current) focused.current = !!document.activeElement?.closest(`#log details[data-n="${x.n}"]`)
      agent.current = x.agent
    }  // without one, its file can't be read right now
  }
  const a = agent.current
  useLayoutEffect(() => {
    if (a && focused.current) document.querySelector<HTMLElement>(`#log a[data-n="${x.n}"]`)?.focus({preventScroll: true})
    focused.current = false
  }, [!a])
  return a ? <Started v={v} x={x} a={a} /> : <Fold v={v} x={x} first={false} task={task} />
}

const Row = memo(({v, x, first, task}: {v: Whole, x: Entry, first: boolean, task: string}) => x.kind === 'text' ? <div className="entry wrote" data-n={x.n}><p className="mono soft">{clock(x.at)} · It wrote</p><p className="text" dir="auto">{x.text}</p></div>
  : x.kind === 'thought' ? <div className="entry" data-n={x.n}><span className={s.blank} /><Time at={x.at} /><span className="grow soft">Thought about it</span><span className="mono soft took">{lasted(x.took!)}</span></div>
    : x.kind === 'step' ? <Step v={v} x={x} task={task} /> : <Fold v={v} x={x} first={first} task={task} />)

/** Where the session stood still, in words. */
function stood(b: Break) {
  const day = (at: number) => date(at) === date(b.at ?? b.on!) ? '' : `${date(at)}, `, at = b.at ? ` at ${clock(b.at)}` : ''
  const on = b.on ? `It went on at ${day(b.on)}${clock(b.on)}` : ''
  if (b.sent) return `It ended${at}. ${on}${b.sent === 'conflict' ? ', to resolve the conflicts of its PR' : `, with the ${several(b.sent, 'change')} you sent`}.`
  return `${b.how === 'paused' ? 'Paused' : 'It stopped'}${at}${b.why ? `, because ${b.why}` : ''}. ${on ? `${on}.` : b.waits ? 'It hasn’t gone on yet.' : 'It didn’t go on in this session.'}`
}

/** All of its lines that show, with the pauses between them. */
function Log({v, task}: {v: Whole, task: string}) {
  const items = v.use('items'), breaks = v.use('breaks'), from = v.use('from'), only = v.use('only'), made = v.use('made'), first = items.find(i => i.kind === 'task')
  const still = (at: number | null) => breaks.map((b, i) => b.before >= from && (at === null ? b.before >= items.length : b.before === at) ? <p key={`still-${i}`} className="still small soft">{stood(b)}</p> : null)
  return <div className={`${s.log} ${only ? s.only : ''}`} data-log="">{items.slice(from).map(x => <Fragment key={`${made}-${x.n}`}>{still(x.n)}<Row v={v} x={x} first={x === first} task={task} /></Fragment>)}{still(null)}</div>
}

/** The session, oldest first. */
function Lines({v, name, meta, command, task}: {v: Whole, name: string, meta: string, command: string | undefined, task: string}) {
  const items = v.use('items'), from = v.use('from'), only = v.use('only'), live = v.use('live'), all = v.use('news')
  const hidden = items.slice(0, from), steps = hidden.filter(x => x.kind === 'step').length, news = all.filter(x => !only || x.kind === 'text'), fresh = news.filter(x => x.kind === 'step').length
  return <><div className={`stack ${s.top}`}><Title>{name}</Title><p className="soft">{meta}</p>
    <div className="row"><button className="key pill" id="every" aria-pressed={!only} onClick={() => v.set({only: false})}>Everything</button><button className="key pill" id="only" aria-pressed={only} onClick={() => v.set({only: true})}>Only what it wrote</button>
      {command ? <button className="key pill push" id="copy-command" onClick={() => copied(command)}>Copy the command to open a copy</button> : null}</div></div>
  <Panel id="log" aria-label="The session, oldest first">
    <button className={s.earlier} id="earlier" hidden={!hidden.length} onClick={() => v.earlier()}>{!hidden.length ? '' : only || !steps ? 'Show what came before these' : `Show the ${several(steps, 'step')} before these`}</button>
    <Log v={v} task={task} />
    {only && !items.slice(from).some(x => x.kind === 'text') ? <p className="secrets small soft">It wrote nothing yet.</p> : null}
    <div className="secrets stack">{live ? <Small>It looks for new steps every 5 seconds, and follows while you are at the end.</Small> : null}<p className="small soft">{SECRETS} Claude Code doesn’t keep what it thought, only for how long.</p></div></Panel>
  <div className={s.newer}><button className="act pill" id="news" hidden={!news.length} onClick={() => v.end()}>{!news.length ? '' : fresh ? several(fresh, 'new step') : 'It wrote more'}</button></div></>
}

/** The runs of this session, the latest first, and where that is on the page: under its task while the queue shows that, else under its night. */
export function usePlace(id: string) {
  const queue = useQueue(), nights = useNights()
  const all = (nights ?? []).flatMap(night => night.tasks.map((t, i) => ({t, night, n: i + 1}))).filter(r => r.t.session === id).sort((a, b) => b.t.from - a.t.from)
  const now = running(queue).find(t => t.session === id), run: Ran | Run | undefined = all[0]?.t ?? now, task = all[0]?.t.task ?? now?.id, part = find(queue, task) ? null : member(queue, task), name = find(queue, task)?.t.name
  const trail: Crumb[] = !run ? [['Queue', '/queue']] : name ? [['Queue', '/queue'], [name, taskAt(task!)]]
    : part ? [['Queue', '/queue'], [part.t.name, taskAt(part.t.id)], [part.m.name, taskAt(task!)]]
      : all.length ? [[all[0].night.label, nightAt(all[0].night)], [`Task ${all[0].n} of ${all[0].night.tasks.length}`, nightAt(all[0].night, all[0].n)]] : [['Queue', '/queue']]
  return {run, trail, command: now?.command || run?.command, kept: now?.kept || run?.kept, runs: !!now, sessions: [...new Map((task ? runsOf(nights, task) : []).filter(t => t.session).map(t => [t.session, t])).values()]}
}

/** Reads it while it is on the screen. */
function useReading(v: Whole, runs: boolean) {
  const now = useRef(runs)
  now.current = runs
  useEffect(() => {
    v.shown = true
    void v.ask()
    // A task that paused goes on in the same session, so one that ended is asked for again once it runs.
    const works = () => !document.hidden && (v.get('live') || ['', 'starting'].includes(v.get('state')) || now.current)
    const ask = () => { if (works()) void v.ask() }, seen = () => v.seen(), each = setInterval(() => { if (Date.now() - v.asked >= ASK - 500) ask() }, 1000)
    document.addEventListener('visibilitychange', ask)
    addEventListener('scroll', seen, {passive: true})
    return () => {
      v.shown = false
      clearInterval(each)
      document.removeEventListener('visibilitychange', ask)
      removeEventListener('scroll', seen)
    }
  }, [v])
}

const Says = ({name, children}: {name: string, children?: ReactNode}) => <div className="stack"><Title>{name}</Title>{children}</div>
/** What is said while there is nothing to show of it. */
function Without({v, back, command}: {v: Whole, back: ReactNode, command: string | undefined}) {
  const state = v.use('state'), checking = useChecking()
  if (state === 'unknown') return <Wrong more={back}>{v.asks.agent ? 'This session has no such subagent.' : 'No worker had a session with this ID. Your own sessions can’t be opened here.'}</Wrong>
  if (state === 'gone') return <><Says name="This session is gone"><p>Claude Code deleted it. It keeps a session for 30 days, unless you set another time. The task’s report and its PR are still there.</p></Says>{back ? <div className="row">{back}</div> : null}</>
  if (state === 'unread') return <><Says name="This session can’t be read" /><Panel className="body stack"><p>Claude Code may have changed how it keeps its sessions.{command ? ' You can still open a copy of it there.' : ''}</p>
    {command ? <div className="row"><button className="key pill" id="copy-command" onClick={() => copied(command)}>Copy the command to open a copy</button></div> : null}</Panel></>
  return state === 'starting' ? <Says name="It is starting"><p className="soft">Its first steps show here soon.</p></Says> : <Says name="Reading the session…"><p className="soft">{checking ? 'Reading the queue…' : ''}</p></Says>
}

/** Who worked in it. */
function Who({v}: {v: Whole}) {
  const {id, agent} = v.asks, all = v.use('all')
  return <List name="Who worked in it"><Line id="who-worker" to={sessionAt(id)} on={!agent}><span className="grow">The worker</span><span className="mono soft">{several(all, 'step')}</span></Line>
    {v.use('agents').map(a => <Line key={a.id} id={`who-${a.id}`} to={sessionAt(id, a.id)} on={a.id === agent}><span className="grow" dir="auto">{a.role}<span className="soft">{[a.on, {ended: 'ended', cut: 'cut off', working: ''}[a.how]].filter(Boolean).map(w => ` · ${w}`).join('')}</span></span>
      <span className="mono soft">{a.steps}<span className="sr">{a.steps === 1 ? ' step' : ' steps'}</span></span></Line>)}</List>
}

export function Session() {
  const {id, agent = ''} = useParams() as {id: string, agent?: string}, v = viewOf(id, agent), {run, trail, command, kept, runs, sessions} = usePlace(id), state = v.use('state'), agents = v.use('agents'), steps = v.use('steps'), live = v.use('live')
  useReading(v, runs)
  const its = agents.find(a => a.id === agent), name = run?.name, others = sessions.filter(t => t.session !== id)
  const meta = (agent ? [name ? `A subagent of ${name}` : 'A subagent', its?.on] : [name, short(id)]).concat(`${several(steps, 'step')}${live ? ' so far' : ''}`, !agent && kept ? `kept until about ${date(kept)}` : '').filter(Boolean).join(' · ')
  // All sessions of the task, the latest first, so that the arrow keys go through them in the same order from each.
  const mine = [sessionAt(id), ...agents.map(a => sessionAt(id, a.id))], all = sessions.length ? sessions.flatMap(t => t.session === id ? mine : [sessionAt(t.session)]) : mine
  const side = <>{state === 'there' ? <Who v={v} /> : null}
    {command ? <Panel><Head name="Open a copy in Claude Code" /><div className="body stack"><pre className="code" tabIndex={0} aria-label="The command">{command}</pre>
      <Small>It opens a copy in plan mode, never the session itself, so the task can still go on.</Small></div></Panel> : null}
    {!run ? null : others.length ? <List name="This task’s other sessions">{others.map(t => <Line key={t.session} id={`other-${t.session}`} to={sessionAt(t.session)}><span className="grow">{date(t.from)}, {clock(t.from)}</span><span className="small soft">{t.status}</span></Line>)}</List>
      : <Panel><Head name="This task’s other sessions" /><p className="body small soft">None. A retry would have one of its own.</p></Panel>}</>
  const up = trail.at(-1)![1]!, role = its?.role || 'A subagent', levels: Crumb[] = [...trail, ['Session', sessionAt(id)], ...agent ? [[role, sessionAt(id, agent)] as Crumb] : []]
  return <Screen trail={levels} side={side} lines={{all, at: all.indexOf(sessionAt(id, agent))}}>{state === 'there' ? <Lines key={`${id}/${agent}`} v={v} name={agent ? role : 'Everything it wrote and ran'} meta={meta} command={command} task={up} />
    : <Without v={v} command={command} back={trail.length > 1 ? <To id="back" to={up} className="key">Back to the task</To> : null} />}</Screen>
}
