// What you see after the last card: what you want changed, and where that goes.
import type {ReactNode} from 'react'
import {running, useMarks, useQueue} from '../../api/queries'
import {beside} from '../../api/actions'
import type {Named, Step} from '../../api/server'
import {changesAt, decisionsAt, go, taskAt} from '../../lib/place'
import {several} from '../../lib/text'
import {Busy, Button, Refusal, Small, Title, To} from '../../parts/Basics'
import {Chip} from '../../parts/Chip'
import {MergeParts, MergedNote} from '../../parts/Merge'
import {PrLink} from '../../parts/Report'
import {Screen} from '../../parts/Screen'
import {isAnew, placeOf, useSent, type SentTask} from '../../parts/Sent'
import {TakeBack, TaskRefusal} from '../../parts/TaskButtons'
import {OPEN, answers, failedText, goesOn, isHeld, isUndone, those, type Card} from '../../parts/decisions'
import {headId, itsNext, offered} from '../../parts/steps'
import {doing} from '../../state'
import type {NeedRow} from '../../tasks'
import {All, useFinished} from './Around'
import {isWaiting, send} from './cards'
import s from './Decisions.module.css'

const Change = ({t, c}: {t: SentTask, c: Card}) => <li><span className="mono small soft">{c.n}</span><span className="grow"><b className="text" dir="auto">{c.want}</b><span className="under small soft">Instead of: {c.d.what}</span>
  {answers(c).length ? <span className="under small soft">{answers(c).length > 1 ? 'With your questions and their answers' : 'With your question and its answer'}</span> : null}</span>
  <To id={`change-${c.n}`} to={decisionsAt(t.id, c.n)} className="link" aria-label={`Open decision ${c.n}`}>Open</To></li>
const List = ({t, name, tone = 'amber', list, children}: {t: SentTask, name: string, tone?: string, list: Card[], children: ReactNode}) => <section className="panel"><div className="head"><h2>{name}</h2><span className={`count ${tone}`}>{list.length}</span></div>
  <ul className={`lines ${s.send}`}>{list.map(c => <Change key={c.n} t={t} c={c} />)}</ul><div className="body stack">{children}</div></section>
const Soft = ({children}: {children: string}) => children ? <Small>{children}</Small> : null

/** The changes that are in new tasks, by task. */
const inTasks = (sent: Card[]) => [...new Set(sent.map(c => c.task!.id))].map(id => sent.filter(c => c.task!.id === id))
const inNew = (n: number) => `Your changes are in ${n === 1 ? 'a new task' : 'new tasks'}`
const InTask = ({t, list, still, says}: {t: SentTask, list: Card[], still: string, says: (task: Named & {done: boolean}) => string}) => <List t={t} name={`In ${list[0].task!.name}`} tone="blue" list={list}><Soft>{still}</Soft>
  <div className="row"><To id={`open-${list[0].task!.id}`} to={taskAt(list[0].task!.id)} className="key">Open the task</To></div><Soft>{says(list[0].task!)}</Soft></List>
const AsTask = ({to}: {to: string}) => <><div className="row"><To id="queue-changes" to={to} className="act">Queue as a new task</To></div><Small>You can read and change the task before you add it.</Small></>

/** What the owner can do with changes that aren't sent. */
function Send({t}: {t: SentTask}) {
  useMarks()
  const busy = !!doing.use('sending')[t.id], refused = doing.use('notSent')[t.id], list = running(useQueue()), away = 'once autopilot may start a task', reading = 'reading' in t ? t.reading : null, cost = reading ? ` It reads the session again, about $${reading.toFixed(2)} at API prices, and then does the work.` : ' It reads the session again, and then does the work.'
  return <><Refusal text={refused} /><div className="row">
    <Button className="act" id="send-now" off={busy || !!t.hindered} onClick={() => send(t, true)}><Busy busy={busy} what="run" />{busy ? 'Sending…' : isUndone(t) ? 'Try again' : 'Make them now'}</Button>
    <Button className="key" id="send-queue" off={busy} onClick={() => send(t, false)}>Queue them</Button>{isUndone(t) ? <TakeBack t={t} /> : null}<TaskRefusal id={t.id} /></div>
    {t.hindered ? <Small tone="amber">{`${t.hindered.text}.`}</Small> : null}
    {isWaiting(t.cards!) ? <Small>This stops a question that isn’t answered yet.</Small> : null}
    <Small>{(list.length ? `${beside(t, list, 'You can make these changes')} Queued, they go after ${list.length > 1 ? 'the running tasks' : `“${list[0].name}”`}, ${away}.` : `Queued, they go before new tasks, ${away}.`) + cost}</Small></>
}

/** While the changes, or the conflicts of the PR, are with its session. */
function Held({t, left}: {t: SentTask, left: Card[]}) {
  const {state, name, text, tools, foot} = useSent(t), small = foot ? <Small>{foot}</Small> : null
  if (t.sent!.conflict) return <div className="stack"><Title>{name}</Title><p className="soft">{text}</p><div className="row">{tools}<PrLink t={t} className="key" /></div>{small}
    {left.length ? <Small>{`${several(left.length, 'change')} of yours ${left.length === 1 ? 'isn’t' : 'aren’t'} sent yet. You can send ${left.length === 1 ? 'it' : 'them'} after this.`}</Small> : null}</div>
  return <><div className="stack">{state === 'Next' ? null : <div className="row"><Chip tone={state === 'Running' ? 'green' : 'soft'}>{state}</Chip></div>}<Title>{name}</Title><p className="soft">{text}</p></div>
    <List t={t} name="Changes" list={left}><div className="row">{tools}</div>{small}</List></>
}

