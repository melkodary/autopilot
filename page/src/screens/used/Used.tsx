// What a session used: where its time went, which commands it ran, what it took from this Mac, and how that compares with similar ones.
import {useState, type PointerEvent, type ReactNode} from 'react'
import {useParams} from 'react-router'
import {useUsed} from '../../api/queries'
import type {Command, Part, Sample, Used as Answer} from '../../api/server'
import {graphKey, useGraph} from '../../hooks/useGraph'
import {sessionAt, usedAt, type Crumb} from '../../lib/place'
import {brief, clock, date, lasted, listed, several} from '../../lib/text'
import {Head, Panel, Reading, Small, Title, To, Wrong} from '../../parts/Basics'
import {Icon} from '../../parts/Icon'
import {Info} from '../../parts/Info'
import {Screen} from '../../parts/Screen'
import {KINDS, Keys, axis, line, memory, percent} from '../../parts/Time'
import {typeName} from '../../parts/types'
import {usePlace} from '../session/Session'
import s from './Used.module.css'

const dollars = (v: number | null) => v === null ? '–' : `$${v.toFixed(2)}`
const tokens = (n: number | null) => n === null ? '–' : n >= 1e6 ? `${(n / 1e6).toFixed(1)} M` : n >= 1000 ? `${Math.round(n / 1000)} k` : String(n)
const length = (ms: number | null) => ms === null ? '–' : ms < 6e5 ? lasted(ms) : brief(ms)
const NOT_MEASURED = 'CPU and memory were not measured for this run.'

function Figures({u}: {u: Answer}) {
  const figure = (name: string, value: string, more?: string, tone = '') => <div><dt>{name}</dt><dd className={tone}>{value}{more ? <span className="soft"> · {more}</span> : null}</dd></div>
  const usual = u.similar
  return <Panel aria-label="In figures"><dl className={`body facts ${s.figures}`}>
    {figure('Worked', length(u.worked), usual ? `usual ${length(usual.usual_time)}` : '')}
    {figure('Cost', dollars(u.cost), usual?.usual_cost != null ? `usual ${dollars(usual.usual_cost)}` : '')}
    {figure('Tokens', tokens(u.tokens), u.cached === null ? '' : `${Math.round(u.cached * 100)}% cached`)}
    {figure('Peak memory', memory(u.peak_mb))}
    {figure('Longest quiet', length(u.quiet), '', u.quiet !== null && u.quiet >= 6e5 ? 'amber' : '')}</dl></Panel>
}

// Over time: a lane for the worker and for each agent, and the lines of CPU and memory, all on one time. Each is gone through on its own.

type Item = {from: number, to: number, says: string, kind?: string, sample?: Sample}
type Picked = {row: number, n: number} | null
type Row = {name: string, on: string, items: Item[], which?: 1 | 2}

function rows({lanes, breaks, samples}: Answer): Row[] {
  const paused = breaks.map(([from, to]): Item => ({from, to, says: `Paused for ${length(to - from)}, from ${clock(from)}`}))
  const parts = (all: Part[]) => [...all.map(([from, to, kind]): Item => ({from, to, kind, says: `${KINDS[kind]} for ${lasted(to - from)}, from ${clock(from)}`})), ...paused].sort((a, b) => a.from - b.from)
  const measured = (name: string, which: 1 | 2): Row => ({name, on: '', which, items: samples.map(sample => ({from: sample[0], to: sample[0], sample,
    says: `${which === 1 ? percent(sample[1]) : memory(sample[2])} at ${clock(sample[0])}`}))})
  return [...lanes.map((l, i) => ({name: i ? l.who : 'Worker', on: l.on, items: parts(l.parts)})), ...samples.length ? [measured('CPU', 1), measured('Memory', 2)] : []]
}

