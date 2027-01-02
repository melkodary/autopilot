// A task that waits for the owner goes on in the session of its last run, or starts over: the panel on its screen, its buttons in a row, and the answer to a question.
import {useLayoutEffect, useRef, useState} from 'react'
import {useLocation, useNavigationType} from 'react-router'
import {act, answer, answered, resume} from '../api/actions'
import {taskAt} from '../lib/place'
import {doing, drafts} from '../state'
import type {NeedRow} from '../tasks'
import {Busy, Button, Small, To} from './Basics'
import {Info} from './Info'
import {BreakUp, EditLink, Remove, TaskButton, TaskRefusal} from './TaskButtons'

const AIM = 'go-on'
/** Whether it can go on in its session. Never a group. */
const canGoOn = (t: NeedRow) => !t.group && !!t.go_on?.can

/** Under what the typed answer is kept, so that it isn't there for its next question. */
const replyOf = (t: NeedRow) => `${t.id} ${t.at}`

/** The answer to its question, which its session gets. */
export function Answer({n}: {n: NeedRow}) {
  const [open, setOpen] = useState(false), typed = drafts.use('replies')[replyOf(n)] ?? '', busy = !!doing.use('busy')[n.id], field = useRef<HTMLTextAreaElement>(null), shown = open || !!typed || !n.recommend
  useLayoutEffect(() => { if (open) field.current?.focus() }, [open])
  if (!canGoOn(n) || n.kind !== 'Question') return null
  return <><div className="row">
    {n.recommend ? <Button className="act advice" id={`advice-${n.id}`} off={busy} onClick={() => answer(n, n.recommend!)}><span dir="auto">{n.recommend}</span><small>its advice</small></Button> : null}
    {shown ? null : <button className="key" id={`reply-${n.id}`} onClick={() => setOpen(true)}>Answer…</button>}</div>
    {shown ? <div className="stack"><textarea id={`reply-${n.id}`} ref={field} rows={2} dir="auto" aria-label="Your answer" value={typed} onChange={e => drafts.put('replies', replyOf(n), e.target.value)} />
      <div><Button className={n.recommend ? 'key' : 'act'} id={`send-${n.id}`} off={busy || !typed.trim()} onClick={() => answer(n, typed)}>Send</Button></div></div> : null}
    <Small>Its session gets your answer and goes on when it’s next.</Small></>
}

/** The buttons of a task that waits for the owner. On its own screen (`own`) the panel has them, but for a group. */
export function StuckButtons({n, own}: {n: NeedRow, own?: boolean}) {
  const can = canGoOn(n), asks = n.kind === 'Question', edit = (className: string) => <EditLink t={n} className={className}>{n.group ? 'Edit' : 'Edit the task'}</EditLink>
  const again = (className: string) => <TaskButton what="retry" t={n} className={className} onClick={() => act('/retry', n.id)}>Try again</TaskButton>
  const open = <TaskButton what="open" t={n} onClick={() => act('/open', n.id)}>Open its files</TaskButton>
  if (n.group) return <>{again('act')}{edit('key')}{open}<BreakUp t={n} /></>
  if (own && n.go_on) return null
  if (asks) return <>{edit(can ? 'key' : 'act')}{again('key')}{open}</>
  return <>{can ? <To id={`go-on-${n.id}`} to={taskAt(n.id)} aim={AIM} className="act">Go on from there</To> : null}{again(can ? 'key' : 'act')}{edit('key')}{open}</>
}

/** On the task's own screen: in the same session or anew, and what that is told. */
export function GoOnPanel({t}: {t: NeedRow}) {
  const it = t.go_on, {state} = useLocation(), back = useNavigationType() === 'POP', [chosen, choose] = useState<'same' | 'over'>('same'), head = useRef<HTMLElement>(null)
  const told = drafts.use('told'), reply = drafts.use('replies')[replyOf(t)] ?? ''
  const way = it?.can ? chosen : 'over', same = way === 'same', draft = `${t.id} ${t.at} ${way}`
  // An answer that is typed above goes along. What was typed for a session that can't go on any more is for the new one.
  const words = told[draft] ?? (same ? reply.trim() ? answered(t, reply) : it!.note : it?.can ? '' : told[`${t.id} ${t.at} same`] ?? reply)
  const busy = !!doing.use('busy')[t.id], starting = !!doing.use('starting')[t.id], off = busy || same && !words.trim()
  useLayoutEffect(() => {
    if (back || state?.aim !== AIM) return
    head.current?.scrollIntoView({block: 'center'})
    head.current?.querySelector('h2')?.focus({preventScroll: true})
  }, [])
  if (!it || t.group) return null
  const send = (now: boolean) => resume(t, {session: same ? it.session : null, words, now})
  return <section className="panel" ref={head}><div className="head"><h2 id="go-on" tabIndex={-1}>Go on from there</h2>
    <Info>The same session goes on, in the same branch. It knows the task and what it did, and it is told what went wrong.</Info>
    <span className="seg push" role="group" aria-label="How">{([['same', 'Same session'], ['over', 'Start over']] as const).map(([which, name]) =>
      <Button key={which} id={`way-${which}`} aria-pressed={way === which} off={which === 'same' && !it.can} onClick={() => choose(which)}>{name}</Button>)}</span></div>
    <div className="body stack">
      {it.can ? null : <p className="small amber">{it.why}</p>}
      <label className="label" htmlFor="told">{same ? 'What it is told. Change it as you like' : 'What you want to add. It goes with the task'}</label>
      <textarea id="told" rows={same ? 5 : 3} dir="auto" value={words} onChange={e => drafts.put('told', draft, e.target.value)} />
      <div className="row"><Button className={same && t.kind === 'Question' ? 'key' : 'act'} id={`now-${t.id}`} off={off} onClick={() => send(true)}><Busy busy={starting} what="run" />{starting ? 'Starting…' : same ? 'Go on now' : 'Start now'}</Button>
        <Button className="key" id={`queue-${t.id}`} off={off} onClick={() => send(false)}>Queue it</Button><TaskRefusal id={t.id} /></div>
      <Small>{same ? `First it reads the whole session again${it.reading ? `, about $${it.reading.toFixed(2)} at API prices` : ''}.`
        : 'A new session begins in a new worktree. It is told which branches hold earlier work, and how the last run ended.'}</Small>
      <div className="row"><EditLink t={t} className="key">Edit the task</EditLink><TaskButton what="open" t={t} onClick={() => act('/open', t.id)}>Open its files</TaskButton><Remove t={t} /></div>
    </div></section>
}
