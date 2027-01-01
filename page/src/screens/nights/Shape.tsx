// The shape of a night: a bar for each of its rows, along one line of time. Pointing at a bar or a row highlights both.
import {useSyncExternalStore, type MouseEvent as Click} from 'react'
import type {Night} from '../../api/server'
import {$, nightAt} from '../../lib/place'
import {TONE, clock, length} from '../../lib/text'
import s from './Shape.module.css'

const MINUTE = 6e4, STEPS = [15, 30, 60, 120, 180, 360, 720].map(m => m * MINUTE)
let pointed: string | null = null, keys = false  // the address of the row or bar under the mouse, and whether the keyboard was used last
const listeners = new Set<() => void>()
const light = () => { for (const tell of [...listeners]) tell() }
const subscribe = (tell: () => void) => {
  listeners.add(tell)
  return () => { listeners.delete(tell) }
}

// The address of the row that is highlighted: the one under the mouse or the one the keyboard is on, whichever was used last.
function lit() {
  const focused = document.activeElement?.closest('.ran:focus-visible')?.getAttribute('href')
  return (keys ? focused ?? pointed : pointed ?? focused) ?? null
}
/** Which task of this night is highlighted, or -1. A night with one task has no bars to go with it. */
export function useLit(night: Night) {
  const at = useSyncExternalStore(subscribe, lit)
  return night.tasks.length > 1 ? night.tasks.findIndex((_, i) => nightAt(night, i + 1) === at) : -1
}

// Watched on the whole page: a refresh may draw a bar or a row again while the mouse is on it. A finger doesn't point, it opens.
const point = (at: string | null) => { if (at !== pointed) { pointed = at; light() } }
addEventListener('pointerover', e => point(e.pointerType === 'touch' ? null : (e.target as Element).closest?.<HTMLElement>('[data-ran]')?.dataset.ran ?? null))
document.documentElement.addEventListener('pointerleave', () => point(null))
// Only a real move takes over from the keyboard: a page that scrolls or is drawn again under a still mouse doesn't.
addEventListener('pointermove', e => { if (keys && (e.movementX || e.movementY)) { keys = false; light() } })
addEventListener('keydown', e => { if (['Tab', 'Escape'].includes(e.key)) keys = true }, true)
addEventListener('focusin', light)
addEventListener('focusout', light)

/** The line above the strip. What it says of a task lies over the summary, which keeps its room, so nothing moves. */
export function Summary({night, text}: {night: Night, text: string}) {
  const t = night.tasks[useLit(night)]
  if (night.tasks.length < 2) return <p className="soft">{text}</p>
  return <div id="about" className={`${s.about} soft ${t ? s.on : ''}`}><p>{text}</p>
    {t ? <p className={s.one}><span className="one-line">{t.name}</span><span> · {clock(t.from)} · {length(t.to - t.from)} · {t.status}</span></p> : null}</div>
}

const narrow = matchMedia('(width < 700px)')
const resized = (tell: () => void) => {
  narrow.addEventListener('change', tell)
  return () => narrow.removeEventListener('change', tell)
}

// The steps that the time is divided in: from the last one before the first task to the first one after the last.
function axis(first: number, last: number, most: number) {
  const d = new Date(first), midnight = first - ((d.getHours() * 60 + d.getMinutes()) * MINUTE + first % MINUTE)
  const over = (step: number) => {
    const start = midnight + Math.floor((first - midnight) / step) * step
    return {step, start, steps: Math.max(1, Math.ceil((last - start) / step))}
  }
  const all = STEPS.map(over)
  return all.find(a => a.steps <= most) || all.at(-1)!
}

/** A bar leads where its row does. */
const follow = (i: number) => (e: Click) => { $(`ran-${i + 1}`)!.dispatchEvent(new MouseEvent('click', e.nativeEvent)) }

export function Shape({night}: {night: Night}) {
  const {tasks} = night, on = useLit(night), most = useSyncExternalStore(resized, () => narrow.matches ? 3 : 6)
  if (tasks.length < 2) return null
  const {step, start, steps} = axis(Math.min(...tasks.map(t => t.from)), Math.max(...tasks.map(t => t.to)), most)
  const part = (ms: number) => `${ms / (step * steps) * 100}%`, place = (from: number, to: number) => ({left: `min(${part(from - start)},100% - 4px)`, width: part(to - from)})
  const gaps = []
  let end = Infinity
  for (const t of [...tasks].sort((a, b) => a.from - b.from)) {
    if (t.from - end >= 30 * MINUTE) gaps.push(<span key={t.from} className={s.gap} style={place(end, t.from)}><span>Nothing ran · {length(t.from - end)}</span></span>)
    end = end === Infinity ? t.to : Math.max(end, t.to)
  }
  return <div className="shape" aria-hidden="true"><div className={s.bars}>{gaps}{tasks.map((t, i) => {
    const above = tasks.filter(o => o.to - o.from > t.to - t.from).length + 1  // the shorter one is on top
    const covered = tasks.some((o, j) => o.from < t.to && o.to > t.from && (o.to - o.from < t.to - t.from || o.to - o.from === t.to - t.from && j > i))
    const at = place(t.from, t.to)
    return [<span key={`bar-${i}`} className={`${s.bar} ${i === on ? s.on : ''}`} data-ran={nightAt(night, i + 1)} style={{...at, zIndex: above, background: `var(--${TONE[t.status]})`}} onClick={follow(i)}>{covered ? null : <span>{t.name}</span>}</span>,
      <span key={`ring-${i}`} className={s.ring} style={at} />]
  })}</div><div className={`${s.axis} mono soft`}>{Array.from({length: steps}, (_, i) => <span key={i} style={{left: `${i / steps * 100}%`}}>{clock(start + i * step)}</span>)}</div></div>
}