function Track({row, at, wide, scale, most, picked, pick}: {row: Row, at: number, wide: number, scale: ReturnType<typeof axis>, most: number, picked: Picked, pick: (change: (p: Picked) => Picked) => void}) {
  const {x, gaps} = scale, {items, which} = row, high = which ? 40 : 24, y = (v: number) => 37 - v / most * 34
  const own = picked?.row === at ? items[picked.n] : undefined, shown = picked ? picked.n : null
  const samples = which ? items.map(i => i.sample!) : []
  function point(e: PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect(), px = (e.clientX - r.left) / (r.width || 1) * wide
    const far = (i: Item) => Math.max(0, x(i.from) - px, px - x(i.to))
    const near = items.reduce((best, i, n) => far(i) < far(items[best]) ? n : best, 0)
    pick(() => items.length ? {row: at, n: near} : null)
  }
  return <svg className={s.track} data-row={row.name} tabIndex={0} role="img" viewBox={wide ? `0 0 ${wide} ${high}` : undefined} style={{height: high}}
    aria-label={`${row.name} over time. ${own ? own.says : 'The arrow keys move through it.'}`} onPointerMove={point} onPointerDown={point}
    onPointerLeave={e => { if (e.pointerType === 'mouse' && document.activeElement !== e.currentTarget) pick(() => null) }}
    onFocus={() => pick(p => p?.row === at || !items.length ? p : {row: at, n: 0})} onBlur={() => pick(p => p?.row === at ? null : p)}
    onKeyDown={e => {
      const by = graphKey(e, shown !== null)
      if (by !== null) pick(p => by ? {row: at, n: p?.row === at ? Math.max(0, Math.min(items.length - 1, p.n + by)) : 0} : null)
    }}>{wide ? <>
      {which ? <><path className={s.base} d={`M0 ${high - 1}H${wide}`} /><path className={which === 1 ? s.cpu : s.mb} d={line(samples, which, gaps.map(g => [g.from, g.to]), x, y)} /></>
        : <><rect className={s.ground} y={5} width={wide} height={14} rx={3} />{items.filter(i => i.kind).map(i => {
          const wider = Math.max(1, x(i.to) - x(i.from))
          return <rect key={i.from} className={`${s.part} k-${i.kind}`} x={x(i.from)} y={5} width={wider > 4 ? wider - 1 : wider} height={14} rx={Math.min(2, wider / 2)} />
        })}</>}
      {gaps.map(g => <g key={g.from} className={s.gap}><rect x={g.at} width={g.wide} height={high} /><path d={`M${g.at + g.wide * .3} 2V${high - 2}M${g.at + g.wide * .7} 2V${high - 2}`} /></g>)}
      {own ? which ? <><path className={s.hair} d={`M${x(own.from)} 0V${high}`} /><circle className={s.spot} cx={x(own.from)} cy={y(own.sample![which])} r={3.5} /></>
        : <rect className={s.picked} x={x(own.from)} y={3} width={Math.max(2, x(own.to) - x(own.from))} height={18} rx={3} /> : null}</> : null}</svg>
}

function Over({u}: {u: Answer}) {
  const {box, wide} = useGraph(0), [picked, pick] = useState<Picked>(null), all = rows(u)
  const ends = all.flatMap(r => r.items.filter(i => i.kind || i.sample)), from = Math.min(...ends.map(i => i.from)), to = Math.max(...ends.map(i => i.to))
  const scale = axis(from, to, u.breaks, wide), on = picked && all[picked.row]?.items[picked.n]
  const peak = (which: 1 | 2) => Math.max(which === 1 ? 100 : 1, ...u.samples.map(x => x[which]))
  return <Panel id="over-time"><Head name="Over time"><Info>A lane for the worker and for each agent it started, coloured by what it was at. A pause is a narrow gap, whatever it lasted. Point at a part, or focus a lane and use the arrow keys.</Info>
    {ends.length ? <span className="mono soft push">{date(from) === date(to) ? '' : `${date(from)}, `}{clock(from)} → {clock(to)}</span> : null}</Head>
    <div className="body stack">
      <div className={s.rows}>{all.map((row, i) => <div key={`${i} ${row.name}`} className={s.row}>
        <span className={s.name}><span dir="auto">{row.name}</span>{row.on ? <span className="mono soft"> {row.on}</span> : null}{row.which ? <span className="mono soft"> up to {row.which === 1 ? percent(Math.max(...u.samples.map(x => x[1]))) : memory(Math.max(...u.samples.map(x => x[2])))}</span> : null}</span>
        <Track row={row} at={i} wide={wide} scale={scale} most={row.which ? peak(row.which) : 1} picked={picked} pick={pick} /></div>)}
        <div className={s.row} aria-hidden="true"><span className={s.name} /><div ref={box} /></div></div>
      <p className={`small ${s.says}`} aria-live="polite">{on ? <><b dir="auto">{all[picked!.row].name}</b>: {on.says}</> : <span className="soft">Point at a part, or focus a lane, to see what it is and how long.</span>}</p>
      {u.samples.length ? null : <Small>{NOT_MEASURED}</Small>}
      <Keys of={u.time} paused={u.breaks.length > 0} /></div></Panel>
}

