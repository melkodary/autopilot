// Statistics: the brake in the last 30 days, as a dot for each session and a list of those that were stopped or came closest.
import {useState, type PointerEvent} from 'react'
import {useQueue, useStats} from '../../api/queries'
import type {Past, Stats as Answer} from '../../api/server'
import {graphKey, lines, step, useGraph} from '../../hooks/useGraph'
import {taskAt} from '../../lib/place'
import {day, several} from '../../lib/text'
import {Panel, Title, To} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {Screen} from '../../parts/Screen'
import {find, member} from '../../tasks'

const DAY = 864e5, CLOSEST = 3
// Rounded down, as everywhere else. Only "never used more than" is rounded up, or it would not be true.
const dollars = (v: number | null) => v === null ? '–' : `$${Math.floor(v)}`
const fine = (v: number) => `$${(Math.floor(v * 10) / 10).toFixed(1)}`

function Row({s, limit}: {s: Past, limit: number}) {
  const queue = useQueue(), over = !s.stopped && (s.used ?? 0) >= limit  // it went over and wasn't stopped
  const inside = <><span className={`kind ${s.stopped ? 'red' : over ? 'amber' : 'soft'}`}>{s.stopped ? 'Stopped' : over ? 'Over' : 'Close'}</span>
    <span className="grow"><b dir="auto">{s.name}</b><span className="under small soft">{[s.task === null ? 'Your session' : 'Task', s.agents ? several(s.agents, 'subagent') : '', s.then].filter(Boolean).join(' · ')}</span></span>
    <span className="mono">{dollars(s.used)}</span><span className="mono soft">{day(s.at)}</span></>
  return <li>{s.task !== null && (find(queue, s.task) || member(queue, s.task)) ? <To id={`past-${s.session}`} to={taskAt(s.task)} className="line">{inside}<Icon what="go" /></To> : <div className="line">{inside}</div>}</li>
}