/** While the next step is offered: what goes into that, and in a group also the rest. */
function BeforeNext({t, steps, left, still}: {t: SentTask, steps: Step[], left: Card[], still: string}) {
  const goes = goesOn(t), into = left.filter(goes), rest = left.filter(c => !goes(c)), group = 'group' in t && !!t.group, next = itsNext(t as {group?: true}, steps), news = inTasks(those(t, 'task')), waits = steps.flatMap(s => s.waits.map(w => w.id))
  const on = <To id="go-on" to={taskAt(t.id)} className="act" onClick={e => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) { e.preventDefault(); go(taskAt(t.id), headId(steps[0])) } }}>Go on to {next}</To>
  const says = group ? rest.length ? 'Those to research or a spec go into what comes next. The rest needs a task of its own.' : 'These go into what comes next.'
    : steps[0].from === 'spec' ? 'These go into its build, which also puts them in the spec.' : 'These go into its spec. The research stays as it is.'
  return <><div className="stack"><Title>{left.length ? 'What you want changed' : news.length ? inNew(news.length) : 'Nothing to change'}</Title>
    {isUndone(t) && left.length ? <p>{failedText(t)}</p> : null}
    {left.length ? <p className="soft">{says}</p> : news.length ? null : <p className="soft">{still || 'You have been through all decisions.'}</p>}<MergedNote t={t} /></div>
  {into.length ? <List t={t} name={group ? 'For what comes next' : 'Changes'} list={into}><Soft>{still}</Soft>
    <div className="row">{on}<To id="own-task" to={changesAt(t.id, group ? 'next' : undefined)} className="link">Queue them as a task of their own</To></div>
    <Small>{group ? 'Nothing is queued before you press the button there.' : `Nothing is queued before you press “${steps[0].type === 'build' ? 'Build' : 'Spec'} this” there.`}</Small></List> : <div className="row">{on}</div>}
  {rest.length ? <List t={t} name="The rest" list={rest}><Soft>{into.length ? '' : still}</Soft><AsTask to={changesAt(t.id, 'rest')} /></List> : null}
  {news.map(list => <InTask key={list[0].task!.id} t={t} list={list} still={left.length ? '' : still} says={({id, done}) => `That task ${done ? 'is done' : 'isn’t done yet'}.${waits.includes(id) ? ` ${group ? 'What comes next' : `The ${steps[0].type}`} waits until it is merged.` : ''}`} />)}</>
}

function NothingToChange({t, still}: {t: SentTask, still: string}) {
  const pr = <PrLink t={t} className="key" />, need = 'kind' in t && t.kind === 'Review' && t.pr ? t as unknown as NeedRow : null
  return <><div className="stack"><Title>Nothing to change</Title><p className="soft">{still || (t.decisions.length === 1 ? 'You kept its one decision.' : those(t, 'changed').length ? 'You have been through all decisions.' : `You kept all ${t.decisions.length} decisions.`)}</p><MergedNote t={t} /></div>
    {need ? <section className="panel alert body stack"><MergeParts t={need} links={pr} />{need.hint ? <Small>{need.hint}</Small> : null}</section> : t.pr ? <div className="row">{pr}</div> : null}</>
}

function Wanted({t, left, news, still}: {t: SentTask, left: Card[], news: Card[][], still: string}) {
  const queue = useQueue(), open = queue?.became[t.id] === 'open', canSend = open && !isAnew(t)
  return <><div className="stack"><Title>{left.length ? isUndone(t) ? 'Your changes were not made' : 'What you want changed' : inNew(news.length)}</Title>{isUndone(t) && left.length ? <p>{failedText(t)} The report you read is from before.</p> : null}
    {left.length ? <p className="soft">{canSend ? `All of it goes to the session that made this, which adds it to the same ${t.pr ? 'PR' : 'branch'}.` : placeOf(t, queue)[0]}</p> : null}</div>
  {left.length ? <List t={t} name="Changes" list={left}><Soft>{still}</Soft>{canSend ? <Send t={t} /> : <AsTask to={changesAt(t.id)} />}</List> : null}
  {news.map(list => <InTask key={list[0].task!.id} t={t} list={list} still={left.length ? '' : still} says={({done}) => done ? 'That task is done.' : open && t.pr ? 'If you merge the PR before that task is done, the page asks first.' : 'That task isn’t done yet.'} />)}</>
}

export function Changes() {
  const found = useFinished()
  if ('other' in found) return found.other
  const {t, crumbs, lines} = found, left = those(t, 'change'), open = those(t, ...OPEN).length, sent = those(t, 'task'), steps = 'next' in t ? offered(t) : []
  const still = open ? `${several(open, 'decision')} ${open === 1 ? 'is still open. It stays as it is.' : 'are still open. They stay as they are.'}` : ''
  return <Screen trail={crumbs} side={<All t={t} />} lines={lines(t.decisions.length + 1)}>{isHeld(t) ? <Held t={t} left={left} /> : steps.length ? <BeforeNext t={t} steps={steps} left={left} still={still} />
    : !left.length && !sent.length ? <NothingToChange t={t} still={still} /> : <Wanted t={t} left={left} news={inTasks(sent)} still={still} />}</Screen>
}