const Table = ({name, className, children}: {name: string, className?: string, children: ReactNode}) => <div className={s.wide} role="region" aria-label={name} tabIndex={0}><table className={className}>{children}</table></div>
const known = (n: number | null, as: (n: number) => string) => n === null ? '–' : as(n)

function Who({u}: {u: Answer}) {
  const all = u.cost || 0
  return <Panel id="who"><Head name="Who used what" /><Table name="Who used what" className={s.who}>
    <thead><tr><th>Who</th><th>Ran on</th><th>Steps</th><th>Time</th><th>Tokens</th><th>Cost</th><th className={s.share}><span className="sr">Share of the cost</span></th></tr></thead>
    <tbody>{u.who.map((w, i) => <tr key={i}><td dir="auto">{w.who || 'Worker'}</td><td>{w.on || '–'}</td><td>{known(w.steps, String)}</td><td>{length(w.time)}</td><td>{tokens(w.tokens)}</td><td>{dollars(w.cost)}</td>
      <td className={s.share}>{w.cost !== null && all ? <span style={{width: `${Math.min(100, w.cost / all * 100)}%`}} /> : null}</td></tr>)}</tbody></Table></Panel>
}

const COLUMNS: [key: keyof Command, name: string, show: (c: Command) => ReactNode][] = [
  ['name', 'Command', c => c.name], ['ran', 'Ran', c => `${c.ran}×`], ['failed', 'Failed', c => <span className={c.failed ? 'red' : ''}>{c.failed}</span>], ['ms', 'Time', c => length(c.ms)],
  ['cpu', 'Peak CPU', c => percent(c.cpu)], ['mb', 'Peak memory', c => memory(c.mb)]]
const SHOWN = 20

function Commands({all}: {all: Command[]}) {
  const [{by, up}, sort] = useState<{by: keyof Command, up: boolean}>({by: 'ms', up: false})
  const order = (a: Command, b: Command) => {
    const x = a[by], y = b[by]
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1  // what isn't known goes last either way
    return (typeof x === 'string' ? x.localeCompare(y as string) : x - (y as number)) * (up ? 1 : -1)
  }
  return <Panel id="commands"><Head name="Commands it ran">{all.length > SHOWN ? <span className="soft push">The first {SHOWN} of {all.length}</span> : null}</Head>
    {all.length ? <Table name="Commands it ran"><thead><tr>{COLUMNS.map(([key, name]) => <th key={key} aria-sort={by === key ? up ? 'ascending' : 'descending' : undefined}>
      <button type="button" onClick={() => sort({by: key, up: by === key ? !up : key === 'name'})}>{name}<span aria-hidden="true">{by === key ? up ? ' ↑' : ' ↓' : ''}</span></button></th>)}</tr></thead>
      <tbody>{[...all].sort(order).slice(0, SHOWN).map(c => <tr key={c.name}>{COLUMNS.map(([key, , show]) => <td key={key}>{show(c)}</td>)}</tr>)}</tbody></Table>
      : <p className="body small soft">It ran none yet.</p>}</Panel>
}

