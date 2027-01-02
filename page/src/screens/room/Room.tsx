// Room to run: how much of your Claude plan is used, where tasks stop starting and pause, and the brake.
import {useEffect, useState} from 'react'
import {countdown, upNext, useBrake, useProgram, useQueue, useRunning, useUsage} from '../../api/queries'
import {commitMark, useSetting} from '../../api/settings'
import type {Usage} from '../../api/server'
import {several} from '../../lib/text'
import {Panel, Title, To} from '../../parts/Basics'
import {Bar, BrakeDoes, dollars, isClose, isStopped, lately, toneOf, wordOf} from '../../parts/Brake'
import {Icon} from '../../parts/Icon'
import {UNSAVED} from '../../parts/Quick'
import {AllSettings, Meter, PAUSE, START, isLast, missing, useMarksOf, type Limit} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {doing, drafts} from '../../state'
import css from './Room.module.css'

/** Whether a task may start now, and if not, what holds it. Green only while the next one counts down or a task runs. */
function useMay(): [tone: string, says: string, why: string] | null {
  const queue = useQueue(), program = useProgram(), usage = useUsage(), list = useRunning()
  if (!program || !usage) return null
  // The limits that hold new tasks back now. The Fable one only counts while a task that uses Fable is next.
  const full = usage.limits.filter(l => l.warning && (l.key !== 'fable' || queue?.fable_next)), many = list.length > 1, them = many ? 'them' : 'it', next = upNext(queue), why = program.text ? `${program.text}.` : ''
  if (list.length) return ['green', many ? `${list.length} tasks run now` : 'A task runs now', `${program.auto ? `The next one starts by itself after ${them}${usage.plan === false ? '' : ', if every limit is still below its amber mark'}.` : `Nothing starts by itself after ${them}.`} “Run now” on a task starts it next to ${them}.`]
  if (!program.on) return ['soft', 'Nothing starts by itself', 'Autopilot is not set up to start tasks. “Run now” on a task still starts it.']
  if (!program.auto) return ['soft', 'Nothing starts by itself', `${why || 'Autopilot is switched off.'} “Run now” on a task still starts it.`]
  if (full.length) return ['amber', 'No new task starts now', full.map(l => l.warning).join(' ')]
  if (program.kind !== 'waiting') return ['soft', 'Nothing starts now', why]
  if (!next) return ['soft', 'Nothing is next', why]
  if (countdown(program)) return ['green', 'A new task may start', `The next one, ${next.name}, starts ${countdown(program)}.`]
  return ['soft', 'The next task waits', why]
}
function May() {
  const now = useMay()
  return now && <Panel className="body stack"><p className="row"><span className={`dot ${now[0]}`} /><b style={{fontWeight: 600}}>{now[1]}</b></p>{now[2] ? <p className="soft">{now[2]}</p> : null}</Panel>
}

/** A mark on the card of a limit. It is sent when it is left, or with Enter. */
function MarkField({of, name, className = ''}: {of: string, name: string, className?: string}) {
  const s = useSetting(of), id = `mark-${of}`, typed = drafts.use('marks')[of], problem = doing.use('notSaved')[of]
  useEffect(() => () => commitMark(of), [of])  // going to another screen leaves it too
  return s ? <label className="mark-field"><i className={`mark-of ${className}`} /><span className="soft">{name}</span>
    <input id={id} type="text" inputMode="numeric" autoComplete="off" className="mono" disabled={s.unsaved} value={typed ?? String(s.value ?? '')} aria-describedby={problem ? `${id}-problem` : undefined}
      onChange={e => drafts.put('marks', of, e.target.value)} onKeyDown={e => { if (e.key === 'Enter') commitMark(of) }} onBlur={() => setTimeout(() => { if (document.activeElement?.id !== id) commitMark(of) })} /><span className="soft">%</span>
    {s.unsaved ? <span className="small amber">{UNSAVED}</span> : null}</label> : null
}
function Problem({of}: {of: string | undefined}) {
  const problem = doing.use('notSaved')[of ?? '']
  return problem ? <p className="small red" role="alert" id={`mark-${of}-problem`}>{problem}</p> : null
}

