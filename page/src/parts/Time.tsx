// Where a session's time went, and what it took from the Mac: what the screen of it and the live panel share.
import type {Sample, TimeKind, UsedBrief} from '../api/server'
import {lasted, several} from '../lib/text'

export const KINDS: Record<TimeKind, string> = {tests: 'Tests and builds', editing: 'Editing', reading: 'Reading', other: 'Other commands', agents: 'Agents', waiting: 'Waiting', thinking: 'Thinking'}
export const percent = (cpu: number | null) => cpu === null ? '–' : `${Math.round(cpu)}%`
export const memory = (mb: number | null) => mb === null ? '–' : mb < 1000 ? `${Math.round(mb)} MB` : `${(mb / 1024).toFixed(1)} GB`

/** Each kind with its colour, its name and how long. */
export const Keys = ({of, paused}: {of: UsedBrief['time'], paused?: boolean}) => <p className="kinds">{of.map(t => <span key={t.kind}><i className={`k-${t.kind}`} />{KINDS[t.kind]} <b className="mono">{lasted(t.ms)}</b></span>)}
  {paused ? <span><i className="k-paused" />Paused</span> : null}</p>

/** One time axis of `wide` for all lines. Only the time that was worked is to scale: each break is a small fixed width. */
export function axis(from: number, to: number, breaks: [number, number][], wide: number, most = 14) {
  const inside = breaks.filter(([a, b]) => a >= from && b <= to), gap = Math.min(most, wide * .3 / Math.max(1, inside.length))
  const worked = Math.max(1, to - from - inside.reduce((sum, [a, b]) => sum + b - a, 0)), each = (wide - gap * inside.length) / worked
  const x = (t: number) => {
    let paused = 0, gaps = 0
    for (const [a, b] of inside) {
      if (t <= a) break
      if (t < b) return (a - from - paused) * each + gaps + gap / 2
      paused += b - a
      gaps += gap
    }
    return +((Math.max(from, Math.min(to, t)) - from - paused) * each + gaps).toFixed(2)
  }
  return {x, gaps: inside.map(([a, b]) => ({from: a, to: b, at: x(a), wide: gap}))}
}

/** The line of one figure of the samples, which stops at each break. */
export function line(samples: Sample[], which: 1 | 2, breaks: [number, number][], x: (t: number) => number, y: (v: number) => number) {
  let d = '', last: number | null = null
  for (const s of samples) {
    const t = s[0], broke = last === null || breaks.some(([a, b]) => last! <= a && t >= b)
    d += `${broke ? 'M' : 'L'}${x(t)} ${y(s[which]).toFixed(1)}${broke ? 'h.01' : ''}`
    last = t
  }
  return d
}

const LATE = 12e4  // this long without a sample is taken as a pause
/** A small line of the last 30 minutes. */
function Spark({samples, which, name}: {samples: Sample[], which: 1 | 2, name: string}) {
  const breaks = samples.slice(1).flatMap((s, i): [number, number][] => s[0] - samples[i][0] > LATE ? [[samples[i][0], s[0]]] : [])
  const {x, gaps} = axis(samples[0][0], samples.at(-1)![0], breaks, 100, 4), most = Math.max(which === 1 ? 100 : 1, ...samples.map(s => s[which]))
  return <svg className="spark-line" viewBox="0 0 100 30" preserveAspectRatio="none" role="img" aria-label={`${name} over the last 30 minutes, at most ${which === 1 ? percent(most) : memory(most)}`}>
    {gaps.map(g => <path key={g.from} className="gap" d={`M${g.at + g.wide / 2} 2V28`} />)}
    <path className={which === 1 ? 'cpu' : 'mb'} d={line(samples, which, breaks, x, v => 28 - v / most * 26)} /></svg>
}

/** What the live panel shows of it: where the time went, and CPU and memory. `worked` is how long it has, as a new run has no sample yet. */
export function SoFar({used: u, worked}: {used: UsedBrief, worked: number}) {
  const {time, samples, now} = u, sum = time.reduce((all, t) => all + t.ms, 0), measured = samples.length > 0
  if (!sum && !measured && worked < 6e4) return null
  return <div className="so-far body stack">
    {sum ? <><div className="row"><h3 className="grow">Where the time went</h3><span className="mono soft">{lasted(sum)}</span></div>
      <div className="split" aria-hidden="true">{time.map(t => <i key={t.kind} className={`k-${t.kind}`} style={{flexGrow: t.ms}} title={`${KINDS[t.kind]}: ${lasted(t.ms)}`} />)}</div>
      <Keys of={time} /></> : null}
    {measured ? <><div className="sparks">
      <div><span className="label">CPU · now {percent(now?.cpu ?? null)}</span><Spark samples={samples} which={1} name="CPU" /></div>
      <div><span className="label">Memory · now {memory(now?.mb ?? null)}</span><Spark samples={samples} which={2} name="Memory" /></div></div>
      {now ? <p className="small soft">Most of it: <b className="mono">{now.top.name}</b>, {several(now.top.count, 'process', 'processes')} · {percent(now.top.cpu)} · {memory(now.top.mb)}</p> : null}</>
      : worked < 6e4 ? null : <p className="small soft">CPU and memory were not measured for this run.</p>}</div>
}
