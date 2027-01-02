// The card of one decision: what was decided and why, what else it could be, and what was asked about it.
import {Fragment, useEffect, useReducer, type KeyboardEvent, type ReactNode} from 'react'
import {flushSync} from 'react-dom'
import {useParams} from 'react-router'
import {useMarks, useRunning} from '../../api/queries'
import type {Decision, Mark, Question} from '../../api/server'
import {$, here, taskAt} from '../../lib/place'
import {Button, Refusal, Small, Title, To, Wrong} from '../../parts/Basics'
import {Chip} from '../../parts/Chip'
import {Icon} from '../../parts/Icon'
import {Info} from '../../parts/Info'
import {Screen} from '../../parts/Screen'
import {MARKS, answers, isHeld, markOf, waits} from '../../parts/decisions'
import {doing, drafts} from '../../state'
import {All, isNew, useFinished, type Found} from './Around'
import {askSession, at, decide, everyone, keep, onward, own, saw, stopAsking, talks, type At} from './cards'
import s from './Decisions.module.css'

const Text = ({children}: {children: ReactNode}) => <span className="text" dir="auto">{children}</span>
const Way = ({tone = '', name, children}: {tone?: string, name: string, children: ReactNode}) => <div className={s.way}><span className={`label ${tone}`}>{name}</span>{children}</div>

/** Questions that go with one press. Those marked need the other way. */
const QUICK = [['Why this way?', false], ['What would the other way change?', true], ['What could go wrong?', false]] as const

/** Whether the next question reads the whole session again: Claude keeps it for an hour, and a follow-up needs a new copy. */
function isFirst({t, session}: At) {
  const last = Math.max(0, ...talks(session).map(q => q.answered ?? 0)) * 1000
  return Date.now() - last > 36e5 || !!('came' in t && t.came && t.came.at > last)
}

type Line = Omit<Question, 'number' | 'place'> & {place?: number}
/** A question that isn't answered yet. Its seconds count up. */
function Waits({c, q}: {c: At, q: Line}) {
  const marks = useMarks(), [, tick] = useReducer((n: number) => n + 1, 0)
  useEffect(() => { const timer = setInterval(tick, 1000); return () => clearInterval(timer) }, [])
  const inFront = !q.began && everyone(marks).some(o => o.began && waits(o) && o !== q), from = q.began && q.began - q.at > 15 ? q.began : q.at  // it may have waited for another one
  return <li className={s.it}><span className={s.waits}><Icon what="spin" className="spin" /><span>{inFront ? 'Waits for the question before it' : `${isFirst(c) ? 'Reading the session' : 'Answering'}, ${Math.max(0, Math.round(Date.now() / 1000 - from))} s`}</span></span>
    <p className="small soft">You can go on to the next card. The answer is marked at the side. {q.place === undefined ? null : <button className="link" id={`stop-${q.place}`} onClick={() => stopAsking(c, q.place!)}>Stop</button>}</p></li>
}

const You = ({children}: {children: string}) => <li className={s.me}><span className="sr">You: </span><Text>{children}</Text></li>
const It = ({tone = '', children}: {tone?: string, children: ReactNode}) => <li className={`${s.it} ${tone}`}><span className="sr">The session: </span>{children}</li>
/** What the owner asked for, which marked the decision. What is said of it goes by the mark as it is now. */
function Took({c, m, q, locked}: {c: At, m: Mark, q: Line, locked: boolean}) {
  const marked = m.mark === 'change' && m.want === q.change, back = m.mark === 'open'
  return <It tone={back ? '' : s.took}><div className="row">{back ? null : <span className="green"><Icon what="passed" /></span>}<b>{back ? 'Taken back' : 'Taken as your choice'}</b></div><Text>{q.change}</Text>
    {marked && !locked ? <p className="row"><button className="key" id={`onward-${q.place}`} onClick={() => onward(c)}>Next decision</button><button className="key" id={`only-asking-${q.place}`} onClick={() => decide(c, 'open')}>I was only asking</button></p> : null}</It>
}
function Answered({c, m, q, locked}: {c: At, m: Mark, q: Line, locked: boolean}) {
  if (q.took) return <Took c={c} m={m} q={q} locked={locked} />
  return <It><Text>{q.a}</Text>{q.change ? <div className={`${s.way} ${s.suggests}`}><span className="label">It suggests</span><Text>{q.change}</Text>
    {locked || m.mark === 'change' && m.want === q.change ? null : <p className="row"><button className="key" id={`suggested-${q.place}`} onClick={() => decide(c, 'change', q.change, true)}>Do what it suggests</button></p>}</div> : null}</It>
}

