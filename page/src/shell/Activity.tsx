// What you did on this page and where each of it is now: a button at the top, and the list that it drops down.
import {useQueries} from '@tanstack/react-query'
import {useEffect, useState} from 'react'
import {undoLine} from '../api/actions'
import {read, query} from '../api/client'
import {useChecking, useClock, useQueue} from '../api/queries'
import type {Live, Queue} from '../api/server'
import {activity, amend, canUndo, where, type Line} from '../lib/activity'
import {$, hasDialog, isForPage, taskAt} from '../lib/place'
import {To} from '../parts/Basics'
import {Icon} from '../parts/Icon'
import {doing} from '../state'
import css from './Activity.module.css'

/** What the sessions that got a note say, asked again while it runs and hasn't read it. */
function useLives(lines: Line[], q: Queue | null): Record<string, Live | undefined> {
  const sessions = [...new Set(lines.filter(l => l.path === '/tell' && !l.refused && l.session).map(l => l.session!))]
  const answers = useQueries({queries: sessions.map(session => {
    const runs = !!q?.runs.some(r => r.session === session)
    return {
      // Once it runs no more it is asked once, as what was read while it ran may be from before it read the note.
      queryKey: runs ? ['live', session] : ['live', session, 'over'], retry: false, staleTime: runs ? 0 : Infinity,
      queryFn: ({signal}: {signal: AbortSignal}) => read<Live>(query('/live', {session}), signal).catch((): Live => ({state: 'unread'})),
      refetchInterval: ({state}: {state: {data?: Live}}) => runs && (!state.data || state.data.notes?.some(n => n.read === null)) ? 5000 : false as const
    }
  })})
  return Object.fromEntries(sessions.map((session, i) => [session, answers[i].data]))
}

export function Activity() {
  const lines = activity.use('lines'), q = useQueue(), fresh = !useChecking(), lives = useLives(lines, q), [open, setOpen] = useState(false), busy = doing.use('busy')
  useClock()  // so that "Undo" goes when its time is over
  const all = lines.map(line => ({line, now: where(line, lines, q, fresh, lives)})), going = all.filter(x => x.now.going).length
  useEffect(() => {  // a note that was read can't be taken back
    for (const {line, now} of all) if (now.read && line.undo) amend(line.id, {undo: undefined})
  })
  useEffect(() => {
    if (!open) return
    const key = (e: KeyboardEvent) => {  // before the page's own, which would go up a level
      if (e.key !== 'Escape' || hasDialog() || !isForPage(e) && !(e.target as Element).closest?.('input, textarea, select')) return
      e.preventDefault()
      $('activity')?.focus()
      setOpen(false)
    }
    addEventListener('keydown', key, true)
    return () => removeEventListener('keydown', key, true)
  }, [open])
  function press() {
    $('activity')?.focus()  // Safari gives a button none when it is pressed
    setOpen(!open)
  }
  return <span className={css.activity}>
    <button className={css.button} id="activity" aria-expanded={open} aria-controls={open ? 'activity-list' : undefined} onClick={press}><Icon what="clock" /><span className={css.label}>Activity</span>{going ? <span className={css.going}>{going} in progress</span> : null}</button>
    {open ? <section id="activity-list" className={css.drop} aria-label="Activity">
      {all.length ? <ul>{all.reverse().map(({line, now}) => {
        const inline = line.text.startsWith(`${line.name} `), name = line.task ? <To id={`activity-${line.id}`} to={taskAt(line.task)} className={css.name} onClick={() => setOpen(false)}>{line.name}</To> : <b>{line.name}</b>
        return <li key={line.id} className={css.line} data-path={line.path}><i className={css[now.tone]} />
          <div className={css.what}><div dir="auto">{name}{inline ? line.text.slice(line.name.length) : null}</div>
            {!inline && line.text ? <div dir="auto">{line.text}</div> : null}<div className={`${css.state} ${now.tone === 'red' ? 'red' : ''}`}>{now.text}</div></div>
          {canUndo(line, lines, q) ? <button className="key" aria-disabled={busy[line.id] ? 'true' : undefined} onClick={() => undoLine(line.id)}>Undo</button> : null}</li>
      })}</ul> : <p className={css.none}>Nothing yet. What you do on this page shows here.</p>}</section> : null}</span>
}
