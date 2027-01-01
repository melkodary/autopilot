// The brake's screen: the last hour of each session, live, as a graph and as a table.
import {useState, type Dispatch, type SetStateAction} from 'react'
import {useBrakeReading} from '../../api/queries'
import type {Brake as Answer} from '../../api/server'
import {clock, several} from '../../lib/text'
import {Head, Panel, Small, Title, To} from '../../parts/Basics'
import {BrakeDoes, dollars, isClose, isStopped, toneOf} from '../../parts/Brake'
import {Icon} from '../../parts/Icon'
import {AllSettings} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {Graph, HOUR, MINUTE, fine, valueAt, type Lined, type Pointing} from './Graph'
import s from './Brake.module.css'

const NAMES = 6

/** The session in colour, in words. */
function Said({brake, of: x}: {brake: Answer, of: Lined}) {
  const stopped = isStopped(x), used = x.used === null ? '' : dollars(x.used)
  const from = x.helped === null || !x.used || x.used < 1 ? '' : x.agents && x.helped > x.used / 2 ? `Most of it came from its ${several(x.agents, 'subagent')}: ${dollars(x.helped)} of the ${used}` : 'Most of it came from the session itself'
  return <div className="body stack"><div className="row"><h2 className="grow" title={x.name} dir="auto">{x.name}</h2><span className={`chip ${stopped ? 'red' : isClose(brake, x) ? 'amber' : 'green'}`}>{stopped ? 'Stopped' : isClose(brake, x) ? 'Close' : 'Not close'}</span></div>
    <p className="row" style={{alignItems: 'baseline'}}>{used ? <span className="percent">{used}</span> : null}
      <span className="soft">{!stopped ? `of ${dollars(brake.limit)} in the last 10 minutes` : `${used ? 'in 10 minutes, when it' : 'It'} was stopped at ${clock(x.stopped!)}`}</span></p>
    {from ? <p>{from}</p> : null}
    <Small>A line shows what a session used in the 10 minutes before each moment, at API prices. It falls again once that is more than 10 minutes ago.</Small></div>
}

type Kept<T> = [T, Dispatch<SetStateAction<T>>]
/** What was chosen and pointed at. It holds until the screen is left, also while the brake can't be read. */
type Chosen = {session: Kept<string>, names: Kept<boolean>, table: Kept<boolean>, pointing: Pointing}

function Table({brake, all, kept: [open, setOpen]}: {brake: Answer, all: Lined[], kept: Kept<boolean>}) {
  const times = [0, 1, 2, 3, 4, 5, 6].map(i => brake.at - HOUR + i * 10 * MINUTE)
  return <details className="part" open={open} onToggle={e => setOpen(e.currentTarget.open)}><summary className="fold" id="brake-table"><h2>The last hour as a table</h2><Icon what="fold" /></summary>
    <div className={s.wide} id="brake-rows" tabIndex={0} role="group" aria-label="The last hour as a table"><table><thead><tr><th scope="col">Time</th>{all.map(x => <th key={x.session} scope="col"><span className="clamp" title={x.name} dir="auto">{x.name}</span></th>)}</tr></thead>
      <tbody>{times.map((t, i) => <tr key={i}><td>{clock(t)}</td>{all.map(x => <td key={x.session}>{fine(valueAt(x.points, t))}</td>)}</tr>)}</tbody></table></div></details>
}

function Hour({brake, all, kept}: {brake: Answer, all: Lined[], kept: Chosen}) {
  const [chosen, choose] = kept.session, [names, showNames] = kept.names, on = all.find(x => x.session === chosen) ?? all[0]
  const some = names ? all : all.filter((x, i) => i < NAMES || x === on)  // the first six, and the one in colour wherever it is
  return <Panel><Head name="The last hour"><span className="push soft">Live</span></Head><Said brake={brake} of={on} /><Graph brake={brake} all={all} on={on} pointing={kept.pointing} />
    <div className={s.keys} role="group" aria-label="Which session is in colour">{some.map(x => <button key={x.session} type="button" id={`of-${x.session}`} aria-pressed={x === on} onClick={() => choose(x.session)}><i /><span dir="auto">{x.name}</span>
      <span className={`mono ${toneOf(brake, x)}`}>{isStopped(x) ? 'Stopped' : dollars(x.used ?? 0)}</span></button>)}
      {all.length > NAMES ? <button type="button" id="quieter" aria-expanded={names} onClick={() => showNames(!names)}>{names ? 'Show fewer' : `${all.length - some.length} quieter`}</button> : null}</div>
    <Table brake={brake} all={all} kept={kept.table} /></Panel>
}

function Shown() {
  const {brake, failed, lines} = useBrakeReading(true), all = (brake?.sessions ?? []).filter((x): x is Lined => !!x.points?.length)
  const kept: Chosen = {session: useState(''), names: useState(false), table: useState(false), pointing: useState<number | null>(null)}
  if (!brake) return <p>{failed ? 'This can’t be read now. It is tried again by itself.' : 'Reading the brake…'}</p>
  if (!lines) return <p className="soft">Reading the last hour…</p>
  return all.length ? <Hour brake={brake} all={all} kept={kept} /> : <p>No {brake.watching ? 'session' : 'task'} used anything in the last hour.</p>
}
const ToStats = () => <Panel><To id="stats-open" to="/stats" className="line soft"><span className="grow">The last 30 days, in the statistics</span><Icon what="go" /></To></Panel>

export const Brake = () => <Screen trail={[['Room to run', '/room'], ['Brake', '/brake']]} side={<><BrakeDoes lines /><AllSettings /><ToStats /></>}><Title>Brake</Title><Shown /></Screen>