function Beside({name, mine, usual, as}: {name: string, mine: number, usual: number | null, as: (n: number) => string}) {
  const most = Math.max(mine, usual ?? 0, 1e-9)
  return <div><div className="row small"><span className="grow">{name}</span><span className="mono">{as(mine)}{usual === null ? '' : ` · usual ${as(usual)}`}</span></div>
    {usual === null ? null : <div className={`meter ${s.against}`}><i className={mine > usual ? s.over : ''} style={{width: `${mine / most * 100}%`}} /><b style={{left: `calc(${usual / most * 100}% - 2px)`}} /></div>}</div>
}

function Side({u}: {u: Answer}) {
  const like = u.similar, {load, cores, free_mb} = u.mac, measured = u.peak_mb !== null || load !== null || free_mb !== null
  return <>
    {u.look.length ? <Panel id="look"><Head name="Worth a look"><span className="count">{u.look.length}</span></Head><ul className="lines">{u.look.map(l => <li key={l.text} className={s.worth}><b dir="auto">{l.text}</b><span className="small soft">{l.note}</span></li>)}</ul></Panel> : null}
    {like ? <Panel id="similar"><Head name="Against similar tasks"><Info>{typeName(like.type) ?? 'Other'} tasks in {like.repo}, led by {like.on || 'the same model'}, that ended as done: {listed(like.runs)}. The usual is the middle one of these {like.runs.length}.</Info></Head>
      <div className="body stack"><Beside name="Time" mine={like.time} usual={like.usual_time} as={length} />
        {like.cost === null ? <Small>What this one cost isn’t known.</Small> : <Beside name="Cost" mine={like.cost} usual={like.usual_cost} as={dollars} />}</div></Panel> : null}
    {measured || !u.lanes.length ? <Panel id="mac"><Head name="On this Mac, then" />{measured ? <dl className={`body facts ${s.mac}`}>
      <div><dt>Load, highest</dt><dd>{load === null ? '–' : `${load.toFixed(1)}${cores ? ` of ${cores} cores` : ''}`}</dd></div>
      <div><dt>Memory free, lowest</dt><dd>{memory(free_mb)}</dd></div></dl> : <p className="body small soft">{NOT_MEASURED}</p>}</Panel> : null}</>
}

const SAYS = {gone: 'Claude Code has deleted this session, so only what autopilot saved of it is here.', unread: 'This session can’t be read. Claude Code may have changed how it keeps its sessions.', starting: 'It is starting. What it uses shows here soon.', there: ''}

export function Used() {
  const {id} = useParams() as {id: string}, {run, trail, runs} = usePlace(id), {used: u, unknown} = useUsed(id, runs)
  const levels: Crumb[] = [...trail, ['What it used', usedAt(id)]]
  const full = u && u.worked !== undefined ? u : null, there = full && full.state !== 'starting' ? full : null
  return <Screen trail={levels} side={there ? <Side u={there} /> : null}>
    {unknown ? <Wrong>No worker had a session with this ID. Your own sessions can’t be opened here.</Wrong> : !u ? <Reading what="What it used">Reading the session…</Reading> : <>
      <div className="stack"><Title>What it used</Title>{run?.name ? <p className="soft">{run.name}{there?.live ? ` · so far, ${several(there.who.length - 1, 'agent')}` : ''}</p> : null}
        {SAYS[u.state] ? <p id="state">{SAYS[u.state]}</p> : null}
        {u.state === 'there' ? <div className="row"><To id="used-whole" to={sessionAt(id)} className="key">Everything it wrote and ran<Icon what="go" /></To></div> : null}</div>
      {there ? <><Figures u={there} />{there.lanes.length ? <Over u={there} /> : null}<Who u={there} />{there.state === 'there' ? <Commands all={there.commands} /> : null}</> : null}</>}</Screen>
}