function Card({l}: {l: Limit}) {
  const {stop, pause} = useMarksOf(l), start = useSetting(START[l.key] ?? '')
  const [tone, says] = pause && l.used >= pause ? ['red', 'A running task pauses'] : l.used < stop ? ['green', 'Room for new tasks'] : ['amber', l.key === 'fable' ? 'No task that uses Fable starts' : 'No new task starts']
  return <Panel className="lead stack"><div className="row"><h2 className="grow">{l.name}</h2><span className={`chip ${tone}`}>{says}</span></div>
    <p className="row" style={{alignItems: 'baseline'}}><span className="percent">{`${l.used}%`}</span><span className="soft">{`used${l.resets ? ` · resets ${l.resets}` : ''}`}</span></p>
    <Meter l={l} className="thick" />
    <div className="row marks">{start ? <MarkField of={START[l.key]} name="Start below" /> : <span className="soft"><i className="mark-of" />{`Starts below ${l.stop}%`}</span>}
      {PAUSE[l.key] ? <MarkField of={PAUSE[l.key]} name="Pause at" className="pause" /> : <span className="small soft">A running task is not paused for this limit.</span>}</div>
    <Problem of={START[l.key]} /><Problem of={PAUSE[l.key]} /></Panel>
}

const MOST = 6
/** What the brake does, and a bar for each session. */
function Brakes() {
  const brake = useBrake(), [every, showEvery] = useState(false)
  if (!brake) return null
  const all = lately(brake), [chip, says] = all.some(isStopped) ? ['red', 'Stopped a session'] : all.some(s => isClose(brake, s)) ? ['amber', 'One is close'] : ['green', 'Nothing is close'], limit = dollars(brake.limit)
  return <Panel className={css.card}><div className="lead stack"><div className="row"><h2 className="grow">Brake</h2><span className={`chip ${chip}`}>{says}</span></div>
    <p className="soft">{`Stops a session that uses ${limit} of tokens within 10 minutes, at API prices and with its subagents. It is for a runaway, and looks at each session alone.`}</p>
    <div><To id="brake-hour" to="/brake" className="key">See the last hour<Icon what="go" /></To></div></div>
  {all.length ? <ul className="brakes">{all.slice(0, every ? all.length : MOST).map(s => <li key={s.session}><p className="braked"><b className="grow" title={s.name} dir="auto">{s.name}</b><span className="small soft">{[s.task === null ? 'Your session' : 'Task', s.agents ? several(s.agents, 'subagent') : ''].filter(Boolean).join(' · ')}</span>
    <span className={`mono ${toneOf(brake, s)}`}>{isStopped(s) ? wordOf(s) : `${wordOf(s)} of ${limit}`}</span></p><Bar brake={brake} s={s} thick="thick" /></li>)}</ul> : <p className="foot-note soft">No session used anything in the last 10 minutes.</p>}
  {all.length > MOST ? <p className="foot-note"><button className="link" id="brake-all" aria-expanded={every} onClick={() => showEvery(!every)}>{every ? 'Show fewer' : `Show ${all.length - MOST} quieter`}</button></p> : null}</Panel>
}

const None = ({usage}: {usage: Usage | null}) => <Panel className="body"><p>{usage && usage.plan !== false ? 'Usage unknown. Claude Code can’t say it now, and there is no reading from a last run.' : missing(usage)}</p></Panel>
export function Room() {
  const usage = useUsage()
  return <Screen trail={[['Room to run', '/room']]} side={<><May /><BrakeDoes /><AllSettings /></>}>
    <div className="stack"><Title>Room to run</Title>{usage?.plan === false ? null : <p className="soft">How much of your Claude plan is used. No new task starts past the <span className="amber">amber</span> mark, and a running task pauses at the <span className="red">red</span> one.</p>}
      {isLast(usage) ? <p>{`Can’t read your usage now. This is from the last run, ${usage!.saved}.`}</p> : null}</div>
    {missing(usage) ? <None usage={usage} /> : usage!.limits.map(l => <Card key={l.key} l={l} />)}<Brakes /></Screen>
}
