// The bell: how much happened since you last looked, and the list that it drops down.
import {useEffect, useLayoutEffect, useRef, useState} from 'react'
import {looked, useBell, useProgram, useQueue} from '../api/queries'
import type {Happened} from '../api/server'
import {$, isForPage, nightAt, taskAt} from '../lib/place'
import {TONE, moment} from '../lib/text'
import {To} from '../parts/Basics'
import {Icon} from '../parts/Icon'
import {isInQueue} from '../tasks'
import css from './Bell.module.css'

/** One thing that happened, and the way to it: to its task while the queue has that, else to its run on that night. */
function Row({r, close}: {r: Happened, close: () => void}) {
  const queue = useQueue(), stopped = useProgram()?.stopped_sessions?.some(s => s.session === r.session), id = `bell-${r.id}`
  const text = <><i /><span className={`${css.word} ${TONE[r.word]}`}>{r.word}</span><b dir="auto">{r.name}</b><time>{moment(r.at)}</time>{r.text ? <span className={css.more} dir="auto">{r.text}</span> : null}</>
  const to = r.task && (!queue || isInQueue(queue, r.task)) ? taskAt(r.task) : r.night && nightAt({id: r.night}, r.n ?? undefined)
  if (to) return <li><To id={id} to={to} className={css.row} onClick={close}>{text}</To></li>
  if (stopped) return <li><button id={id} className={css.row} onClick={() => { $(`stopped-${r.session}`)?.focus(); close() }}>{text}</button></li>
  return <li><div id={id} className={css.row}>{text}</div></li>
}

function List({rows, close}: {rows: Happened[], close: () => void}) {
  const fresh = rows.filter(r => r.new), old = rows.filter(r => !r.new), all = (list: Happened[]) => list.map(r => <Row key={r.id} r={r} close={close} />)
  if (!rows.length) return <p className={css.none}>Nothing has happened yet. What a task did shows here once it ends.</p>
  return <>{fresh.length ? <><h2>New</h2><ul className={css.new}>{all(fresh)}</ul></> : <p className={css.none}>Nothing new since you last looked.</p>}
    {old.length ? <><h2>Earlier</h2><ul>{all(old)}</ul></> : null}</>
}

/** Nothing until the server has answered once: one from before an update doesn't know it. */
export function Bell() {
  const {bell, failed} = useBell(), [open, setOpen] = useState(false), [rows, setRows] = useState<Happened[] | null>(null), box = useRef<HTMLSpanElement>(null)
  const close = () => { setOpen(false); setRows(null) }
  // What it shows stays as it is until it closes: a row that moves under the pointer would open the wrong task.
  useLayoutEffect(() => {
    if (!open || rows || !bell || failed) return
    setRows(bell.rows)
    void looked(bell)
  }, [open, rows, bell, failed])
  useEffect(() => {
    if (!open) return
    const has = (e: EventTarget | null) => !!box.current?.contains(e as Node | null)
    const press = (e: PointerEvent) => { if (!has(e.target)) close() }
    // Without anything that has the focus, it only left the window, or what was pressed can't have it.
    const left = () => setTimeout(() => { const now = document.activeElement; if (now && now !== document.body && !has(now)) close() })
    const key = (e: KeyboardEvent) => {  // before the page's own, which would go up a level or to the next task
      if (!isForPage(e) || e.key !== 'Escape' && !(['ArrowLeft', 'ArrowRight'].includes(e.key) && has(document.activeElement))) return
      e.preventDefault()
      if (e.key !== 'Escape') return
      $('bell')?.focus()
      close()
    }
    document.addEventListener('pointerdown', press)
    document.addEventListener('focusout', left)
    addEventListener('keydown', key, true)
    return () => {
      document.removeEventListener('pointerdown', press)
      document.removeEventListener('focusout', left)
      removeEventListener('keydown', key, true)
    }
  }, [open])
  if (!bell) return null
  const n = bell.rows.filter(r => r.new).length
  function press() {
    $('bell')?.focus()  // Safari gives a button none when it is pressed
    if (open) close()
    else setOpen(true)
  }
  return <span className={css.bell} ref={box}>
    <button className={`icon ${css.ring}`} id="bell" aria-expanded={open} aria-controls={open ? 'bell-list' : undefined} title="What happened" aria-label={`What happened${n ? `: ${n} new` : ''}`} onClick={press}><Icon what="bell" />
      {n ? <span className={css.count} aria-hidden="true">{n > 99 ? '99+' : n}</span> : null}</button>
    {open ? <section id="bell-list" className={css.drop} tabIndex={-1} aria-label="What happened">
      {rows ? <List rows={rows} close={close} /> : failed ? <p className={css.none}>What happened can’t be read now. It is tried again by itself.</p> : null}</section> : null}</span>
}