/** What was said about this decision, in order: the questions, and what a follow-up couldn't change. */
function useThread(c: At, m: Mark, locked: boolean) {
  const asked = doing.use('asked')[c.key], again = asked?.again, {tried} = c.t.decisions[c.n - 1]
  const all: Line[] = (m.thread ?? []).map(q => asked && q.place === again ? {...q, failed: '', began: 0, at: asked.at} : q)
  if (asked && again === undefined) all.push(asked)
  const lines: {at: number, key: string, of: ReactNode}[] = all.map(q => ({at: q.at * 1000, key: `${q.place ?? 'new'}`, of: <><You>{q.q}</You>
    {waits(q as Question) ? <Waits c={c} q={q} /> : q.failed ? <li className={s.it}><p className="red text">{q.failed}</p>{locked || c.t.forgotten ? null : <button className="link" id={`again-${q.place}`} onClick={() => askSession(c, q.place)}>Ask again</button>}</li> : <Answered c={c} m={m} q={q} locked={locked} />}</>}))
  if (tried) lines.push({at: Date.parse(tried.at) || 0, key: 'tried', of: <><You>{tried.want}</You><It>Not changed. {tried.why}</It></>})
  return lines.sort((a, b) => a.at - b.at)
}

/** The talk with the session, and the field under it while something can be said. */
function Talk({c, m, d, locked}: {c: At, m: Mark, d: Decision, locked: boolean}) {
  const {t, key} = c, asks = !locked && !t.forgotten, lines = useThread(c, m, locked), words = drafts.use('words')[key] ?? '', asking = !!doing.use('asked')[key], refused = doing.use('notAsked')[key]
  if (locked && !lines.length) return null
  const branch = t.hindered?.kind === 'branch', reading = 'reading' in t ? t.reading : null
  const quick = asks && m.mark === 'open' && !asking && !m.thread?.some(waits)
  const send = () => void (t.forgotten ? own(c) : askSession(c))
  function onKey(e: KeyboardEvent) {
    if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
    e.preventDefault()
    send()
  }
  return <div className={`${s.talk} body stack`}><div className={`row ${s.or}`}><h2 className="label">{locked ? 'What was said' : asks ? 'Or talk to it' : 'Say how you want it'}</h2>
    {asks ? <Info>{`A question gets an answer and changes nothing. A request becomes your choice for this decision, and you can take it back. The first message reads the whole session again${reading ? `, about $${reading.toFixed(2)} at API prices` : ''}. More within an hour cost a few cents.`}</Info> : null}</div>
    {lines.length ? <ol>{lines.map(l => <Fragment key={l.key}>{l.of}</Fragment>)}</ol> : null}
    {locked ? null : <>{quick ? <div className="row">{QUICK.filter(([, needs]) => !needs || d.other_way).map(([text], i) => <button key={text} className="key pill" id={`quick-${i}`} onClick={() => askSession(c, undefined, text)}>{text}</button>)}</div> : null}
      <div className={s.field}><textarea id="want" rows={1} dir="auto" aria-label={asks ? 'Your question, or how you want it' : 'How you want it'} placeholder={asks ? 'Ask, or say how you want it' : 'Such as: only show it to the owner'}
        value={words} onChange={e => drafts.put('words', key, e.target.value)} onKeyDown={onKey} />
        {asks ? <button className="act" id="ask" aria-disabled={asking ? 'true' : undefined} onClick={send}>Send</button> : <button className="key" id="own" onClick={send}>Do it like this</button>}</div>
      <Refusal text={refused} />
      {asks && refused && words.trim() ? <p><button className="link" id="own" onClick={() => own(c)}>Do it like this</button></p> : null}
      {t.forgotten ? <Small>You can’t ask about this any more. Claude Code deleted the session, as it does after 30 days unless you set another time. You can still say how you want it, and queue that as a new task.</Small> : <>
        {!branch && answers(m).at(-1)?.blind ? <Small>Its worktree and its branch are gone. The session still knows what it did, but can only look at the files in your checkout.</Small> : null}
        {branch ? <Small>Its branch is gone, here and on GitHub. The session still knows what it did, but can’t look at the PR’s files.</Small> : null}</>}</>}
    {locked ? <Refusal text={refused} /> : null}</div>
}

const openedWith = new Map<string, string | undefined>()  // what each editor showed when it was opened