/** A dot for each session, and a cross for one that was stopped. */
function Dots({stats}: {stats: Answer}) {
  const {box, wide} = useGraph(), [picked, pick] = useState<string | null>(null)  // the session that is pointed at
  const high = 240, top = 14, low = high - 26, right = 10, from = stats.at - stats.days * DAY, shown = stats.sessions.filter((s): s is Past & {used: number} => s.used !== null).sort((a, b) => a.at - b.at)
  const most = Math.max(stats.limit * 1.2, ...shown.map(s => s.used * 1.08)), left = 16 + 7.3 * `$${Math.floor(most)}`.length
  const x = (ms: number) => +(left + Math.max(0, ms - from) / (stats.days * DAY) * (wide - left - right)).toFixed(1), y = (v: number) => +(low - v / most * (low - top)).toFixed(1), across = (v: number) => `M${left} ${y(v)}H${wide - right}`
  const dots = shown.map(s => ({s, x: x(s.at), y: y(s.used)})), on = dots.find(d => d.s.session === picked)

  /** The nearest dot, if one is near. */
  function point(e: PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect(), far = (d: {x: number, y: number}) => Math.hypot(d.x - (e.clientX - r.left), d.y - (e.clientY - r.top))
    const near = dots.reduce<typeof dots[number] | null>((best, d) => !best || far(d) < far(best) ? d : best, null)
    pick(near && far(near) < 24 ? near.s.session : null)
  }
  /** Left and right go from one dot to the next. */
  const next = (by: number) => (now: string | null) => {
    const n = dots.findIndex(d => d.s.session === now), all = dots.length
    return all ? dots[n < 0 ? by < 0 ? all - 1 : 0 : Math.max(0, Math.min(all - 1, n + by))].s.session : now
  }
  return <div className="graph" ref={box}>
    <svg id="past" tabIndex={0} role="img" viewBox={wide ? `0 0 ${wide} ${high}` : undefined} onPointerMove={point} onPointerDown={point} onPointerLeave={e => { if (document.activeElement !== e.currentTarget) pick(null) }} onBlur={() => pick(null)} onKeyDown={e => {
      const by = graphKey(e, picked !== null)
      if (by !== null) pick(by ? next(by) : null)
    }} aria-label={`The most each of ${several(shown.length, 'session')} used in any 10 minutes, by day. The arrow keys go from one to the next. Those that were stopped, and those that came closest, are in the list below.`}>{wide ? <>
      {lines(most, step(most, 4), v => Math.abs(y(v) - y(stats.limit)) > 14).map(v => <g key={v}><path className="grid" d={across(v)} /><text x={left - 8} y={y(v) + 4} textAnchor="end">${v}</text></g>)}
      <path className="limit" d={across(stats.limit)} /><text x={left - 8} y={y(stats.limit) + 4} textAnchor="end">{dollars(stats.limit)}</text><text className="limit-is" x={left + 4} y={y(stats.limit) - 8}>The limit</text>
      {(wide < 460 ? [30, 15] : [30, 22, 15, 7]).map(ago => <text key={ago} x={x(stats.at - ago * DAY)} y={high - 6} textAnchor={ago === 30 ? 'start' : 'middle'}>{day(stats.at - ago * DAY)}</text>)}<text x={wide - right} y={high - 6} textAnchor="end">today</text>
      {/* The crosses last, so that they lie on top. */}
      {[...dots].sort((a, b) => Number(a.s.stopped) - Number(b.s.stopped)).map(d => d.s.stopped ? <path key={d.s.session} className="cut" d={`M${d.x - 5} ${d.y - 5}l10 10M${d.x + 5} ${d.y - 5}l-10 10`} /> : <circle key={d.s.session} className="spot" cx={d.x} cy={d.y} r={4} />)}
      {on ? <circle className="picked" cx={on.x} cy={on.y} r={8} /> : null}</> : null}</svg>
    <div className="tip" aria-live="polite" hidden={!on} style={on && {left: 20 + Math.max(0, Math.min(on.x + (on.x > wide / 2 ? -202 : 14), wide - 190)), top: Math.max(0, on.y - 30)}}>{on ? <><p className="soft">{day(on.s.at)}{on.s.stopped ? ' · stopped' : ''}</p>
      <p className="on"><span className="one-line">{on.s.name}</span><span className="mono">{fine(on.s.used)}</span></p></> : null}</div></div>
}

function Last({stats}: {stats: Answer}) {
  const all = stats.sessions, stopped = all.filter(s => s.stopped), n = stopped.length
  return <Panel><div className="head"><h2>The brake in the last 30 days</h2><To id="stats-live" to="/brake" className="push">See it live</To></div>
    <div className="body stack"><p className="row" style={{alignItems: 'baseline'}}><span className="percent">{n}</span><span className="soft">{`of ${several(all.length, 'session')} ${n === 1 ? 'was' : 'were'} stopped.${stats.under === null ? '' : ` Nine in ten never used more than $${Math.ceil(stats.under)} in any 10 minutes.`}`}</span></p>
      <p className="row small soft"><span><span className="dot blue" />{'\u2002'}The most a session used in any 10 minutes</span><span><b className="red">✕</b>{'\u2002'}Stopped</span></p></div>
    <Dots stats={stats} /><ul className="lines">{[...stopped, ...all.filter(s => !s.stopped).slice(0, CLOSEST)].map(s => <Row key={s.session} s={s} limit={stats.limit} />)}</ul></Panel>
}

function Shown() {
  const {stats, failed} = useStats()
  if (stats?.sessions.length) return <Last stats={stats} />
  if (failed || stats?.failed) return <p>This can’t be read now. It is tried again by itself.</p>
  return !stats || stats.reading ? <p className="soft">Reading the last 30 days. This takes a moment.</p> : <p>No session used anything in the last 30 days.</p>
}
export const Stats = () => <Screen trail={[['Statistics', '/stats']]} wide><Title>Statistics</Title><Shown /></Screen>
