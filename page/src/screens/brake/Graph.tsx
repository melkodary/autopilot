// What each session used in the 10 minutes before each moment of the last hour, as a line for each.
import type {Dispatch, PointerEvent, SetStateAction} from 'react'
import {graphKey, lines, step, useGraph} from '../../hooks/useGraph'
import type {Brake, Braking} from '../../api/server'
import {clock} from '../../lib/text'
import {dollars, isStopped} from '../../parts/Brake'

export const HOUR = 36e5, MINUTE = 6e4
export type Lined = Braking & {points: [number, number | null][], stops: [number, number][]}
export const fine = (v: number | null) => v === null ? '–' : `$${(Math.floor(v * 10) / 10).toFixed(1)}`

/** What a session had used at this time: what the last point at or before it says. */
export function valueAt(points: Lined['points'], time: number) {
  let value: number | null = null
  for (const [ms, v] of points) {
    if (ms > time) break
    value = v
  }
  return value
}

type Scale = {from: number, to: number, x: (ms: number) => number, y: (v: number) => number}
function Run({s, on, scale: {from, to, x, y}}: {s: Lined, on: boolean, scale: Scale}) {
  const first = valueAt(s.points, from), own = on ? ' on' : ''
  let d = first === null ? '' : `M${x(from)} ${y(first)}`, last = first
  for (const [ms, v] of s.points) {
    if (ms <= from || ms > to) continue
    if (v === null) d += last !== null ? `H${x(ms)}` : ''
    else d += last !== null ? `H${x(ms)}V${y(v)}` : `M${x(ms)} ${y(v)}`
    last = v
  }
  if (last !== null) d += `H${x(to)}`
  return <>{d ? <path className={`run${own}`} d={d} /> : null}{last !== null ? <circle className={`end${own}`} cx={x(to)} cy={y(last)} r={5} /> : null}
    {s.stops.filter(([ms]) => ms >= from).map(([ms, v]) => <path key={ms} className="cut" d={`M${x(ms) - 5} ${y(v) - 5}l10 10M${x(ms) + 5} ${y(v) - 5}l-10 10`} />)}</>
}

/** A time that is pointed at, or null. */
export type Pointing = [number | null, Dispatch<SetStateAction<number | null>>]
/** `on` is the one in colour. */
export function Graph({brake, all, on, pointing: [pointed, setPointed]}: {brake: Brake, all: Lined[], on: Lined, pointing: Pointing}) {
  const {box, wide} = useGraph()
  const to = brake.at, from = to - HOUR, high = wide < 500 ? 240 : 300, top = 22, low = high - 26, right = 10
  const values = all.flatMap(s => [...s.points.map(p => p[1] || 0), ...s.stops.map(p => p[1])]), most = Math.max(brake.limit * 1.2, ...values.map(v => v * 1.08)), left = 16 + 7.3 * `$${Math.floor(most)}`.length
  const x = (ms: number) => +(left + (ms - from) / HOUR * (wide - left - right)).toFixed(1), y = (v: number) => +(low - v / most * (low - top)).toFixed(1), across = (v: number) => `M${left} ${y(v)}H${wide - right}`
  const quarter = 15 * MINUTE, quarters = [0, 1, 2, 3, 4].map(i => Math.ceil(from / quarter) * quarter + i * quarter).filter(t => t < to && x(t) > left + 16 && x(t) < wide - right - 48)
  const at = pointed === null ? null : Math.max(from, Math.min(to, pointed))

  function point(e: PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect(), share = (e.clientX - r.left - left) / (r.width - left - 10)
    setPointed(from + Math.max(0, Math.min(1, share)) * HOUR)
  }
  return <div className="graph" ref={box}>
    <svg id="plot" tabIndex={0} role="img" viewBox={wide ? `0 0 ${wide} ${high}` : undefined} onPointerMove={point} onPointerDown={point} onPointerLeave={e => { if (document.activeElement !== e.currentTarget) setPointed(null) }}
      onBlur={e => { if (e.relatedTarget) setPointed(null) }} onKeyDown={e => {  // left and right move by a minute
        const by = graphKey(e, pointed !== null)
        if (by !== null) setPointed(by ? now => Math.max(from, Math.min(to, (now ?? to) + by * MINUTE)) : null)
      }} aria-label={`What each session used in the 10 minutes before each moment of the last hour. ${on.name} is ${isStopped(on) ? 'stopped' : `at ${dollars(on.used ?? 0)} of ${dollars(brake.limit)}`}. The arrow keys move through it.`}>{wide ? <>
        {lines(most, step(most, 5), v => Math.abs(y(v) - y(brake.limit)) > 14).map(v => <g key={v}><path className="grid" d={across(v)} /><text x={left - 8} y={y(v) + 4} textAnchor="end">${v}</text></g>)}
        <path className="limit" d={across(brake.limit)} /><text x={left - 8} y={y(brake.limit) + 4} textAnchor="end">{dollars(brake.limit)}</text>
        <text className="limit-is" x={left + 4} y={y(brake.limit) - 8}>Here {!brake.hook && on.task === null ? 'you’re notified' : 'it’s stopped'}</text>
        {quarters.map(t => <text key={t} x={x(t)} y={high - 6} textAnchor="middle">{clock(t)}</text>)}<text x={wide - right} y={high - 6} textAnchor="end">now</text>
        {/* The one in colour last, so that it lies on top. */}
        {[...all.filter(s => s !== on), on].map(s => <Run key={s.session} s={s} on={s === on} scale={{from, to, x, y}} />)}
        {at !== null ? <path className="hair" d={`M${x(at)} ${top}V${low}`} /> : null}</> : null}</svg>
    <div className="tip" aria-live="polite" hidden={at === null} style={at === null ? undefined : {left: 20 + Math.max(0, Math.min(x(at) + (x(at) > wide / 2 ? -202 : 12), wide - 190))}}>{at === null ? null : <><p className="soft">{clock(at)}</p>
      {all.map(s => <p key={s.session} className={s === on ? 'on' : ''}><span className="one-line">{s.name}</span><span className="mono">{fine(valueAt(s.points, at))}</span></p>)}</>}</div></div>
}