/** What else it could be, or what will be. */
function Answer({c, m, d}: {c: At, m: Mark, d: Decision}) {
  const {t, key} = c, edited = drafts.use('edits')[key]
  useEffect(() => {  // a choice may arrive while the editor is open: one that wasn't typed in gives way to it
    const from = openedWith.get(key)
    if (edited !== undefined && edited === from && m.want !== from) drafts.put('edits', key, undefined)
  })
  function edit(on: boolean) {
    openedWith.set(key, m.want)
    flushSync(() => drafts.put('edits', key, on ? m.want : undefined))
    $(on ? 'editor' : 'edit-want')?.focus()
  }
  const want = <p className="text" dir="auto">{m.want}</p>
  if (m.mark === 'task') return <Way tone="blue" name="In a new task">{want}<p className="small"><To id="new-task" to={taskAt(m.task!.id)} className="link">{m.task!.name}</To></p></Way>
  if (m.mark === 'change' && isHeld(t)) return <Way tone="amber" name={t.sent!.conflict ? 'What you want' : 'What was sent'}>{want}</Way>
  if (m.mark === 'change' && edited !== undefined) return <Way tone="amber" name="What will be sent"><textarea id="editor" rows={3} dir="auto" aria-label="What will be sent" value={edited} onChange={e => drafts.put('edits', key, e.target.value)} />
    <div className="row"><button className="key" id="save-want" onClick={() => decide(c, 'change', edited)}>Save</button><button className="key" id="cancel-want" onClick={() => edit(false)}>Cancel</button></div></Way>
  if (m.mark === 'change') return <Way tone="amber" name="What will be sent">{want}<p className="row"><button className="link" id="edit-want" onClick={() => edit(true)}>Edit</button><button className="link" id="undo" onClick={() => decide(c, 'open')}>Undo</button></p></Way>
  if (d.was) return <Way tone="blue" name="It was"><p>{d.was}</p></Way>
  if (d.other_way) return <Way name="The other way"><p>{d.other_way}</p><Small>{d.if_you_disagree}</Small></Way>
  return <Way name="If you disagree"><p>{d.if_you_disagree}</p><Small>{`This report doesn’t say what else it could be. Write how you want it${t.forgotten || isHeld(t) ? '' : ', or ask'}.`}</Small></Way>
}

function Buttons({c, m, d}: {c: At, m: Mark, d: Decision}) {
  const {t} = c, runs = useRunning().some(r => r.id === t.id), kept = m.mark === 'kept', change = m.mark === 'change'
  if (m.mark === 'task') return <Small>{m.task!.done ? 'That task is done.' : 'The new task makes this change. To change your mind, edit or remove that task.'}</Small>
  if (isHeld(t)) return <Small>{t.sent!.conflict ? 'Its session was asked to resolve the conflicts of the PR, so this can only be read until that is done.'
    : runs ? 'Your changes are being made now, so this can only be read. It can be marked and asked about again after that.' : 'Your changes are sent, so this can only be read. Take them back to change your mind.'}</Small>
  return <div className="row"><Button className={`key ${kept ? s.on : ''}`} id="keep" aria-pressed={kept} onClick={() => keep(c)}><Icon what="passed" />{kept ? 'Kept' : 'Keep it'}</Button>
    {d.other_way ? <Button className={`key ${change ? `${s.on} ${s.change}` : ''}`} id="other" aria-pressed={change} onClick={() => change ? decide(c, 'open') : decide(c, 'change', d.other_way)}><Icon what="edit" />{change ? 'To change' : d.was ? 'Put it back' : 'Do it the other way'}</Button> : null}</div>
}

function One({found: {t, lines}, n}: {found: Found, n: number}) {
  const c = at(t, n), d = t.decisions[n - 1], m = markOf(c.session, n, useMarks()), [word, tone] = MARKS[m.mark], locked = m.mark === 'task' || isHeld(t), {all} = lines(n), refused = doing.use('notDecided')[c.key]
  useEffect(() => {
    const look = () => void saw(c, m)
    look()
    document.addEventListener('visibilitychange', look)
    return () => document.removeEventListener('visibilitychange', look)
  })
  return <><nav className={s.strip} aria-label="All decisions">{t.decisions.map((x, i) => {
    const {mark} = markOf(t.cards, i + 1)
    return <To key={i} id={`strip-${i + 1}`} to={all[i + 1]} title={x.what} aria-current={i + 1 === n ? 'true' : undefined}><i className={s[mark]} /><span className="sr">Decision {i + 1}: {MARKS[mark][0]}</span></To>
  })}</nav>
  <article className="panel" key={c.key} data-card={c.key}>
    <div className={`${s.card} stack`}><div className="row"><span className="mono small">{`Decision ${n} of ${t.decisions.length}`}</span><Chip tone={tone}>{word}</Chip>{isNew(t, n) ? <Chip tone="blue">New</Chip> : null}{d.size ? <span className="small soft">{`a ${d.size} change`}</span> : null}</div>
      <Title>{d.what}</Title>{d.why ? <p className={s.why}>{d.why}</p> : null}<Answer c={c} m={m} d={d} /><Buttons c={c} m={m} d={d} /><Refusal text={refused} /></div>
    <Talk c={c} m={m} d={d} locked={locked} />
    <div className={s.ends}><To id="previous" to={all[n - 1]} className="key"><Icon what="back" />Previous</To><To id="next" to={all[n + 1]} className="key">Next<Icon what="go" /></To></div></article></>
}

export function Card() {
  const number = useParams().n!, found = useFinished()
  if ('other' in found) return found.other
  const {t, crumbs, lines} = found, n = /^[1-9]\d*$/.test(number) ? +number : 0, there = !!t.decisions[n - 1]
  return <Screen trail={[...crumbs, [there ? `Decision ${n}` : 'Not found', here()]]} side={<All t={t} open={n} />} lines={there ? lines(n) : undefined}>
    {there ? <One found={found} n={n} /> : <Wrong>There is no decision {number}.</Wrong>}</Screen>
}
